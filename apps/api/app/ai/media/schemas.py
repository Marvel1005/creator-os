"""Pydantic schemas for Phase 5 Media Generation Engine API."""

from typing import Any, Literal

from pydantic import BaseModel, Field

AssetType = Literal["tts", "image", "stock"]


class VoiceoverRequest(BaseModel):
    section_id: str = Field(min_length=1, max_length=64)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class ImageRequest(BaseModel):
    scene_id: str = Field(min_length=1, max_length=36)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class StockSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    per_page: int = Field(default=10, ge=1, le=50)
    provider: str | None = Field(default=None, max_length=30)


class StockAssetItem(BaseModel):
    id: str
    title: str
    url: str
    preview_url: str | None = None
    provider: str
    license: str
    creator: str | None = None
    width: int | None = None
    height: int | None = None
    source_provenance: dict = Field(default_factory=dict)


class StockSearchResult(BaseModel):
    query: str
    total: int
    assets: list[StockAssetItem]


class StockDownloadRequest(BaseModel):
    scene_id: str | None = Field(default=None, max_length=36)
    asset: dict[str, Any] = Field(default_factory=dict)
    authorized: bool = False
    provider: str | None = Field(default=None, max_length=30)


class RegenerateRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class GenerateAllRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)
