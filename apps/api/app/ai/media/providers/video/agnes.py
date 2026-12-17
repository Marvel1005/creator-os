"""Optional Agnes Video Generator provider.

Uses the Agnes AI API (https://apihub.agnes-ai.com/v1). Selected only when
``VIDEO_PROVIDER=agnes`` and ``AGNES_API_KEY`` is set. Supports text-to-video
and image-to-video models (e.g. agnes-video-2.5-flash).

Workflow per the official docs:
1. POST ``https://apihub.agnes-ai.com/v1/videos`` with JSON body and
   ``Authorization: Bearer <api-key>`` → returns ``job_id``, ``video_id``.
   Request fields: ``model``, ``prompt``, ``seconds`` (string ``"4"``–``"12"``),
   ``mode`` (``"text"``, ``"keyframe"``, or ``"reference"``),
   ``size`` (``"720P"``), ``aspect_ratio`` (text mode only).
   For image-to-video, use ``mode="keyframe"`` and ``first_frame=<data_url>``
   (base64 data URL of the reference image).
2. Poll ``GET https://apihub.agnes-ai.com/agnesapi?video_id=<VIDEO_ID>&model_name=agnes-video-2.5-flash``
   until the status is terminal: ``completed``, ``failed`` or ``cancelled``.
   ``completed`` returns media URL in ``url`` or ``metadata.url``.
3. For image-to-video, include ``first_frame`` in the generation request.

Agnes Video 2.5 Flash is currently free during a limited-time promotion
($0 / second for 720P output). No paid calls are made without explicit
authorization.

Commercial-use rights depend on Agnes AI's terms; recorded per-asset rather
than assumed.
"""

import base64
import hashlib
import mimetypes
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
            (cfg.agnes_base_url if cfg else "https://apihub.agnes-ai.com")
            .rstrip("/")
        )
        self.model = model or (cfg.video_model if cfg else None) or "agnes-video-2.5-flash"
        self._http_client: httpx.Client | None = None

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _client(self) -> httpx.Client:
        if self._http_client is None:
            self._http_client = httpx.Client(
                base_url=self.base_url,
                timeout=self.cfg.video_timeout_seconds,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json",
                },
            )
        return self._http_client

    def _image_to_data_url(self, image_path: str) -> str:
        """Convert a local image file to a base64 data URL for Agnes API.

        Agnes requires first_frame to be a publicly accessible URL or a
        base64-encoded image. Local file paths are not accessible to the
        Agnes service, so we embed the image as a data URL.
        """
        p = Path(image_path)
        if not p.exists():
            raise ProviderError(f"Image file not found: {image_path}")

        mime_type, _ = mimetypes.guess_type(str(p))
        if not mime_type:
            mime_type = "application/octet-stream"

        data = p.read_bytes()
        encoded = base64.b64encode(data).decode("ascii")
        return f"data:{mime_type};base64,{encoded}"

    def generate_video(self, request: VideoRequest) -> VideoResult:
        if not self.api_key:
            raise ProviderUnavailableError("Agnes API key is not configured")

        model_path = request.model or self.model
        is_image_to_video = bool(request.image_path)
        body: dict[str, Any] = {
            "model": model_path,
            "prompt": request.prompt,
            "seconds": str(request.duration_seconds or 5),
            "mode": "keyframe" if is_image_to_video else "text",
            "size": "720P",
        }
        # keyframe mode output follows the input image; aspect_ratio is rejected.
        # Only set aspect_ratio for text mode.
        if not is_image_to_video:
            body["aspect_ratio"] = request.aspect_ratio or "16:9"
        if is_image_to_video:
            body["first_frame"] = self._image_to_data_url(request.image_path)

        client = self._client()
        resp = client.post("/v1/videos", json=body)
        if resp.status_code == 401:
            raise ProviderUnavailableError("Agnes API key is invalid")
        if resp.status_code == 402:
            raise ProviderError("Agnes payment required: insufficient balance")
        if resp.status_code == 429:
            raise ProviderError("Agnes rate limit reached")
        resp.raise_for_status()
        submit_data = resp.json()

        job_id = submit_data["job_id"]
        video_id = submit_data.get("video_id", job_id)

        # Poll until terminal
        client = self._client()
        for _ in range(120):  # up to ~10 minutes at 5s intervals
            status_resp = client.get(
                "/agnesapi",
                params={"video_id": video_id, "model_name": model_path},
            )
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
            # Some responses place the URL under metadata.url
            metadata = status_data.get("metadata") or {}
            if isinstance(metadata, dict):
                video_url = metadata.get("url")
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
