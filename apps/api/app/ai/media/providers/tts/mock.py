"""Deterministic mock TTS provider. Explicit selection only; disabled in production."""

import math
import struct
import wave
from datetime import datetime, timezone

from app.ai.media.providers.tts.base import BaseTTSProvider, TTSRequest, TTSResult
from app.ai.media.providers.base import MediaProviderAvailability
from app.config import settings


class MockTTSProvider(BaseTTSProvider):
    name = "mock"

    def __init__(self, cfg=None, *, fail: bool = False, duration_seconds: int = 5):
        super().__init__(cfg or settings)
        self.fail = fail
        self.duration_seconds = duration_seconds
        self.model = "mock-tts"

    def synthesize(self, request: TTSRequest) -> TTSResult:
        if self.fail:
            from app.ai.exceptions import ProviderError

            raise ProviderError("Mock TTS provider configured to fail")

        path = self._write_silence_wav(request.output_format)
        with open(path, "rb") as fh:
            data = fh.read()
        mime = "audio/wav" if request.output_format == "wav" else "audio/mpeg"
        return TTSResult(
            provider=self.name,
            model=self.cfg.tts_model or "mock-tts",
            audio_path=str(path),
            mime_type=mime,
            file_size_bytes=len(data),
            duration_seconds=self.duration_seconds,
            cost=0.0,
            request_id="mock-tts-request",
        )

    def _write_silence_wav(self, output_format: str):
        from pathlib import Path

        storage = _storage_root()
        storage.mkdir(parents=True, exist_ok=True)
        sample_rate = 8000
        seconds = max(1, self.duration_seconds)
        n_frames = sample_rate * seconds
        n_channels = 1
        samp_width = 2
        frame_rate = sample_rate
        n_bytes = n_frames * n_channels * samp_width
        chunk_size = 4 + 8 + 16 + 8 + n_bytes  # RIFF size
        path = storage / f"mock-tts-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}.wav"
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(n_channels)
            wf.setsampwidth(samp_width)
            wf.setframerate(frame_rate)
            wf.writeframes(b"\x00\x00" * n_frames)
        return path

    def check_availability(self) -> MediaProviderAvailability:
        return MediaProviderAvailability(
            configured=True,
            connected=True,
            status="operational",
            detail="Deterministic test provider",
        )


def _storage_root():
    from pathlib import Path

    return Path(settings.media_storage_path)
