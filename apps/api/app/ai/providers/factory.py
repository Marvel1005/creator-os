from collections.abc import Callable

from app.ai.exceptions import ProviderUnavailableError
from app.ai.providers.base import BaseLLMProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.ollama import OllamaProvider
from app.config import settings

ProviderFactory = Callable[[str | None, str | None], BaseLLMProvider]


def get_provider(name: str | None = None, model: str | None = None, cfg=None) -> BaseLLMProvider:
    cfg = cfg or settings
    provider_name = (name or cfg.llm_provider).lower()
    if provider_name == "ollama":
        return OllamaProvider(model or cfg.ollama_model, cfg)
    if provider_name == "gemini":
        if not cfg.gemini_api_key:
            raise ProviderUnavailableError("Gemini API key is not configured")
        if not cfg.allow_paid_providers:
            raise ProviderUnavailableError(
                "Gemini is a paid provider and is not enabled; set ALLOW_PAID_PROVIDERS=true "
                "and configure a budget first"
            )
        return GeminiProvider(cfg.gemini_api_key, model or cfg.gemini_model, cfg)
    if provider_name == "mock":
        if cfg.app_env == "production":
            raise ProviderUnavailableError("Mock provider is disabled in production")
        return MockLLMProvider(model or "mock-model", cfg)
    raise ProviderUnavailableError(f"Unknown LLM provider: {provider_name}")


def get_provider_factory() -> ProviderFactory:
    """FastAPI dependency; overridable in tests for explicit mock providers."""
    return get_provider
