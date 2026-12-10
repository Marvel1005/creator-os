from typing import Literal

from pydantic import BaseModel, Field


class ContentIdea(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    hook: str = Field(min_length=3, max_length=400)
    description: str = Field(min_length=10, max_length=2000)
    target_audience: str = Field(min_length=3, max_length=300)
    content_angle: str = Field(min_length=3, max_length=1000)
    suggested_format: str = Field(min_length=2, max_length=100)
    estimated_duration_seconds: int = Field(ge=5, le=3600)
    platform_suggestions: list[str] = Field(min_length=1, max_length=5)
    originality_considerations: str = Field(min_length=3, max_length=1000)
    # Honest marker: this agent does not research, verify or claim trends.
    verification_status: Literal["unverified_creative_suggestion"] = "unverified_creative_suggestion"


class IdeaGenerationResult(BaseModel):
    ideas: list[ContentIdea] = Field(min_length=1, max_length=10)
