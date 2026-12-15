"""Phase 5 Media Generation Engine API routes (Bearer + workspace ownership)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai.media import media_service
from app.ai.media.providers.factory import get_media_provider_factory
from app.ai.media.schemas import (
    AssetType,
    GenerateAllRequest,
    ImageRequest,
    RegenerateRequest,
    StockDownloadRequest,
    StockSearchRequest,
    VoiceoverRequest,
    VideoRequest,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.errors import NotFoundError
from app.models.user import Workspace
from app.security.rate_limit import enforce_rate_limit
from app.workers.dispatcher import dispatch_media_generation

router = APIRouter(prefix="/media")


def _owned_workspace_ids(db: Session, user_id: str) -> list[str]:
    return [
        str(w.id)
        for w in db.query(Workspace).filter(Workspace.owner_id == user_id).all()
    ]


# --- Provider capabilities ---


@router.get("/providers", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def list_media_providers(user=Depends(get_current_user)) -> list[dict]:
    """Report configured media providers and their capabilities (no secrets)."""
    from app.ai.media.providers.base import MediaProviderAvailability

    out: list[dict] = []
    factory = get_media_provider_factory()
    for media_type in ("tts", "image", "stock", "video"):
        try:
            provider = factory(media_type, None)
        except Exception:
            continue
        avail = provider.check_availability()
        out.append(
                {
                    "media_type": media_type,
                    "name": provider.name,
                    "configured": avail.configured,
                    "enabled": provider.is_enabled(),
                    "status": avail.status,
                    "capabilities": {
                        "local": provider.capabilities.local,
                        "paid": provider.capabilities.paid,
                        "generates_audio": provider.capabilities.generates_audio,
                        "generates_images": provider.capabilities.generates_images,
                        "searches_stock": provider.capabilities.searches_stock,
                        "generates_video": provider.capabilities.generates_video,
                    },
                    "detail": avail.detail,
                }
            )
    return out


# --- Voiceover ---


@router.post(
    "/scripts/{script_id}/voiceover",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def create_voiceover(
    script_id: str,
    payload: VoiceoverRequest,
    background: bool = Query(default=False),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_media_provider_factory),
) -> dict:
    from app.ai.media.media_service import generate_voiceover

    asset = generate_voiceover(
        db, script_id, payload.section_id, str(user.id), provider_factory,
        provider=payload.provider, model=payload.model,
    )
    return asset


# --- Scene image ---


@router.post(
    "/scripts/{script_id}/scenes/{scene_id}/image",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def create_scene_image(
    script_id: str,
    scene_id: str,
    payload: ImageRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_media_provider_factory),
) -> dict:
    from app.ai.media.media_service import generate_scene_image

    return generate_scene_image(
        db, script_id, scene_id, str(user.id), provider_factory,
        provider=payload.provider, model=payload.model,
    )


# --- Scene video ---


@router.post(
    "/scripts/{script_id}/scenes/{scene_id}/video",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def create_scene_video(
    script_id: str,
    scene_id: str,
    payload: VideoRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_media_provider_factory),
) -> dict:
    from app.ai.media.media_service import generate_scene_video

    return generate_scene_video(
        db, script_id, scene_id, str(user.id), provider_factory,
        provider=payload.provider, model=payload.model,
    )


# --- Stock media ---


@router.get(
    "/scripts/{script_id}/stock/search",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def stock_search(
    script_id: str,
    query: str,
    per_page: int = Query(default=10, ge=1, le=50),
    provider: str | None = Query(default=None),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_media_provider_factory),
) -> dict:
    from app.ai.media.media_service import search_stock

    return search_stock(
        db, script_id, str(user.id), query, provider_factory,
        provider=provider, per_page=per_page,
    )


@router.post(
    "/scripts/{script_id}/stock/download",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def stock_download(
    script_id: str,
    payload: StockDownloadRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_media_provider_factory),
) -> dict:
    from app.ai.media.media_service import download_stock

    return download_stock(
        db, script_id, payload.scene_id, str(user.id), provider_factory,
        provider=payload.provider, asset_ref=payload.asset,
        authorized=payload.authorized,
    )


# --- Asset library ---


@router.get(
    "/scripts/{script_id}/assets",
    response_model=list[dict],
    dependencies=[Depends(enforce_rate_limit)],
)
def list_assets(
    script_id: str,
    asset_type: AssetType | None = Query(default=None),
    section_id: str | None = Query(default=None),
    scene_id: str | None = Query(default=None),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    from app.ai.media.media_service import list_media_assets

    return list_media_assets(
        db, script_id, str(user.id),
        asset_type=asset_type, section_id=section_id, scene_id=scene_id,
    )


@router.get(
    "/assets/{asset_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_asset(
    asset_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.ai.media.media_service import get_media_asset

    return get_media_asset(db, asset_id, str(user.id))


@router.post(
    "/assets/{asset_id}/regenerate",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def regenerate_asset(
    asset_id: str,
    payload: RegenerateRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_media_provider_factory),
) -> dict:
    from app.ai.media.media_service import regenerate_media_asset

    return regenerate_media_asset(
        db, asset_id, str(user.id), provider_factory,
        provider=payload.provider, model=payload.model,
    )


@router.delete(
    "/assets/{asset_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def delete_asset(
    asset_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    from app.ai.media.media_service import delete_media_asset

    delete_media_asset(db, asset_id, str(user.id))
    return {"status": "deleted", "asset_id": asset_id}


# --- Background: generate all missing media for a script ---


@router.post(
    "/scripts/{script_id}/generate",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def generate_all_media(
    script_id: str,
    payload: GenerateAllRequest,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_media_provider_factory),
) -> dict:
    from app.ai.media.media_service import execute_media_generation

    if not background:
        return execute_media_generation(
            db, script_id, str(user.id), provider_factory
        )
    task_id = dispatch_media_generation(script_id, str(user.id))
    return {"script_id": script_id, "task_id": task_id, "status": "queued"}
