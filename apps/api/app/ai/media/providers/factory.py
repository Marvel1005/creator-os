"""Media provider factory.

Provider selection is configurable per media type:
- TTS: TTS_PROVIDER (mock | edge_tts)
- Image: IMAGE_PROVIDER (mock | pollinations)
- Stock: STOCK_PROVIDER (mock | pexels)
- Video: VIDEO_PROVIDER (mock | huggingface | higgsfield | krea | agnes)

Mock providers are deterministic and test-only; real adapters are opt-in and
never silently substituted for one another.
"""

from collections.abc import Callable

from app.ai.exceptions import ProviderUnavailableError
from app.ai.media.providers.base import BaseMediaProvider
from app.ai.media.providers.images.mock import MockImageProvider
from app.ai.media.providers.images.pollinations import PollinationsImageProvider
from app.ai.media.providers.stock.mock import MockStockProvider
from app.ai.media.providers.stock.pexels import PexelsProvider
from app.ai.media.providers.tts.edge_tts import EdgeTTSProvider
from app.ai.media.providers.tts.mock import MockTTSProvider
from app.ai.media.providers.video.huggingface import HuggingFaceVideoProvider
from app.ai.media.providers.video.higgsfield import HiggsfieldVideoProvider
from app.ai.media.providers.video.krea import KreaVideoProvider
from app.ai.media.providers.video.mock import MockVideoProvider
from app.ai.media.providers.video.agnes import AgnesVideoProvider
from app.config import settings

MediaProviderFactory = Callable[[str, str | None], BaseMediaProvider]


def _default_for(media_type: str, cfg) -> str:
    return {
        "tts": cfg.tts_provider,
        "image": cfg.image_provider,
        "stock": cfg.stock_provider,
        "video": cfg.video_provider,
    }.get(media_type, "mock")


def get_media_provider(media_type: str, name: str | None = None, cfg=None) -> BaseMediaProvider:
    """Build a provider for a media type.

    `media_type` is one of: "tts", "image", "stock", "video".
    """
    cfg = cfg or settings
    provider_name = (name or _default_for(media_type, cfg)).lower()

    if media_type == "tts":
        if provider_name == "mock":
            if cfg.app_env == "production":
                raise ProviderUnavailableError("Mock provider is disabled in production")
            return MockTTSProvider(cfg)
        if provider_name == "edge_tts":
            return EdgeTTSProvider(cfg)
        raise ProviderUnavailableError(f"Unknown TTS provider: {provider_name}")

    if media_type == "image":
        if provider_name == "mock":
            if cfg.app_env == "production":
                raise ProviderUnavailableError("Mock provider is disabled in production")
            return MockImageProvider(cfg)
        if provider_name == "pollinations":
            return PollinationsImageProvider(cfg)
        raise ProviderUnavailableError(f"Unknown image provider: {provider_name}")

    if media_type == "stock":
        if provider_name == "mock":
            if cfg.app_env == "production":
                raise ProviderUnavailableError("Mock provider is disabled in production")
            return MockStockProvider(cfg)
        if provider_name == "pexels":
            return PexelsProvider(cfg)
        raise ProviderUnavailableError(f"Unknown stock provider: {provider_name}")

    if media_type == "video":
        if provider_name == "mock":
            if cfg.app_env == "production":
                raise ProviderUnavailableError("Mock provider is disabled in production")
            return MockVideoProvider(cfg)
        if provider_name == "huggingface":
            return HuggingFaceVideoProvider(cfg)
        if provider_name == "higgsfield":
            return HiggsfieldVideoProvider(cfg)
        if provider_name == "krea":
            return KreaVideoProvider(cfg)
        if provider_name == "agnes":
            return AgnesVideoProvider(cfg)
        raise ProviderUnavailableError(f"Unknown video provider: {provider_name}")

    raise ProviderUnavailableError(f"Unknown media type: {media_type}")


def get_media_provider_factory() -> MediaProviderFactory:
    """FastAPI dependency; overridable in tests for explicit mock providers."""
    return get_media_provider
