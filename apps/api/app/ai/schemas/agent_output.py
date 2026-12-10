from typing import Any, Literal

from pydantic import BaseModel, Field


class IdeaGenerationRequest(BaseModel):
    workspace_id: str = Field(min_length=1, max_length=36)
    niche_id: str = Field(min_length=1, max_length=36)
    topic: str = Field(min_length=2, max_length=300)
    target_audience: str = Field(min_length=2, max_length=300)
    language: str = Field(min_length=2, max_length=50)
    tone: str = Field(min_length=2, max_length=100)
    number_of_ideas: int = Field(default=3, ge=1, le=10)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class AgentResult(BaseModel):
    run_id: str
    agent_name: str
    status: Literal["queued", "running", "succeeded", "failed"]
    output: dict[str, Any] | None = None
    task_id: str | None = None
    error_code: str | None = None
    error_message: str | None = None
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost: float | None = None
    actual_cost: float | None = None
    duration_ms: int | None = None
