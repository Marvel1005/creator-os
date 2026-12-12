"""Wikipedia/Wikimedia research provider.

Zero-cost, no API key required. Uses the MediaWiki Action API:
https://www.mediawiki.org/wiki/API:Main_page

Coverage limitation: Wikipedia is a starting source, not comprehensive web
research. Results are clearly marked as Wikipedia-sourced.
"""

import time
from datetime import datetime, timezone

import httpx

from app.ai.research.providers.base import (
    BaseResearchProvider,
    ResearchProviderAvailability,
    ResearchProviderCapabilities,
)
from app.ai.research.schemas.base import ResearchQuery, SourceRetrieval
from app.config import settings


class WikipediaProvider(BaseResearchProvider):
    name = "wikipedia"
    capabilities = ResearchProviderCapabilities(
        web_search=True,
        full_retrieval=True,
        dated_evidence=True,
        paid=False,
        zero_cost=True,
    )

    def __init__(self, cfg=None, client: httpx.Client | None = None):
        super().__init__(cfg or settings)
        self.base_url = "https://en.wikipedia.org/w/api.php"
        self.timeout = getattr(self.cfg, "research_timeout_seconds", 30)
        self._client = client

    def _new_client(self) -> tuple[httpx.Client, bool]:
        if self._client is not None:
            return self._client, False
        return (
            httpx.Client(
                timeout=self.timeout,
                headers={"User-Agent": "CreatorOS/0.1 (research; contact: creatoros@example.com)"},
            ),
            True,
        )

    def _search_pages(self, client: httpx.Client, query: str, limit: int) -> list[dict]:
        params = {
            "action": "query",
            "list": "search",
            "srsearch": query,
            "srlimit": str(min(max(limit, 1), 50)),
            "format": "json",
        }
        response = client.get(self.base_url, params=params)
        response.raise_for_status()
        data = response.json()
        return data.get("query", {}).get("search", [])

    def _get_extract(self, client: httpx.Client, title: str) -> dict:
        params = {
            "action": "query",
            "prop": "extracts|info",
            "exintro": "1",
            "explaintext": "1",
            "inprop": "url|protection",
            "titles": title,
            "format": "json",
        }
        response = client.get(self.base_url, params=params)
        response.raise_for_status()
        data = response.json()
        pages = data.get("query", {}).get("pages", {})
        return next(iter(pages.values()), {})

    def search(self, query: ResearchQuery) -> list[SourceRetrieval]:
        started = time.perf_counter()
        client, owned = self._new_client()
        try:
            hits = self._search_pages(client, query.query, query.max_results)
        except Exception as exc:  # provider failure is graceful
            if owned:
                client.close()
            return [
                SourceRetrieval(
                    url="",
                    title=None,
                    publisher="Wikipedia",
                    retrieved_at=datetime.now(timezone.utc).isoformat(),
                    retrieved_from="wikipedia",
                    access_status="failed",
                    content_excerpt=None,
                    source_metadata={"error": str(exc)[:300], "duration_ms": 0},
                )
            ]

        results: list[SourceRetrieval] = []
        try:
            for hit in hits:
                title = hit.get("title", "")
                snippet = hit.get("snippet", "")
                page_id = hit.get("pageid")
                try:
                    page = self._get_extract(client, title)
                except Exception:
                    page = {}
                url = page.get("fullurl", f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}")
                extract = page.get("extract", "")
                timestamp = page.get("touched")
                results.append(
                    SourceRetrieval(
                        url=url,
                        title=title,
                        publisher="Wikipedia",
                        published_at=timestamp,
                        retrieved_at=datetime.now(timezone.utc).isoformat(),
                        retrieved_from="wikipedia",
                        access_status="ok" if extract else ("partial" if snippet else "unavailable"),
                        content_excerpt=(extract or snippet)[:2000],
                        source_metadata={
                            "pageid": page_id,
                            "snippet": snippet,
                            "extract_length": len(extract),
                            "duration_ms": int((time.perf_counter() - started) * 1000),
                        },
                    )
                )
        finally:
            if owned:
                client.close()
        return results

    def check_availability(self) -> ResearchProviderAvailability:
        try:
            with httpx.Client(timeout=10) as client:
                response = client.get(
                    self.base_url,
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": "test",
                        "srlimit": "1",
                        "format": "json",
                    },
                    headers={"User-Agent": "CreatorOS/0.1 (research)"},
                )
                response.raise_for_status()
            return ResearchProviderAvailability(
                configured=True,
                connected=True,
                status="operational",
                detail="Wikipedia API reachable",
            )
        except Exception as exc:
            return ResearchProviderAvailability(
                configured=True,
                connected=False,
                status="disconnected",
                detail=str(exc)[:300],
            )
