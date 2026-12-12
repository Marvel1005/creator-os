"""Research request and result schemas."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class TopicDiscoveryRequest(BaseModel):
    workspace_id: str = Field(min_length=1, max_length=36)
    niche_id: str = Field(min_length=1, max_length=36)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    target_audience: str = Field(min_length=2, max_length=300)
    language: str = Field(min_length=2, max_length=50, default="en")
    tone: str = Field(min_length=2, max_length=100, default="informative")
    number_of_topics: int = Field(default=5, ge=1, le=20)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class DiscoveredTopicRead(BaseModel):
    id: str
    workspace_id: str
    niche_id: str
    title: str
    description: str | None
    content_angle: str | None
    suggested_format: str | None
    target_audience: str | None
    potential_hook: str | None
    why_relevant: str | None
    research_status: str
    topic_status: str
    opportunity_score: float | None
    score_factors: dict[str, Any] | None
    source_keywords: list[str] | None
    created_at: str
    updated_at: str


class ResearchRequest(BaseModel):
    workspace_id: str = Field(min_length=1, max_length=36)
    niche_id: str = Field(min_length=1, max_length=36)
    topic_id: str = Field(min_length=1, max_length=36)
    research_question: str = Field(min_length=2, max_length=500)
    max_sources: int = Field(default=10, ge=1, le=50)
    research_provider: str | None = Field(default=None, max_length=30)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class SourceRead(BaseModel):
    id: str
    workspace_id: str
    research_report_id: str
    url: str
    title: str | None
    publisher: str | None
    published_at: str | None
    retrieved_at: str
    retrieved_from: str
    access_status: str | None
    content_excerpt: str | None


class ClaimRead(BaseModel):
    id: str
    workspace_id: str
    research_report_id: str
    claim_text: str
    claim_type: str
    confidence: str | None
    source_summary: str | None
    evidence_excerpt: str | None
    verification_note: str | None


class ResearchReportRead(BaseModel):
    id: str
    workspace_id: str
    niche_id: str
    topic_id: str
    research_question: str | None
    topic_overview: str | None
    key_findings: list[str] | None
    knowledge_gaps: list[str] | None
    conflicting_information: list[str] | None
    research_confidence: str | None
    coverage_limitation: str | None
    status: str
    error_code: str | None
    error_message: str | None
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    estimated_cost: float | None
    actual_cost: float | None
    duration_ms: int | None
    started_at: str | None
    completed_at: str | None
    attempt: int
    sources: list[SourceRead] = []
    claims: list[ClaimRead] = []
