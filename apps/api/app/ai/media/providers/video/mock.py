"""Deterministic mock video provider. Explicit selection only; disabled in production."""

import hashlib
import struct
import zlib
from datetime import datetime, timezone
from pathlib import Path

from app.ai.media.providers.base import MediaProviderAvailability
from app.ai.media.providers.video.base import BaseVideoProvider, VideoRequest, VideoResult
from app.ai.exceptions import ProviderError
from app.config import settings


def _mp4_solid_pixel(width: int, height: int, color: tuple[int, int, int]) -> bytes:
    """Write a minimal valid MP4 file (ftyp + mdat boxes)."""
    # ftyp box: size=24, type="ftyp", major="mp42", version=0, compatible="mp42isom"
    ftyp = struct.pack(">I", 24) + b"ftypmp42\x00\x00\x00\x00mp42isom"
    # mdat box with one fake NAL unit
    nal = b"\x00\x00\x00\x01\x09\xf0\xff\xff\xff\xff"
    mdat = struct.pack(">I", 4 + 4 + len(nal)) + b"mdat" + nal
    return ftyp + mdat


class MockVideoProvider(BaseVideoProvider):
    name = "mock"

    def __init__(self, cfg=None, *, fail: bool = False, width: int = 512, height: int = 512, duration_seconds: int = 5):
        super().__init__(cfg or settings)
        self.fail = fail
        self.width = width
        self.height = height
        self.duration_seconds = duration_seconds
        self.model = "mock-video"

    def generate_video(self, request: VideoRequest) -> VideoResult:
        if self.fail:
            raise ProviderError("Mock video provider configured to fail")

        width = request.width or self.width
        height = request.height or self.height
        duration = request.duration_seconds or self.duration_seconds
        mp4_bytes = _mp4_solid_pixel(width, height, (128, 128, 128))

        path = _write_bytes("mock-video", mp4_bytes, "video/mp4")

        return VideoResult(
            provider=self.name,
            model=self.cfg.video_model or "mock-video",
            video_path=str(path),
            mime_type="video/mp4",
            file_size_bytes=len(mp4_bytes),
            width=width,
            height=height,
            duration_seconds=duration,
            cost=0.0,
            request_id="mock-video-request",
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
