"""Optional Pollinations image-generation adapter (free, no API key).

Classic Pollinations image API: `https://image.pollinations.ai/prompt/{prompt}`.
No signup or API key required for anonymous, rate-limited requests (one at a
time, at least 45 seconds apart). Commercial-use rights depend on Pollinations'
Terms of Service and are recorded per-asset rather than assumed.
Lazy-imported: uses only `httpx` (already a core dependency). Selected only
when `IMAGE_PROVIDER=pollinations`.
"""

from typing import Any

import httpx
from urllib.parse import quote

from app.ai.media.providers.images.base import BaseImageProvider, ImageRequest, ImageResult
from app.ai.media.providers.base import MediaProviderAvailability, MediaProviderCapabilities
from app.ai.exceptions import ProviderError, ProviderUnavailableError
from app.config import settings


class PollinationsImageProvider(BaseImageProvider):
    name = "pollinations"
    capabilities = MediaProviderCapabilities(
        generates_images=True, local=False, paid=False
    )

    def __init__(self, cfg=None, model: str | None = None):
        super().__init__(cfg or settings)
        self.model = model or (cfg.image_model if cfg else None) or "flux"
        self.base_url = (cfg.pollinations_base_url if cfg else "https://image.pollinations.ai").rstrip("/")

    def generate_image(self, request: ImageRequest) -> ImageResult:
        import hashlib
        from pathlib import Path

        width = request.width or 512
        height = request.height or 512
        # Deterministic seed derived from prompt so the same prompt yields the
        # same visual (supports character/style consistency across scenes).
        seed = int(hashlib.sha256(request.prompt.encode("utf-8")).hexdigest()[:8], 16) % (2**31)

        params: dict[str, Any] = {
            "width": width,
            "height": height,
            "seed": seed,
            "nologo": "true",
        }
        if self.model:
            params["model"] = self.model

        encoded_prompt = quote(request.prompt, safe="")
        url = f"{self.base_url}/prompt/{encoded_prompt}"

        try:
            with httpx.Client(timeout=settings.media_timeout_seconds) as client:
                response = client.get(url, params=params)
                if response.status_code == 402:
                    raise ProviderError(
                        "Pollinations free tier rate limit reached; retry later or configure a paid key"
                    )
                response.raise_for_status()
                data = response.content
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"Pollinations returned HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(f"Cannot reach Pollinations: {exc}") from exc

        if not data or len(data) < 100:
            raise ProviderError("Pollinations returned an empty or invalid image")

        mime_type = response.headers.get("content-type") or "image/jpeg"
        if "jpeg" in mime_type:
            mime_type = "image/jpeg"
        elif "png" in mime_type:
            mime_type = "image/png"
        elif "webp" in mime_type:
            mime_type = "image/webp"
        else:
            mime_type = "image/jpeg"

        storage = _storage_root() / "image"
        storage.mkdir(parents=True, exist_ok=True)
        path = storage / f"{hashlib.sha256(data).hexdigest()}{'.jpg' if mime_type == 'image/jpeg' else '.png'}"
        if not path.exists():
            path.write_bytes(data)

        # Pollinations honors the requested width/height; report those directly.
        return ImageResult(
            provider=self.name,
            model=self.model,
            image_path=str(path),
            mime_type=mime_type,
            file_size_bytes=len(data),
            width=width,
            height=height,
            cost=0.0,
            request_id=None,
            prompt=request.prompt,
        )

    @staticmethod
    def _dimensions(data: bytes, mime_type: str, fallback_w: int, fallback_h: int) -> tuple[int, int]:
        # Best-effort dimension detection without Pillow (kept for reference;
        # Pollinations honors requested dimensions so this is a fallback only).
        try:
            if mime_type == "image/png" and data[:8] == b"\x89PNG\r\n\x1a\n":
                import struct
                return struct.unpack(">II", data[16:24])
            if mime_type == "image/jpeg" and data[:2] == b"\xff\xd8":
                import struct
                idx = 2
                while idx < len(data) - 1:
                    if data[idx] == 0xFF:
                        marker = data[idx + 1]
                        if marker in (0xC0, 0xC1, 0xC2):  # SOF0/SOF1/SOF2
                            idx += 2  # skip length(2 bytes)
                            idx += 1  # skip precision(1 byte)
                            height = struct.unpack(">H", data[idx:idx + 2])[0]
                            width = struct.unpack(">H", data[idx + 2:idx + 4])[0]
                            return width, height
                        idx += 2
                        if idx >= len(data):
                            break
                        length = struct.unpack(">H", data[idx:idx + 2])[0]
                        idx += length
        except Exception:
            pass
        return fallback_w, fallback_h

    def check_availability(self) -> MediaProviderAvailability:
        return MediaProviderAvailability(
            configured=True,
            connected=False,
            status="configured_unverified",
            detail="Pollinations connectivity not verified at startup (no image generated)",
        )


def _storage_root():
    from pathlib import Path

    return Path(settings.media_storage_path)
