"""Stock media provider interface.

Searches stock media using storyboard keywords. Returns assets with previews,
source URL, creator/provider and license information. Downloads only
user-selected or explicitly authorized assets. Never assumes search availability
means commercial-use permission.
"""

from typing import Literal

from abc import ABC, abstractmethod

from app.ai.media.providers.base import BaseMediaProvider, MediaProviderCapabilities

from pydantic import BaseModel, Field


class StockAsset(BaseModel):
    id: str
    title: str
    url: str
    preview_url: str | None = None
    provider: str
    license: str
    creator: str | None = None
    width: int | None = None
    height: int | None = None
    duration_seconds: int | None = None
    file_size_bytes: int | None = None
    mime_type: str | None = None
    source_provenance: dict = Field(default_factory=dict)


class StockSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    per_page: int = Field(default=10, ge=1, le=50)
    media_type: Literal["image", "video", "all"] = Field(default="all")


class StockSearchResult(BaseModel):
    query: str
    assets: list[StockAsset]
    total: int


class BaseStockProvider(BaseMediaProvider, ABC):
    capabilities: MediaProviderCapabilities = MediaProviderCapabilities(
        searches_stock=True, local=True, paid=False
    )

    @abstractmethod
    def search(self, request: StockSearchRequest) -> StockSearchResult:
        """Search for stock assets matching the query."""

    @abstractmethod
    def download(self, asset: StockAsset, *, authorized: bool = False) -> dict:
        """Download a stock asset. `authorized` must be True for user-selected assets."""
