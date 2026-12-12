"""Research provider interface.

Each provider must:
- Accept a ResearchQuery.
- Return normalized SourceRetrieval objects.
- Report provider name and capabilities.
- Handle timeouts and errors gracefully.
- Never fabricate URLs, citations, dates or source contents.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal

from app.ai.research.schemas.base import ResearchQuery, SourceRetrieval


@dataclass
class ResearchProviderCapabilities:
    web_search: bool = False
    full_retrieval: bool = False
    dated_evidence: bool = False
    paid: bool = False
    zero_cost: bool = True


@dataclass
class ResearchProviderAvailability:
    configured: bool = True
    connected: bool = True
    status: Literal["operational", "disconnected", "unconfigured", "disabled", "configured_unverified"] = "operational"
    detail: str = ""


class BaseResearchProvider(ABC):
    name: str = "base"
    capabilities: ResearchProviderCapabilities = ResearchProviderCapabilities()

    def __init__(self, cfg=None):
        self.cfg = cfg

    @abstractmethod
    def search(self, query: ResearchQuery) -> list[SourceRetrieval]:
        """Search for and retrieve sources matching the query."""

    def check_availability(self) -> ResearchProviderAvailability:
        return ResearchProviderAvailability()

    def is_configured(self) -> bool:
        return True

    def is_enabled(self) -> bool:
        return True
