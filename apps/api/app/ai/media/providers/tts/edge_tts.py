"""Optional Edge-TTS adapter (Microsoft Edge online TTS, free, no API key).

Lazy-imported so the `edge-tts` package is never a required dependency. Only
selected when `TTS_PROVIDER=edge_tts`. Network calls go to Microsoft's Edge
TTS endpoint; commercial-use rights depend on the provider's terms and are
recorded per-asset rather than assumed.
"""

from typing import Any

from app.ai.media.providers.tts.base import BaseTTSProvider, TTSRequest, TTSResult
from app.ai.media.providers.base import MediaProviderAvailability, MediaProviderCapabilities
from app.config import settings


class EdgeTTSProvider(BaseTTSProvider):
    name = "edge_tts"
    capabilities = MediaProviderCapabilities(
        generates_audio=True, local=False, paid=False
    )

    def __init__(self, cfg=None, voice: str | None = None):
        super().__init__(cfg or settings)
        self.voice = voice or (cfg.tts_voice if cfg else None) or "en-US-AriaNeural"
        self.model = "edge-tts"

    def _voice_for(self, request: TTSRequest) -> str:
        return request.voice or self.voice

    def _rate_for(self, request: TTSRequest) -> str | None:
        if request.speed is None:
            return None
        # edge-tts rate is a percentage relative to 1.0, e.g. "+50%" / "-20%".
        pct = int(round((float(request.speed) - 1.0) * 100))
        return f"{pct:+d}%"

    def synthesize(self, request: TTSRequest) -> TTSResult:
        try:
            import edge_tts  # type: ignore
        except ImportError as exc:  # pragma: no cover - optional dependency
            from app.ai.exceptions import ProviderUnavailableError

            raise ProviderUnavailableError(
                "edge-tts provider selected but the `edge-tts` package is not installed"
            ) from exc
        import asyncio
        import hashlib
        import tempfile
        from pathlib import Path

        communicate_kwargs: dict = {}
        if self._rate_for(request) is not None:
            communicate_kwargs["rate"] = self._rate_for(request)
        communicate = edge_tts.Communicate(
            request.text,
            self._voice_for(request),
            **communicate_kwargs,
        )
        storage = _storage_root() / "tts"
        storage.mkdir(parents=True, exist_ok=True)

        async def _save(temp_path: str) -> None:
            await communicate.save(temp_path)

        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as tmp:
            temp_path = tmp.name
        try:
            asyncio.run(_save(temp_path))
            data = Path(temp_path).read_bytes()
        finally:
            Path(temp_path).unlink(missing_ok=True)

        digest = hashlib.sha256(data).hexdigest()
        path = storage / f"{digest}.mp3"
        if not path.exists():
            path.write_bytes(data)

        # Best-effort duration: edge-tts does not report duration; estimate from
        # file size assuming a typical spoken-word MP3 bitrate (~64 kbps mono).
        duration_seconds = self._estimate_duration_ms(len(data)) // 1000

        return TTSResult(
            provider=self.name,
            model=self.model,
            audio_path=str(path),
            mime_type="audio/mpeg",
            file_size_bytes=len(data),
            duration_seconds=duration_seconds,
            cost=0.0,
            request_id=None,
        )

    @staticmethod
    def _estimate_duration_ms(file_size_bytes: int) -> int:
        # ~64 kbps = 8000 bytes/sec for mono MP3 speech.
        bytes_per_sec = 8000
        if bytes_per_sec <= 0:
            return 0
        return int(file_size_bytes / bytes_per_sec * 1000)

    def check_availability(self) -> MediaProviderAvailability:
        try:
            import edge_tts  # type: ignore
        except ImportError:
            return MediaProviderAvailability(
                configured=False,
                connected=False,
                status="unconfigured",
                detail="edge-tts package is not installed",
            )
        return MediaProviderAvailability(
            configured=True,
            connected=False,
            status="configured_unverified",
            detail="Edge-TTS reachability not verified at startup (no audio generated)",
        )


def _storage_root():
    from pathlib import Path

    return Path(settings.media_storage_path)
