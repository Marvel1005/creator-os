"""Optional Pexels stock-media adapter.

Credential-gated: only selected when `STOCK_PROVIDER=pexels` and
`PEXELS_API_KEY` is set. Search results are returned with license/creator info;
downloads require explicit authorization. Commercial-use rights depend on
Pexels' terms and are recorded per-asset rather than assumed.
"""

from typing import Any

import httpx

from app.ai.media.providers.base import MediaProviderAvailability, MediaProviderCapabilities
from app.ai.media.providers.stock.base import (
    BaseStockProvider,
    StockAsset,
    StockSearchRequest,
    StockSearchResult,
)
from app.ai.exceptions import ProviderError, ProviderUnavailableError
from app.config import settings


class PexelsProvider(BaseStockProvider):
    name = "pexels"
    capabilities = MediaProviderCapabilities(
        searches_stock=True, local=False, paid=False
    )

    def __init__(self, cfg=None):
        super().__init__(cfg or settings)
        self.api_key = (cfg.pexels_api_key if cfg else "") or ""
        self.base_url = (cfg.pexels_base_url if cfg else "https://api.pexels.com/v1").rstrip("/")

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def search(self, request: StockSearchRequest) -> StockSearchResult:
        if not self.api_key:
            raise ProviderUnavailableError("Pexels API key is not configured")
        headers = {"Authorization": self.api_key}
        params = {"query": request.query, "per_page": min(request.per_page, 50)}
        try:
            with httpx.Client(timeout=settings.media_timeout_seconds) as client:
                response = client.get(f"{self.base_url}/search", headers=headers, params=params)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"Pexels returned HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(f"Cannot reach Pexels: {exc}") from exc

        assets = []
        for item in data.get("photos", []):
            assets.append(
                StockAsset(
                    id=str(item.get("id")),
                    title=item.get("alt") or "Pexels photo",
                    url=item.get("src", {}).get("original", ""),
                    preview_url=item.get("src", {}).get("medium"),
                    provider="pexels",
                    license="pexels-license",
                    creator=item.get("photographer"),
                    width=item.get("width"),
                    height=item.get("height"),
                    source_provenance={"provider": "pexels", "photo_id": item.get("id")},
                )
            )
        return StockSearchResult(query=request.query, assets=assets, total=len(assets))

    def download(self, asset: StockAsset, *, authorized: bool = False) -> dict:
        if not authorized:
            from app.ai.exceptions import InvalidInputError

            raise InvalidInputError(
                "Stock assets must be explicitly authorized before download"
            )
        if not self.api_key:
            raise ProviderUnavailableError("Pexels API key is not configured")
        headers = {"Authorization": self.api_key}
        try:
            with httpx.Client(timeout=settings.media_timeout_seconds) as client:
                response = client.get(asset.url, headers=headers)
                response.raise_for_status()
                data = response.content
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"Pexels download returned HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(f"Cannot download from Pexels: {exc}") from exc

        if not data or len(data) < 100:
            raise ProviderError("Pexels returned an empty or invalid asset")

        mime_type = (
            response.headers.get("content-type") or asset.mime_type or "application/octet-stream"
        )
        return {
            "asset_id": asset.id,
            "storage_path": f"pexels-download/{asset.id}",
            "mime_type": mime_type,
            "file_size_bytes": len(data),
            "content_bytes": data,
            "source_url": asset.url,
            "source_creator": asset.creator,
            "source_license": asset.license,
        }

    def check_availability(self) -> MediaProviderAvailability:
        if not self.api_key:
            return MediaProviderAvailability(
                configured=False,
                connected=False,
                status="unconfigured",
                detail="PEXELS_API_KEY is not configured",
            )
        return MediaProviderAvailability(
            configured=True,
            connected=False,
            status="configured_unverified",
            detail="Pexels connectivity not verified at startup (no quota spent)",
        )
