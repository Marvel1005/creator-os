from collections.abc import Callable

from app.ai.exceptions import ProviderUnavailableError
from app.ai.providers.base import BaseLLMProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.openai_compat import OpenAICompatibleProvider
from app.config import settings

ProviderFactory = Callable[[str | None, str | None], BaseLLMProvider]


def _build_openai_compat(provider_name: str, model: str | None, cfg) -> OpenAICompatibleProvider:
    if provider_name == "groq":
        return OpenAICompatibleProvider(
            provider_name="groq",
            api_key=cfg.groq_api_key,
            base_url=cfg.groq_base_url,
            model=model or cfg.groq_model,
            cfg=cfg,
            paid=False,
        )
    if provider_name == "openrouter":
        chosen_model = model or cfg.openrouter_model
        is_paid = not chosen_model.endswith(":free")
        return OpenAICompatibleProvider(
            provider_name="openrouter",
            api_key=cfg.openrouter_api_key,
            base_url=cfg.openrouter_base_url,
            model=chosen_model,
            cfg=cfg,
            paid=is_paid,
            extra_headers={"X-Title": cfg.app_name},
        )
    if provider_name == "cerebras":
        return OpenAICompatibleProvider(
            provider_name="cerebras",
            api_key=cfg.cerebras_api_key,
            base_url=cfg.cerebras_base_url,
            model=model or cfg.cerebras_model,
            cfg=cfg,
            paid=False,
        )
    return OpenAICompatibleProvider(
        provider_name="openai_compat",
        api_key=cfg.openai_compat_api_key,
        base_url=cfg.openai_compat_base_url,
        model=model or cfg.openai_compat_model,
        cfg=cfg,
        paid=False,
    )


def get_provider(name: str | None = None, model: str | None = None, cfg=None) -> BaseLLMProvider:
    cfg = cfg or settings
    provider_name = (name or cfg.llm_provider).lower()
    if provider_name == "ollama":
        return OllamaProvider(model or cfg.ollama_model, cfg)
    if provider_name == "gemini":
        if not cfg.gemini_api_key:
            raise ProviderUnavailableError("Gemini API key is not configured")
        if not cfg.allow_paid_providers and not cfg.gemini_free_tier:
            raise ProviderUnavailableError(
                "Gemini is disabled; set GEMINI_FREE_TIER=true for AI Studio free tier "
                "or ALLOW_PAID_PROVIDERS=true with a budget"
            )
        return GeminiProvider(
            cfg.gemini_api_key,
            model or cfg.gemini_model,
            cfg,
            free_tier=bool(cfg.gemini_free_tier and not cfg.allow_paid_providers),
        )
    if provider_name in ("groq", "openrouter", "cerebras", "openai_compat"):
        provider = _build_openai_compat(provider_name, model, cfg)
        if not provider.is_configured():
            raise ProviderUnavailableError(f"{provider_name} API key or base URL is not configured")
        if not provider.is_enabled():
            raise ProviderUnavailableError(
                f"{provider_name} paid model requires ALLOW_PAID_PROVIDERS=true; use a ':free' model"
            )
        return provider
    if provider_name == "mock":
        if cfg.app_env == "production":
            raise ProviderUnavailableError("Mock provider is disabled in production")
        return MockLLMProvider(model or "mock-model", cfg)
    raise ProviderUnavailableError(f"Unknown LLM provider: {provider_name}")


def get_provider_factory() -> ProviderFactory:
    """FastAPI dependency; overridable in tests for explicit mock providers."""
    return get_provider
