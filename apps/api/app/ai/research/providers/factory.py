"""Research provider factory.

Provider selection is configurable. Wikipedia is the default zero-cost provider.
Mock is for tests only. External search is optional and credential-gated.
"""

from collections.abc import Callable

from app.ai.research.providers.base import BaseResearchProvider
from app.ai.research.providers.mock import MockResearchProvider
from app.ai.research.providers.wikipedia import WikipediaProvider
from app.config import settings

ResearchProviderFactory = Callable[[str | None], BaseResearchProvider]


def get_provider(name: str | None = None, model: str | None = None, cfg=None) -> BaseResearchProvider:
    cfg = cfg or settings
    provider_name = (name or cfg.research_provider).lower()

    if provider_name == "wikipedia":
        return WikipediaProvider(cfg)
    if provider_name == "mock":
        if cfg.app_env == "production":
            from app.ai.exceptions import ProviderUnavailableError

            raise ProviderUnavailableError("Mock provider is disabled in production")
        return MockResearchProvider(cfg)
    if provider_name == "external":
        if not cfg.research_external_search_url or not cfg.research_external_search_key:
            from app.ai.exceptions import ProviderUnavailableError

            raise ProviderUnavailableError(
                "External research search is not configured; set "
                "RESEARCH_EXTERNAL_SEARCH_URL and RESEARCH_EXTERNAL_SEARCH_KEY"
            )
        # Deferred import so the adapter module can evolve independently.
        from app.ai.research.providers.external import ExternalSearchProvider

        return ExternalSearchProvider(cfg)
    from app.ai.exceptions import ProviderUnavailableError

    raise ProviderUnavailableError(f"Unknown research provider: {provider_name}")


def get_provider_factory() -> ResearchProviderFactory:
    """FastAPI dependency; overridable in tests for explicit mock providers."""
    return get_provider
