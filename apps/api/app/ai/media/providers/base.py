"""Base media provider interface.

Follows the Phase 2/3 provider pattern (BaseLLMProvider / BaseResearchProvider):
- a small capabilities/availability report,
- an explicit `is_configured` / `is_enabled` gate,
- providers are never silently substituted for one another.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class MediaProviderCapabilities:
    local: bool = False
    paid: bool = False
    generates_audio: bool = False
    generates_images: bool = False
    searches_stock: bool = False
    generates_video: bool = False


@dataclass
class MediaProviderAvailability:
    configured: bool = True
    connected: bool = True
    status: str = "operational"
    detail: str = ""


class BaseMediaProvider(ABC):
    """Common base for every media provider adapter."""

    name: str = "base"
    capabilities: MediaProviderCapabilities = MediaProviderCapabilities()

    def __init__(self, cfg=None):
        self.cfg = cfg or _settings()
        # Each instance owns its capabilities copy (mirrors BaseLLMProvider).
        self.capabilities = type(self).capabilities.__class__(**self._cap_fields())

    def _cap_fields(self) -> dict:
        return {
            "local": self.capabilities.local,
            "paid": self.capabilities.paid,
            "generates_audio": self.capabilities.generates_audio,
            "generates_images": self.capabilities.generates_images,
            "searches_stock": self.capabilities.searches_stock,
            "generates_video": self.capabilities.generates_video,
        }

    @abstractmethod
    def check_availability(self) -> MediaProviderAvailability:
        """Report whether this provider can be used right now."""

    def is_configured(self) -> bool:
        return True

    def is_enabled(self) -> bool:
        return True


def _settings():
    from app.config import settings

    return settings
