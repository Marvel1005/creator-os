"""Deterministic mock image provider. Explicit selection only; disabled in production."""

import hashlib
import struct
import zlib
from datetime import datetime, timezone
from pathlib import Path

from app.ai.media.providers.base import MediaProviderAvailability
from app.ai.media.providers.images.base import BaseImageProvider, ImageRequest, ImageResult
from app.ai.exceptions import ProviderError
from app.config import settings


def _png_solid_pixel(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    """Write a minimal valid RGB PNG (solid color) using only stdlib + zlib."""

    def _chunk(chunk_type: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)

    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    # One filter byte (0 = none) per row, then RGB pixels.
    row_bytes = b"\x00" + bytes(color) * width
    raw = row_bytes * height
    compressed = zlib.compress(raw, 6)
    idat = _chunk(b"IDAT", compressed)
    iend = _chunk(b"IEND", b"")
    ihdr_chunk = _chunk(b"IHDR", ihdr)
    return signature + ihdr_chunk + idat + iend


class MockImageProvider(BaseImageProvider):
    name = "mock"

    def __init__(self, cfg=None, *, fail: bool = False, width: int = 512, height: int = 512):
        super().__init__(cfg or settings)
        self.fail = fail
        self.width = width
        self.height = height
        self.model = "mock-image"

    def generate_image(self, request: ImageRequest) -> ImageResult:
        if self.fail:
            raise ProviderError("Mock image provider configured to fail")

        width = request.width or self.width
        height = request.height or self.height
        # Derive a stable color from the prompt so identical prompts look similar.
        digest = hashlib.sha256(request.prompt.encode("utf-8")).digest()
        color = (digest[0] % 256, digest[1] % 256, digest[2] % 256)
        png_bytes = _png_solid_pixel(width, height, color)

        path = _write_bytes("mock-image", png_bytes, "image/png")
        return ImageResult(
            provider=self.name,
            model=self.cfg.image_model or "mock-image",
            image_path=str(path),
            mime_type="image/png",
            file_size_bytes=len(png_bytes),
            width=width,
            height=height,
            cost=0.0,
            request_id="mock-image-request",
            prompt=request.prompt,
        )

    def check_availability(self) -> MediaProviderAvailability:
        return MediaProviderAvailability(
            configured=True,
            connected=True,
            status="operational",
            detail="Deterministic test provider",
        )


def _write_bytes(prefix: str, data: bytes, mime_type: str) -> Path:
    storage = _storage_root()
    storage.mkdir(parents=True, exist_ok=True)
    path = storage / f"{prefix}-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}.bin"
    path.write_bytes(data)
    return path


def _storage_root():
    return Path(settings.media_storage_path)
