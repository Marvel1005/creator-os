"""Filesystem storage for media assets.

Bytes live on disk (never in database BLOBs). Path is configurable via
`MEDIA_STORAGE_PATH`. Identical content is stored once (content-addressed by
SHA-256), giving automatic deduplication. Callers are responsible for DB-level
reference tracking before deleting files.
"""

import hashlib
from pathlib import Path

_MIME_EXT = {
    "audio/wav": ".wav",
    "audio/mpeg": ".mp3",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "application/octet-stream": ".bin",
}


def storage_root() -> Path:
    from app.config import settings

    return Path(settings.media_storage_path)


def media_url_for(relative_path: str) -> str:
    """Build the proxy URL used to serve a stored media file."""
    from app.config import settings

    base = (settings.media_base_url or "/media").rstrip("/")
    rel = str(relative_path).replace("\\", "/").lstrip("/")
    return f"{base}/{rel}"


def ext_for_mime(mime_type: str) -> str:
    return _MIME_EXT.get(mime_type, ".bin")


def store_bytes(data: bytes, prefix: str, mime_type: str) -> tuple[Path, int]:
    """Store bytes once (content-addressed). Returns (path, size)."""
    digest = hashlib.sha256(data).hexdigest()
    ext = ext_for_mime(mime_type)
    storage = storage_root() / prefix
    storage.mkdir(parents=True, exist_ok=True)
    path = storage / f"{digest}{ext}"
    if not path.exists():
        path.write_bytes(data)
    return path, len(data)


def delete_file(path: Path | str) -> bool:
    """Delete a file if it exists. Returns True if a file was removed."""
    p = Path(path)
    if p.exists() and p.is_file():
        p.unlink()
        return True
    return False
