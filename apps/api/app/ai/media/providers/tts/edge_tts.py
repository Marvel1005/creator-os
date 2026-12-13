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
        from pathlib import Path

        communicate = edge_tts.Communicate(request.text, self.voice)
        storage = _storage_root()
        storage.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(
            f"{request.text}|{self.voice}|{request.speed or 1.0}".encode("utf-8")
        ).hexdigest()[:16]
        path = storage / f"edge-tts-{digest}.mp3"

        async def _save() -> None:
            await communicate.save(str(path))

        asyncio.run(_save())

        with open(path, "rb") as fh:
            data = fh.read()
        return TTSResult(
            provider=self.name,
            model=self.cfg.tts_model or "edge-tts",
            audio_path=str(path),
            mime_type="audio/mpeg",
            file_size_bytes=len(data),
            duration_seconds=None,
            cost=0.0,
            request_id=None,
        )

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
