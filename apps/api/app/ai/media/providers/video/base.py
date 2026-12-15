"""Video generation provider interface.

Generates video clips from text prompts and optional reference images.
Output is persisted as a file (never stored as a database BLOB).
"""

from typing import Literal

from abc import ABC, abstractmethod

from app.ai.media.providers.base import BaseMediaProvider, MediaProviderCapabilities

from pydantic import BaseModel, Field


class VideoRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    image_path: str | None = Field(default=None, max_length=500)
    aspect_ratio: str | None = Field(default=None, max_length=20)
    width: int | None = Field(default=None, ge=64, le=2048)
    height: int | None = Field(default=None, ge=64, le=2048)
    duration_seconds: int | None = Field(default=None, ge=1, le=600)
    model: str | None = Field(default=None, max_length=120)


class VideoResult(BaseModel):
    provider: str
    model: str
    video_path: str
    mime_type: str
    file_size_bytes: int
    width: int
    height: int
    duration_seconds: int
    cost: float | None = None
    request_id: str | None = None


class BaseVideoProvider(BaseMediaProvider, ABC):
    capabilities: MediaProviderCapabilities = MediaProviderCapabilities(
        generates_video=True, local=True, paid=False
    )

    @abstractmethod
    def generate_video(self, request: VideoRequest) -> VideoResult:
        """Generate a video from a text prompt and optional reference image.

        Returns the persisted video file path and metadata.
        """
