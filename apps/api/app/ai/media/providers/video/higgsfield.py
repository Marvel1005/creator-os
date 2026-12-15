"""Optional Higgsfield video generation provider.

Uses the Higgsfield REST API (https://api.higgsfield.ai). Selected only when
``VIDEO_PROVIDER=higgsfield`` and ``HIGGSFIELD_API_KEY`` is set. Supports
text-to-video and image-to-video models (e.g. Seedance, Kling, Wan).

Workflow per the official docs:
1. POST ``https://api.higgsfield.ai/<model-path>`` with JSON body and
   ``Authorization: Key <api-key>`` → returns ``request_id``,
   ``status_url`` and ``cancel_url``.
2. Poll ``GET https://api.higgsfield.ai/requests/<request_id>/status`` until
   the status is terminal: ``completed``, ``failed``, ``nsfw`` or ``canceled``.
   ``completed`` returns media URLs (``video.url`` or ``images[].url``).
3. Optionally cancel via ``POST
   https://api.higgsfield.ai/requests/<request_id>/cancel``.
4. For image-to-video, first upload the reference image via
   ``POST https://api.higgsfield.ai/files/generate-upload-url`` to obtain a
   public URL, then pass it as ``image_url`` in the generation request.

Commercial-use rights depend on the model's license and Higgsfield's terms;
they are recorded per-asset rather than assumed.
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


class HiggsfieldVideoProvider(BaseVideoProvider):
    name = "higgsfield"
    capabilities = MediaProviderCapabilities(
        generates_video=True, local=False, paid=False
    )

    def __init__(self, cfg=None, model: str | None = None):
        super().__init__(cfg or settings)
        self.api_key = (cfg.higgsfield_api_key if cfg else "") or ""
        self.base_url = (
            (cfg.higgsfield_base_url if cfg else "https://api.higgsfield.ai")
            .rstrip("/")
        )
        self.model = (
            model
            or (cfg.video_model if cfg else None)
            or "bytedance/seedance-2.0/image-to-video"
        )
        self._client: httpx.Client | None = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _client(self) -> httpx.Client:
        if self._client is None:
            self._client = httpx.Client(
                base_url=self.base_url,
                timeout=self.cfg.video_timeout_seconds,
                headers={
                    "Authorization": f"Key {self.api_key}",
                    "Content-Type": "application/json",
                },
            )
        return self._client

    def _upload_image(self, image_path: str) -> str:
        """Upload a local image file and return its public URL."""
        p = Path(image_path)
        if not p.exists():
            raise ProviderError(f"Image file not found: {image_path}")

        content_type = "image/jpeg" if p.suffix.lower() in (".jpg", ".jpeg") else "image/png"

        client = self._client()
        resp = client.post(
            "/files/generate-upload-url",
            json={"content_type": content_type},
        )
        resp.raise_for_status()
        data = resp.json()

        upload_url = data["upload_url"]
        upload_headers = data.get("upload_headers", {})
        public_url = data["public_url"]

        with p.open("rb") as f:
            put_resp = client.put(upload_url, content=f.read(), headers=upload_headers)
            put_resp.raise_for_status()

        return public_url

    def generate_video(self, request: VideoRequest) -> VideoResult:
        if not self.api_key:
            raise ProviderUnavailableError("Higgsfield API key is not configured")

        image_url: str | None = None
        if request.image_path:
            image_url = self._upload_image(request.image_path)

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
            raise ProviderUnavailableError("Higgsfield API key is invalid")
        if resp.status_code == 402:
            raise ProviderError("Higgsfield payment required: insufficient balance")
        resp.raise_for_status()
        submit_data = resp.json()

        request_id = submit_data["request_id"]
        status_url = submit_data.get("status_url", f"/requests/{request_id}/status")

        # Poll until terminal
        client = self._client()
        for _ in range(60):  # up to ~5 minutes at 5s intervals
            status_resp = client.get(status_url)
            status_resp.raise_for_status()
            status_data = status_resp.json()
            status = status_data.get("status")
            if status in ("completed", "failed", "nsfw", "canceled"):
                break
            time.sleep(5)
        else:
            raise ProviderError("Higgsfield video generation timed out")

        if status != "completed":
            raise ProviderError(f"Higgsfield video generation failed: {status}")

        # Extract video URL
        video_url: str | None = None
        video_data = status_data.get("video") or {}
        if isinstance(video_data, dict):
            video_url = video_data.get("url")
        if not video_url:
            images = status_data.get("images") or []
            if images:
                video_url = images[0].get("url")
        if not video_url:
            raise ProviderError("Higgsfield returned no video URL")

        # Download the video
        client = self._client()
        video_resp = client.get(video_url)
        video_resp.raise_for_status()
        data_bytes: bytes = video_resp.content

        if not data_bytes or len(data_bytes) < 100:
            raise ProviderError("Higgsfield returned an empty or invalid video")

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
            request_id=request_id,
        )

    def check_availability(self) -> MediaProviderAvailability:
        if not self.api_key:
            return MediaProviderAvailability(
                configured=False,
                connected=False,
                status="unconfigured",
                detail="HIGGSFIELD_API_KEY is not configured",
            )
        return MediaProviderAvailability(
            configured=True,
            connected=False,
            status="configured_unverified",
            detail="Higgsfield connectivity not verified at startup (no quota spent)",
        )


def _storage_root():
    return Path(settings.media_storage_path)
