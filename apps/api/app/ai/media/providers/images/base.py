"""Image generation provider interface.

Generates visuals from storyboard scene prompts. Supports aspect ratio /
resolution options and persists image files with metadata.
"""

from abc import ABC, abstractmethod

from app.ai.media.providers.base import BaseMediaProvider, MediaProviderCapabilities

from pydantic import BaseModel, Field


class ImageRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)
    aspect_ratio: str | None = Field(default=None, max_length=20)
    width: int | None = Field(default=None, ge=64, le=2048)
    height: int | None = Field(default=None, ge=64, le=2048)
    style_reference: str | None = Field(default=None, max_length=500)


class ImageResult(BaseModel):
    provider: str
    model: str
    image_path: str
    mime_type: str
    file_size_bytes: int
    width: int
    height: int
    cost: float | None = None
    request_id: str | None = None
    prompt: str = ""


class BaseImageProvider(BaseMediaProvider, ABC):
    capabilities: MediaProviderCapabilities = MediaProviderCapabilities(
        generates_images=True, local=True, paid=False
    )

    @abstractmethod
    def generate_image(self, request: ImageRequest) -> ImageResult:
        """Generate an image from a prompt and return its persisted path."""
