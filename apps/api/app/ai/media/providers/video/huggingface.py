"""Optional Hugging Face video generation provider.

Uses the Hugging Face Inference API via the ``huggingface_hub`` package.
Selected only when ``VIDEO_PROVIDER=huggingface`` and ``HUGGINGFACE_API_KEY``
is set. Supports image-to-video (e.g. Wan-AI/Wan2.2-I2V-A14B) and
text-to-video (e.g. Wan-AI/Wan2.2-TI2V-5B) models.

Commercial-use rights depend on the model's license and Hugging Face's terms;
they are recorded per-asset rather than assumed.
"""

from typing import Any

import hashlib
from datetime import datetime, timezone
from pathlib import Path

from huggingface_hub import InferenceClient

from app.ai.media.providers.video.base import BaseVideoProvider, VideoRequest, VideoResult
from app.ai.media.providers.base import MediaProviderAvailability, MediaProviderCapabilities
from app.ai.exceptions import ProviderError, ProviderUnavailableError
from app.config import settings


class HuggingFaceVideoProvider(BaseVideoProvider):
    name = "huggingface"
    capabilities = MediaProviderCapabilities(
        generates_video=True, local=False, paid=False
    )

    def __init__(self, cfg=None, model: str | None = None):
        super().__init__(cfg or settings)
        self.api_key = (cfg.huggingface_api_key if cfg else "") or ""
        self.base_url = (cfg.huggingface_base_url if cfg else "https://api-inference.huggingface.co").rstrip("/")
        self.model = model or (cfg.video_model if cfg else None) or "Wan-AI/Wan2.2-I2V-A14B"
        self._client: InferenceClient | None = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _client_instance(self) -> InferenceClient:
        if self._client is None:
            self._client = InferenceClient(
                token=self.api_key,
                base_url=self.base_url,
            )
        return self._client

    def generate_video(self, request: VideoRequest) -> VideoResult:
        if not self.api_key:
            raise ProviderUnavailableError("Hugging Face API key is not configured")

        client = self._client_instance()
        model = request.model or self.model

        try:
            if request.image_path:
                result = client.image_to_video(
                    request.image_path,
                    model=model,
                    prompt=request.prompt,
                )
            else:
                result = client.text_to_video(
                    request.prompt,
                    model=model,
                )
        except Exception as exc:
            raise ProviderError(f"Hugging Face video generation failed: {exc}") from exc

        data: bytes = result if isinstance(result, bytes) else b""
        if not data or len(data) < 100:
            raise ProviderError("Hugging Face returned an empty or invalid video")

        storage = _storage_root() / "video"
        storage.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(data).hexdigest()
        path = storage / f"{digest}.mp4"
        if not path.exists():
            path.write_bytes(data)

        return VideoResult(
            provider=self.name,
            model=model,
            video_path=str(path),
            mime_type="video/mp4",
            file_size_bytes=len(data),
            width=request.width or 0,
            height=request.height or 0,
            duration_seconds=request.duration_seconds or 0,
            cost=0.0,
            request_id=None,
        )

    def check_availability(self) -> MediaProviderAvailability:
        if not self.api_key:
            return MediaProviderAvailability(
                configured=False,
                connected=False,
                status="unconfigured",
                detail="HUGGINGFACE_API_KEY is not configured",
            )
        return MediaProviderAvailability(
            configured=True,
            connected=False,
            status="configured_unverified",
            detail="Hugging Face connectivity not verified at startup (no quota spent)",
        )


def _storage_root():
    return Path(settings.media_storage_path)
