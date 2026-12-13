"""Text-to-speech provider interface.

Generates narration audio for script sections. Output is persisted as a file
(never stored as a database BLOB). Voice configuration supports consistent
voice across episodes and scenes.
"""

from typing import Literal

from abc import ABC, abstractmethod

from app.ai.media.providers.base import BaseMediaProvider, MediaProviderCapabilities

from pydantic import BaseModel, Field


class TTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)
    voice: str | None = Field(default=None, max_length=100)
    language: str | None = Field(default=None, max_length=20)
    speed: float | None = Field(default=None, ge=0.25, le=4.0)
    tone: str | None = Field(default=None, max_length=100)
    output_format: Literal["wav", "mp3"] = Field(default="wav")


class TTSResult(BaseModel):
    provider: str
    model: str
    audio_path: str
    mime_type: str
    file_size_bytes: int
    duration_seconds: int | None = None
    cost: float | None = None
    request_id: str | None = None


class BaseTTSProvider(BaseMediaProvider, ABC):
    capabilities: MediaProviderCapabilities = MediaProviderCapabilities(
        generates_audio=True, local=True, paid=False
    )

    @abstractmethod
    def synthesize(self, request: TTSRequest) -> TTSResult:
        """Synthesize text to an audio file and return its persisted path."""
