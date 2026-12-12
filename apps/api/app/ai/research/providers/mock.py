"""Deterministic mock research provider. Explicit selection only."""

from datetime import datetime, timezone

from app.ai.research.providers.base import (
    BaseResearchProvider,
    ResearchProviderAvailability,
    ResearchProviderCapabilities,
)
from app.ai.research.schemas.base import ResearchQuery, SourceRetrieval
from app.config import settings


class MockResearchProvider(BaseResearchProvider):
    name = "mock"
    capabilities = ResearchProviderCapabilities(
        web_search=True,
        full_retrieval=True,
        dated_evidence=True,
        paid=False,
        zero_cost=True,
    )

    def __init__(
        self,
        cfg=None,
        *,
        sources: list[dict] | None = None,
        fail: bool = False,
        empty: bool = False,
    ):
        super().__init__(cfg or settings)
        self.sources = list(sources or [])
        self.fail = fail
        self.empty = empty

    def search(self, query: ResearchQuery) -> list[SourceRetrieval]:
        if self.fail:
            raise RuntimeError("Mock research provider configured to fail")
        if self.empty:
            return []
        if self.sources:
            return [
                SourceRetrieval(
                    url=s.get("url", "https://example.com/mock"),
                    title=s.get("title", "Mock Source"),
                    publisher=s.get("publisher", "Mock Publisher"),
                    published_at=s.get("published_at"),
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                    retrieved_from="mock",
                    access_status=s.get("access_status", "ok"),
                    content_excerpt=s.get("content_excerpt", "Mock excerpt content."),
                    source_metadata=s.get("metadata", {}),
                )
                for s in self.sources
            ]
        return [
            SourceRetrieval(
                url="https://en.wikipedia.org/wiki/Mock_Topic",
                title="Mock Topic",
                publisher="Wikipedia",
                published_at="2026-01-01T00:00:00Z",
                retrieved_at=datetime.now(timezone.utc).isoformat(),
                retrieved_from="mock",
                access_status="ok",
                content_excerpt="This is a deterministic mock excerpt about the queried topic.",
                source_metadata={"mock": True},
            )
        ]

    def check_availability(self) -> ResearchProviderAvailability:
        return ResearchProviderAvailability(
            configured=True,
            connected=True,
            status="operational",
            detail="Deterministic test provider",
        )
