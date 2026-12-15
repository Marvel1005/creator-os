"""Phase 5 media provider adapter tests (deterministic mocks only)."""

import os
from pathlib import Path

import pytest

from app.ai.exceptions import ProviderError, ProviderUnavailableError
from app.ai.media.providers.factory import get_media_provider
from app.ai.media.providers.images.mock import MockImageProvider
from app.ai.media.providers.stock.base import StockSearchRequest
from app.ai.media.providers.stock.mock import MockStockProvider
from app.ai.media.providers.tts.base import TTSRequest
from app.ai.media.providers.tts.mock import MockTTSProvider
from app.ai.media.providers.video.base import VideoRequest
from app.ai.media.providers.video.mock import MockVideoProvider
from app.config import settings


def _tts_provider(**kwargs):
    return MockTTSProvider(cfg=settings, **kwargs)


def _image_provider(**kwargs):
    return MockImageProvider(cfg=settings, **kwargs)


def _stock_provider(**kwargs):
    return MockStockProvider(cfg=settings, **kwargs)


# --- TTS ---


def test_mock_tts_synthesizes_audio_file():
    provider = _tts_provider(duration_seconds=4)
    result = provider.synthesize(TTSRequest(text="Hello world", voice=None, language="en"))
    path = Path(result.audio_path)
    assert path.exists()
    assert result.mime_type == "audio/wav"
    assert result.file_size_bytes > 0
    assert result.duration_seconds == 4
    assert result.cost == 0.0
    assert result.provider == "mock"


def test_mock_tts_fail_raises():
    provider = _tts_provider(fail=True)
    with pytest.raises(ProviderError):
        provider.synthesize(TTSRequest(text="x", voice=None, language="en"))


def test_mock_tts_availability():
    provider = _tts_provider()
    avail = provider.check_availability()
    assert avail.configured is True
    assert avail.connected is True
    assert avail.status == "operational"


# --- Images ---


def _image_generate(provider, prompt="a scene"):
    from app.ai.media.providers.images.base import ImageRequest

    return provider.generate_image(ImageRequest(prompt=prompt))


def test_mock_image_generates_valid_png_real():
    provider = _image_provider(width=256, height=128)
    result = _image_generate(provider, "a sunset scene")
    path = Path(result.image_path)
    assert path.exists()
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG")  # valid PNG signature
    assert result.mime_type == "image/png"
    assert result.file_size_bytes > 0
    assert result.width == 256
    assert result.height == 128
    assert result.cost == 0.0
    assert result.prompt == "a sunset scene"


def test_mock_image_fail_raises():
    provider = _image_provider(fail=True)
    with pytest.raises(ProviderError):
        _image_generate(provider, "x")


# --- Stock ---


def test_mock_stock_search_returns_deterministic_assets():
    provider = _stock_provider()
    result = provider.search(StockSearchRequest(query="passkeys", per_page=5))
    assert result.query == "passkeys"
    assert 1 <= result.total <= 5
    assert len(result.assets) == result.total
    for a in result.assets:
        assert a.id and a.title and a.url
        assert a.license == "mock-deterministic"
        assert a.provider == "mock"


def test_mock_stock_search_empty_mode():
    provider = _stock_provider(empty=True)
    result = provider.search(StockSearchRequest(query="x", per_page=10))
    assert result.total == 0
    assert result.assets == []


def test_mock_stock_fail_raises():
    provider = _stock_provider(fail=True)
    with pytest.raises(ProviderError):
        provider.search(StockSearchRequest(query="x"))


def test_mock_stock_download_requires_authorization():
    provider = _stock_provider()
    from app.ai.media.providers.stock.base import StockAsset

    asset = StockAsset(
        id="s1", title="t", url="https://example.com/s1",
        provider="mock", license="mock-deterministic",
    )
    with pytest.raises(Exception):
        provider.download(asset, authorized=False)
    info = provider.download(asset, authorized=True)
    assert info["asset_id"] == "s1"
    assert info["source_url"] == "https://example.com/s1"


# --- Pexels (credential-gated, never auto-selected) ---


def test_pexels_unconfigured_without_key(monkeypatch):
    monkeypatch.setattr(settings, "pexels_api_key", "")
    provider = get_media_provider("stock", "pexels", settings)
    assert provider.is_configured() is False
    avail = provider.check_availability()
    assert avail.status == "unconfigured"


# --- Video ---


def _video_provider(**kwargs):
    return MockVideoProvider(cfg=settings, **kwargs)


def _video_generate(provider, prompt="a scene"):
    return provider.generate_video(VideoRequest(prompt=prompt))


def test_mock_video_generates_valid_mp4():
    provider = _video_provider(width=512, height=512, duration_seconds=5)
    result = _video_generate(provider, "a sunset scene")
    path = Path(result.video_path)
    assert path.exists()
    data = path.read_bytes()
    assert data[4:8] == b"ftyp"  # valid MP4 signature
    assert result.mime_type == "video/mp4"
    assert result.file_size_bytes > 0
    assert result.width == 512
    assert result.height == 512
    assert result.duration_seconds == 5
    assert result.cost == 0.0
    assert result.provider == "mock"


def test_mock_video_fail_raises():
    provider = _video_provider(fail=True)
    with pytest.raises(ProviderError):
        _video_generate(provider, "x")


def test_mock_video_availability():
    provider = _video_provider()
    avail = provider.check_availability()
    assert avail.configured is True
    assert avail.connected is True
    assert avail.status == "operational"


# --- Hugging Face (credential-gated, never auto-selected) ---


def test_huggingface_unconfigured_without_key(monkeypatch):
    monkeypatch.setattr(settings, "huggingface_api_key", "")
    provider = get_media_provider("video", "huggingface", settings)
    assert provider.is_configured() is False
    avail = provider.check_availability()
    assert avail.status == "unconfigured"


# --- Higgsfield (credential-gated, never auto-selected) ---


def test_higgsfield_unconfigured_without_key(monkeypatch):
    monkeypatch.setattr(settings, "higgsfield_api_key", "")
    provider = get_media_provider("video", "higgsfield", settings)
    assert provider.is_configured() is False
    avail = provider.check_availability()
    assert avail.status == "unconfigured"


# --- Agnes Video Generator (free LLM video generator, credential-gated) ---


def test_agnes_unconfigured_without_key(monkeypatch):
    monkeypatch.setattr(settings, "agnes_api_key", "")
    provider = get_media_provider("video", "agnes", settings)
    assert provider.is_configured() is False
    avail = provider.check_availability()
    assert avail.status == "unconfigured"
