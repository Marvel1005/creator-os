"""Research provider tests (deterministic, no external APIs)."""

import pytest

from app.ai.exceptions import ProviderUnavailableError
from app.ai.research.providers.base import ResearchProviderCapabilities
from app.ai.research.providers.factory import get_provider
from app.ai.research.providers.mock import MockResearchProvider
from app.ai.research.providers.wikipedia import WikipediaProvider
from app.ai.research.schemas.base import ResearchQuery, SourceRetrieval
from app.ai.research.utils.source_normalizer import deduplicate_sources, normalize_source
from app.config import settings


def test_wikipedia_provider_check_availability():
    class _FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "query": {
                    "search": [{"title": "Volcano", "snippet": "A volcano is...", "pageid": 1}],
                    "pages": {"1": {"fullurl": "https://en.wikipedia.org/wiki/Volcano", "extract": "Volcano extract."}},
                }
            }

    class _FakeClient:
        def get(self, url, params=None, headers=None):
            return _FakeResp()

        def close(self):
            pass

    provider = WikipediaProvider(settings, client=_FakeClient())
    sources = provider.search(ResearchQuery(query="Volcano", max_results=3))
    assert len(sources) == 1
    assert sources[0].url == "https://en.wikipedia.org/wiki/Volcano"
    assert sources[0].content_excerpt == "Volcano extract."
    assert provider.is_configured() is True


def test_wikipedia_extract_failure_falls_back_to_snippet():
    class _SearchOnlyClient:
        def __init__(self):
            self.calls = 0

        def get(self, url, params=None, headers=None):
            self.calls += 1
            if self.calls == 1:
                class _R:
                    def raise_for_status(self):
                        return None

                    def json(self):
                        return {"query": {"search": [{"title": "Test", "snippet": "Fallback snippet", "pageid": 42}]}}

                return _R()
            raise RuntimeError("transient extract error")

        def close(self):
            pass

    provider = WikipediaProvider(settings, client=_SearchOnlyClient())
    sources = provider.search(ResearchQuery(query="Test", max_results=2))
    assert len(sources) == 1
    assert sources[0].access_status == "partial"
    assert sources[0].content_excerpt == "Fallback snippet"


def test_wikipedia_capabilities():
    provider = WikipediaProvider(settings)
    caps = provider.capabilities
    assert caps.web_search is True
    assert caps.full_retrieval is True
    assert caps.zero_cost is True
    assert caps.paid is False


def test_mock_provider_deterministic():
    provider = MockResearchProvider()
    sources = provider.search(ResearchQuery(query="test topic", max_results=5))
    assert len(sources) == 1
    assert sources[0].title == "Mock Topic"
    assert sources[0].content_excerpt is not None
    assert sources[0].retrieved_from == "mock"


def test_mock_provider_custom_sources():
    custom = [
        {
            "url": "https://example.com/source1",
            "title": "Custom Source",
            "publisher": "Example Corp",
            "content_excerpt": "Custom excerpt text.",
        }
    ]
    provider = MockResearchProvider(sources=custom)
    sources = provider.search(ResearchQuery(query="test", max_results=5))
    assert len(sources) == 1
    assert sources[0].title == "Custom Source"
    assert sources[0].publisher == "Example Corp"


def test_mock_provider_failure():
    provider = MockResearchProvider(fail=True)
    with pytest.raises(RuntimeError):
        provider.search(ResearchQuery(query="test", max_results=5))


def test_mock_provider_empty():
    provider = MockResearchProvider(empty=True)
    sources = provider.search(ResearchQuery(query="test", max_results=5))
    assert sources == []


def test_factory_unknown_provider():
    with pytest.raises(ProviderUnavailableError):
        get_provider("nonexistent", None, settings)


def test_factory_external_without_credentials():
    with pytest.raises(ProviderUnavailableError):
        get_provider("external", None, settings)


def test_normalize_and_deduplicate():
    src = SourceRetrieval(
        url="  https://Example.com/Page  ",
        title="  Title  ",
        content_excerpt="  Excerpt  ",
        retrieved_at="2026-01-01T00:00:00Z",
        retrieved_from="test",
    )
    norm = normalize_source(src)
    assert norm.url == "https://Example.com/Page"
    assert norm.title == "Title"

    sources = [
        SourceRetrieval(url="https://a.com", title="A", retrieved_at="2026-01-01T00:00:00Z", retrieved_from="test"),
        SourceRetrieval(url="https://A.COM", title="Duplicate", retrieved_at="2026-01-01T00:00:00Z", retrieved_from="test"),
        SourceRetrieval(url="https://b.com", title="B", retrieved_at="2026-01-01T00:00:00Z", retrieved_from="test"),
    ]
    deduped = deduplicate_sources(sources, limit=10)
    assert len(deduped) == 2
    assert deduped[0].url == "https://a.com"
    assert deduped[1].url == "https://b.com"
