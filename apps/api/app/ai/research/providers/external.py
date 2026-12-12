"""Optional external search provider adapter.

Only instantiated when RESEARCH_EXTERNAL_SEARCH_URL and
RESEARCH_EXTERNAL_SEARCH_KEY are configured. Not mandatory for CreatorOS.
"""

import time
from datetime import datetime, timezone

import httpx

from app.ai.exceptions import ProviderUnavailableError
from app.ai.providers.base import sanitize_error
from app.ai.research.providers.base import (
    BaseResearchProvider,
    ResearchProviderAvailability,
    ResearchProviderCapabilities,
)
from app.ai.research.schemas.base import ResearchQuery, SourceRetrieval
from app.config import settings


class ExternalSearchProvider(BaseResearchProvider):
    name = "external"
    capabilities = ResearchProviderCapabilities(
        web_search=True,
        full_retrieval=False,
        dated_evidence=False,
        paid=True,
        zero_cost=False,
    )

    def __init__(self, cfg=None):
        super().__init__(cfg or settings)
        self.base_url = (self.cfg.research_external_search_url or "").rstrip("/")
        self.api_key = self.cfg.research_external_search_key or ""
        if not self.base_url or not self.api_key:
            raise ProviderUnavailableError(
                "External search provider requires RESEARCH_EXTERNAL_SEARCH_URL "
                "and RESEARCH_EXTERNAL_SEARCH_KEY"
            )
        self.timeout = getattr(self.cfg, "research_timeout_seconds", 30)

    def search(self, query: ResearchQuery) -> list[SourceRetrieval]:
        started = time.perf_counter()
        try:
            with httpx.Client(
                timeout=self.timeout,
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "User-Agent": "CreatorOS/0.1 (research)",
                },
            ) as client:
                response = client.get(
                    self.base_url,
                    params={"q": query.query, "limit": str(query.max_results)},
                )
                response.raise_for_status()
                data = response.json()
        except Exception as exc:
            return [
                SourceRetrieval(
                    url="",
                    title=None,
                    publisher="external",
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                    retrieved_from="external",
                    access_status="failed",
                    content_excerpt=None,
                    source_metadata={"error": sanitize_error(exc, 300)},
                )
            ]

        results: list[SourceRetrieval] = []
        items = data.get("results", data.get("items", [])) if isinstance(data, dict) else []
        for item in items[: query.max_results]:
            results.append(
                SourceRetrieval(
                    url=item.get("url", ""),
                    title=item.get("title"),
                    publisher=item.get("source", "external"),
                    published_at=item.get("date"),
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                    retrieved_from="external",
                    access_status="ok" if item.get("url") else "partial",
                    content_excerpt=item.get("snippet") or item.get("description"),
                    source_metadata={
                        "raw": item,
                        "duration_ms": int((time.perf_counter() - started) * 1000),
                    },
                )
            )
        return results

    def check_availability(self) -> ResearchProviderAvailability:
        if not self.base_url or not self.api_key:
            return ResearchProviderAvailability(
                configured=False,
                connected=False,
                status="unconfigured",
                detail="RESEARCH_EXTERNAL_SEARCH_URL / KEY not set",
            )
        return ResearchProviderAvailability(
            configured=True,
            connected=False,
            status="configured_unverified",
            detail="Configured; live connectivity not verified",
        )
