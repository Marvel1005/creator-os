"""Research source schemas."""

from typing import Any, Literal

from pydantic import BaseModel, Field, HttpUrl


SourceAccessStatus = Literal["ok", "partial", "failed", "unavailable"]


class SourceRetrieval(BaseModel):
    """Normalized result of retrieving a single source."""

    url: str
    title: str | None = None
    publisher: str | None = None
    published_at: str | None = None
    retrieved_at: str
    retrieved_from: str
    access_status: SourceAccessStatus = "ok"
    content_excerpt: str | None = None
    source_metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResult(BaseModel):
    """A single search hit before full retrieval."""

    url: str
    title: str | None = None
    snippet: str | None = None
    provider: str
    relevance_score: float | None = None


class ResearchQuery(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    max_results: int = Field(default=10, ge=1, le=50)
    language: str = "en"
