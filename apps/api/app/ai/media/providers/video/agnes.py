"""Optional Agnes Video Generator provider.

Uses the Agnes AI API (https://platform.agnes-ai.com). Selected only when
``VIDEO_PROVIDER=agnes`` and ``AGNES_API_KEY`` is set. Supports text-to-video
and image-to-video models (e.g. agnes-video-2.5-flash).

Workflow per the official docs:
1. POST ``https://platform.agnes-ai.com/api/v1/generate`` with JSON body and
   ``Authorization: Bearer <api-key>`` → returns ``job_id``.
2. Poll ``GET https://platform.agnes-ai.com/api/v1/jobs/<job_id>/status`` until
   the status is terminal: ``completed``, ``failed`` or ``cancelled``.
   ``completed`` returns media URLs in ``result.url``.
3. For image-to-video, include ``image_url`` in the generation request.

Commercial-use rights depend on Agnes AI's terms; recorded per-asset rather
than assumed.
"""

import hashlib
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

from app.ai.media.providers.video.base import BaseVideoProvider, VideoRequest, VideoResult
from app.ai.media.providers.base import MediaProviderAvailability, MediaProviderCapabilities
from app.ai.exceptions import ProviderError, ProviderUnavailableError
from app.config import settings


class AgnesVideoProvider(BaseVideoProvider):
    name = "agnes"
    capabilities = MediaProviderCapabilities(
        generates_video=True, local=False, paid=False
    )

    def __init__(self, cfg=None, model: str | None = None):
        super().__init__(cfg or settings)
        self.api_key = (cfg.agnes_api_key if cfg else "") or ""
        self.base_url = (
            (cfg.agnes_base_url if cfg else "https://platform.agnes-ai.com/api/v1")
            .rstrip("/")
        )
        self.model = model or (cfg.video_model if cfg else None) or "agnes-video-2.5-flash"
        self._client: httpx.Client | None = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=self.cfg.video_timeout_seconds,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
            )
        return self._client

    def generate_video(self, request: VideoRequest) -> VideoResult:
        if not self.api_key:
            raise ProviderUnavailableError("Agnes API key is not configured")

        image_url: str | None = None
        if request.image_path:
            image_url = request.image_path

        model_path = request.model or self.model
        body: dict[str, Any] = {
            "prompt": request.prompt,
            "duration": request.duration_seconds or 5,
        }
        if image_url:
            body["image_url"] = image_url
        if request.width and request.height:
            body["resolution"] = f"{request.width}x{request.height}"
        if request.aspect_ratio:
            body["aspect_ratio"] = request.aspect_ratio

        client = self._client()
        resp = client.post(f"/{model_path}", json=body)
        if resp.status_code == 401:
            raise ProviderUnavailableError("Agnes API key is invalid")
        if resp.status_code == 402:
            raise ProviderError("Agnes payment required: insufficient balance")
        if resp.status_code == 429:
            raise ProviderError("Agnes rate limit reached")
        resp.raise_for_status()
        submit_data = resp.json()

        job_id = submit_data["job_id"]
        status_url = submit_data.get("status_url", f"/jobs/{job_id}/status")

        # Poll until terminal
        client = self._client()
        for _ in range(120):  # up to ~10 minutes at 5s intervals
            status_resp = client.get(status_url)
            status_resp.raise_for_status()
            status_data = status_resp.json()
            status = status_data.get("status")
            if status in ("completed", "failed", "cancelled"):
                break
            time.sleep(5)
        else:
            raise ProviderError("Agnes video generation timed out")

        if status != "completed":
            raise ProviderError(f"Agnes video generation failed: {status}")

        # Extract video URL
        video_url: str | None = None
        video_data = status_data.get("video") or {}
        if isinstance(video_data, dict):
            video_url = video_data.get("url")
        if not video_url:
            urls = status_data.get("urls") or []
            if isinstance(urls, list) and urls:
                video_url = urls[0]
        if not video_url:
            raise ProviderError("Agnes returned no video URL")

        # Download the video
        client = self._client()
        video_resp = client.get(video_url)
        video_resp.raise_for_status()
        data_bytes: bytes = video_resp.content

        if not data_bytes or len(data_bytes) < 100:
            raise ProviderError("Agnes returned an empty or invalid video")

        storage = _storage_root() / "video"
        storage.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(data_bytes).hexdigest()
        path = storage / f"{digest}.mp4"
        if not path.exists():
            path.write_bytes(data_bytes)

        return VideoResult(
            provider=self.name,
            model=model_path,
            video_path=str(path),
            mime_type="video/mp4",
            file_size_bytes=len(data_bytes),
            width=request.width or 0,
            height=request.height or 0,
            duration_seconds=request.duration_seconds or 0,
            cost=0.0,
            request_id=job_id,
        )

    def check_availability(self) -> MediaProviderAvailability:
        if not self.api_key:
            return MediaProviderAvailability(
                configured=False,
                connected=False,
                status="unconfigured",
                detail="AGNES_API_KEY is not configured",
            )
        return MediaProviderAvailability(
            configured=True,
            connected=False,
            status="configured_unverified",
            detail="Agnes connectivity not verified at startup (no quota spent)",
        )


def _storage_root():
    from pathlib import Path

    return Path(settings.media_storage_path)
