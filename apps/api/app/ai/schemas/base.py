from typing import Any, Literal

from pydantic import BaseModel, Field


class Message(BaseModel):
    role: Literal["system", "user"]
    content: str = Field(min_length=1)


class ModelConfig(BaseModel):
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int | None = Field(default=None, ge=1)
    response_schema: dict[str, Any] | None = None
    timeout_seconds: int | None = Field(default=None, ge=1)


class ProviderCapabilities(BaseModel):
    structured_output: bool = False
    system_messages: bool = True
    streaming: bool = False
    local: bool = False
    paid: bool = False


class ProviderStatus(BaseModel):
    name: str
    configured: bool
    enabled: bool
    status: Literal[
        "operational", "disconnected", "unconfigured", "disabled", "configured_unverified"
    ]
    capabilities: ProviderCapabilities
    models: list[str] = Field(default_factory=list)
    detail: str = ""


class ProviderResponse(BaseModel):
    provider: str
    model: str
    content: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    estimated_cost: float | None = None
    actual_cost: float | None = None
    duration_ms: int = 0
    finish_reason: str | None = None
    request_id: str | None = None


class OllamaStatus(BaseModel):
    connected: bool
    models: list[str] = Field(default_factory=list)
    detail: str = ""
