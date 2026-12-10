import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from app.ai.exceptions import AIError
from app.ai.schemas.base import Message, ModelConfig, ProviderCapabilities, ProviderResponse
from app.ai.utils.cost import actual_cost
from app.config import settings


@dataclass
class ProviderAvailability:
    configured: bool = True
    connected: bool = True
    models: list[str] = field(default_factory=list)
    detail: str = ""


def sanitize_error(exc: Exception, limit: int = 300) -> str:
    text = str(exc).replace("\n", " ")
    text = re.sub(r"(api[_-]?key|token|secret)\s*[:=]\s*\S+", r"\1=REDACTED", text, flags=re.I)
    text = re.sub(r"Bearer\s+\S+", "Bearer REDACTED", text, flags=re.I)
    return text[:limit] or exc.__class__.__name__


class BaseLLMProvider(ABC):
    name: str = "base"
    capabilities: ProviderCapabilities = ProviderCapabilities()

    def __init__(self, model: str, cfg=settings):
        self.model = model
        self.cfg = cfg
        # Each provider instance owns its capabilities; shared class-level
        # Pydantic objects would otherwise leak mutations across providers.
        self.capabilities = type(self).capabilities.model_copy(deep=True)

    @abstractmethod
    def generate(self, messages: list[Message], config: ModelConfig) -> ProviderResponse:
        """Generate a completion and normalize provider metadata."""

    def check_availability(self) -> ProviderAvailability:
        return ProviderAvailability(models=[self.model])

    def cost_for_tokens(self, input_tokens: int | None, output_tokens: int | None) -> float | None:
        return actual_cost(self.name, self.model, input_tokens, output_tokens, self.cfg)

    def is_configured(self) -> bool:
        return True

    def is_enabled(self) -> bool:
        return True


class MockProviderConfigurationError(AIError):
    pass
