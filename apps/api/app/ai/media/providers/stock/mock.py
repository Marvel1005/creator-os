"""Deterministic mock stock provider. Explicit selection only; disabled in production."""

from datetime import datetime, timezone

from app.ai.media.providers.base import MediaProviderAvailability
from app.ai.media.providers.stock.base import (
    BaseStockProvider,
    StockAsset,
    StockSearchRequest,
    StockSearchResult,
)
from app.ai.exceptions import ProviderError
from app.config import settings


class MockStockProvider(BaseStockProvider):
    name = "mock"

    def __init__(self, cfg=None, *, fail: bool = False, empty: bool = False):
        super().__init__(cfg or settings)
        self.fail = fail
        self.empty = empty
        self.model = "mock-stock"

    def search(self, request: StockSearchRequest) -> StockSearchResult:
        if self.fail:
            raise ProviderError("Mock stock provider configured to fail")
        if self.empty:
            return StockSearchResult(query=request.query, assets=[], total=0)

        digest = __import__("hashlib").sha256(request.query.encode("utf-8")).hexdigest()
        n = min(max(1, int(digest[:1], 16) % 4 + 1), request.per_page)
        assets = []
        for i in range(n):
            suffix = digest[i * 2 : i * 2 + 8]
            assets.append(
                StockAsset(
                    id=f"mock-stock-{suffix}",
                    title=f"Mock stock asset {i + 1} for '{request.query}'",
                    url=f"https://example.com/mock-stock/{suffix}",
                    preview_url=f"https://example.com/mock-stock/{suffix}/preview.jpg",
                    provider="mock",
                    license="mock-deterministic",
                    creator="Mock Creator",
                    width=1280,
                    height=720,
                    source_provenance={"mock": True, "query": request.query, "index": i},
                )
            )
        return StockSearchResult(query=request.query, assets=assets, total=len(assets))

    def download(self, asset: StockAsset, *, authorized: bool = False) -> dict:
        if not authorized:
            from app.ai.exceptions import InvalidInputError

            raise InvalidInputError(
                "Stock assets must be explicitly authorized before download"
            )
        if self.fail:
            raise ProviderError("Mock stock provider configured to fail")
        return {
            "asset_id": asset.id,
            "storage_path": f"mock-stock-download/{asset.id}",
            "mime_type": asset.mime_type or "application/octet-stream",
            "file_size_bytes": asset.file_size_bytes,
            "source_url": asset.url,
            "source_creator": asset.creator,
            "source_license": asset.license,
        }

    def check_availability(self) -> MediaProviderAvailability:
        return MediaProviderAvailability(
            configured=True,
            connected=True,
            status="operational",
            detail="Deterministic test provider",
        )
