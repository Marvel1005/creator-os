"""Phase 5 Media Generation Engine application service.

Mirrors `studio_service.py` patterns: ownership checks, persisted AgentRun
tracking, idempotency keys, bounded retries, usage/cost accounting, and
immutable assets (regeneration creates a new row + file, never overwrites).
"""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.ai.exceptions import (
    InvalidInputError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.media.storage import delete_file, ext_for_mime, media_url_for, store_bytes
from app.ai.providers.base import sanitize_error
from app.ai.utils.retry import run_with_retry
from app.config import settings
from app.errors import ConflictError, NotFoundError
from app.models.agent_run import AgentRun
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene  # noqa: F401  (ensure registered)
from app.models.user import Workspace
from app.repositories import agent_run_repository as runs

_RETRYABLE = (ProviderError, ProviderTimeoutError, ProviderUnavailableError)


def _owned_script(db: Session, script_id: str, user_id: str):
    script = db.query(Script).filter(Script.id == script_id).first()
    if script is None:
        raise NotFoundError("SCRIPT_NOT_FOUND", "Script not found")
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == script.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if ws is None:
        raise NotFoundError("SCRIPT_NOT_FOUND", "Script not found")
    return script


def _idempotency_key(namespace: str, payload: dict[str, Any], user_id: str, attempt: int = 1) -> str:
    canonical = json.dumps(
        {"ns": namespace, "user_id": user_id, "payload": payload, "attempt": attempt},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _media_asset_read(a: MediaAsset) -> dict:
    return {
        "id": a.id,
        "workspace_id": a.workspace_id,
        "script_id": a.script_id,
        "section_id": a.section_id,
        "scene_id": a.scene_id,
        "asset_type": a.asset_type,
        "provider": a.provider,
        "model": a.model,
        "storage_path": a.storage_path,
        "storage_url": a.storage_url or media_url_for(a.storage_path),
        "mime_type": a.mime_type,
        "file_size_bytes": a.file_size_bytes,
        "width": a.width,
        "height": a.height,
        "duration_seconds": a.duration_seconds,
        "cost": float(a.cost or 0),
        "generation_settings": a.generation_settings or {},
        "status": a.status,
        "error_code": a.error_code,
        "error_message": a.error_message,
        "source_url": a.source_url,
        "source_creator": a.source_creator,
        "source_license": a.source_license,
        "source_provenance": a.source_provenance or {},
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


def _provider_for(provider_factory, media_type: str, provider_name: str | None, model_name: str | None, cfg):
    name = provider_name or {
        "tts": cfg.tts_provider,
        "image": cfg.image_provider,
        "stock": cfg.stock_provider,
        "video": cfg.video_provider,
    }[media_type]
    provider = provider_factory(media_type, name, cfg)
    # Override model when the caller explicitly requests one.
    if model_name:
        provider.model = model_name
    return provider


def _latest_ready_asset(
    db: Session, script_id: str, key: str, key_col: str, asset_type: str
) -> MediaAsset | None:
    """Find the latest ready media asset for a given key column and value."""
    best = None
    for a in (
        db.query(MediaAsset)
        .filter(MediaAsset.script_id == script_id, MediaAsset.asset_type == asset_type)
        .all()
    ):
        if getattr(a, key_col) != key:
            continue
        if a.status == "ready" and a.storage_path and (
            best is None or a.created_at > best.created_at
        ):
            best = a
    return best


# --- Requirements (read-only plan of what media a script still needs) ---


def list_media_requirements(db: Session, script_id: str, user_id: str) -> dict:
    script = _owned_script(db, script_id, user_id)
    if script.status != "ready":
        raise InvalidInputError("Script must be ready before media assets are generated")

    sections = list(script.active_sections or [])
    scenes = (
        db.query(StoryboardScene)
        .filter(StoryboardScene.script_id == script_id)
        .order_by(StoryboardScene.scene_number.asc())
        .all()
    )

    existing = (
        db.query(MediaAsset)
        .filter(MediaAsset.script_id == script_id)
        .order_by(MediaAsset.created_at.desc())
        .all()
    )

    def latest_for(asset_type: str, key: str, key_col) -> MediaAsset | None:
        best = None
        for a in existing:
            if a.asset_type != asset_type:
                continue
            if getattr(a, key_col) != key:
                continue
            if a.status == "ready" and (best is None or a.created_at > best.created_at):
                best = a
        return best

    section_items = []
    for sec in sections:
        sid = str(sec.get("section_id") or "")
        asset = latest_for("tts", sid, "section_id")
        section_items.append(
            {
                "section_id": sid,
                "heading": sec.get("heading"),
                "narration_text": sec.get("narration_text"),
                "estimated_duration_seconds": sec.get("estimated_duration_seconds"),
                "media_needed": "tts",
                "asset": _media_asset_read(asset) if asset else None,
                "status": asset.status if asset else "pending",
            }
        )

    scene_items = []
    for sc in scenes:
        asset = latest_for("image", str(sc.id), "scene_id")
        stock_asset = latest_for("stock", str(sc.id), "scene_id")
        visual_asset = asset or stock_asset
        scene_items.append(
            {
                "scene_id": str(sc.id),
                "scene_number": sc.scene_number,
                "section_id": sc.section_id,
                "image_prompt": sc.image_prompt,
                "stock_keywords": sc.stock_keywords or [],
                "estimated_duration_seconds": sc.estimated_duration_seconds,
                "media_needed": "image",
                "asset": _media_asset_read(visual_asset) if visual_asset else None,
                "stock_asset": _media_asset_read(stock_asset) if stock_asset else None,
                "status": visual_asset.status if visual_asset else "pending",
            }
        )

    return {
        "script_id": script_id,
        "workspace_id": script.workspace_id,
        "sections": section_items,
        "scenes": scene_items,
    }


# --- Voiceover (TTS) ---


def generate_voiceover(
    db: Session,
    script_id: str,
    section_id: str,
    user_id: str,
    provider_factory,
    cfg=settings,
    provider: str | None = None,
    model: str | None = None,
    regenerate: bool = False,
) -> dict:
    script = _owned_script(db, script_id, user_id)
    section = next(
        (s for s in (script.active_sections or []) if str(s.get("section_id")) == section_id),
        None,
    )
    if section is None:
        raise NotFoundError("SECTION_NOT_FOUND", "Section not found on script")

    text = str(section.get("narration_text") or "")
    if not text:
        raise InvalidInputError("Section has no narration text to synthesize")

    payload = {
        "text": text,
        "voice": None,
        "language": script.language,
        "speed": None,
        "tone": script.tone,
    }
    key = _idempotency_key("media_tts", payload | {"script_id": script_id, "section_id": section_id}, user_id)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    if not regenerate:
        existing = (
            db.query(MediaAsset)
            .filter(
                MediaAsset.script_id == script_id,
                MediaAsset.section_id == section_id,
                MediaAsset.asset_type == "tts",
                MediaAsset.idempotency_key == key,
                MediaAsset.created_at >= since,
                MediaAsset.status == "ready",
            )
            .order_by(MediaAsset.created_at.desc())
            .first()
        )
        if existing is not None:
            return _media_asset_read(existing)

    tts_provider = _provider_for(provider_factory, "tts", provider, model, cfg)
    if not tts_provider.capabilities.generates_audio:
        raise ProviderUnavailableError(f"Provider {tts_provider.name} cannot generate audio")

    run = runs.create_run(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name="media_tts",
        provider=tts_provider.name,
        model=tts_provider.model,
        input_payload=payload,
        status="running",
        idempotency_key=key,
    )

    def _synthesize():
        from app.ai.media.providers.tts.base import TTSRequest

        return run_with_retry(
            lambda: tts_provider.synthesize(
                TTSRequest(
                    text=text,
                    voice=None,
                    language=script.language,
                    speed=None,
                    tone=script.tone,
                )
            ),
            attempts=max(1, int(cfg.media_max_retries) + 1),
            retryable=_RETRYABLE,
        )

    result: Any = None
    usage = {"input_tokens": None, "output_tokens": None, "total_tokens": None, "estimated_cost": None, "actual_cost": None}
    try:
        result = _synthesize()
        usage = {
            "input_tokens": None,
            "output_tokens": None,
            "total_tokens": None,
            "estimated_cost": result.cost,
            "actual_cost": result.cost,
        }
        runs.finish_success(
            db, run,
            output={"audio_path": result.audio_path, "mime_type": result.mime_type},
            usage=usage,
            duration_ms=getattr(result, "duration_ms", 0) or 0,
        )
    except Exception as exc:
        runs.finish_failure(
            db, run,
            error_code=getattr(exc, "code", "PROVIDER_ERROR"),
            error_message=sanitize_error(exc),
            usage=usage,
        )
        raise

    # Persist the audio file under a content-addressed path and create the asset.
    import pathlib
    src = pathlib.Path(result.audio_path)
    data = src.read_bytes()
    stored_path, size = store_bytes(data, "tts", result.mime_type)

    asset = MediaAsset(
        workspace_id=script.workspace_id,
        script_id=script_id,
        section_id=section_id,
        asset_type="tts",
        provider=tts_provider.name,
        model=tts_provider.model,
        storage_path=str(stored_path),
        storage_url=media_url_for(str(stored_path)),
        mime_type=result.mime_type,
        file_size_bytes=size,
        duration_seconds=result.duration_seconds,
        cost=int((result.cost or 0) * 100),
        generation_settings={
            "text": text,
            "voice": None,
            "language": script.language,
            "tone": script.tone,
            "provider": tts_provider.name,
            "model": tts_provider.model,
        },
        status="ready",
        idempotency_key=key,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return _media_asset_read(asset)


# --- Scene image ---


def generate_scene_image(
    db: Session,
    script_id: str,
    scene_id: str,
    user_id: str,
    provider_factory,
    cfg=settings,
    provider: str | None = None,
    model: str | None = None,
    regenerate: bool = False,
) -> dict:
    script = _owned_script(db, script_id, user_id)
    scene = (
        db.query(StoryboardScene)
        .filter(StoryboardScene.id == scene_id, StoryboardScene.script_id == script_id)
        .first()
    )
    if scene is None:
        raise NotFoundError("SCENE_NOT_FOUND", "Storyboard scene not found")

    prompt = scene.image_prompt or f"Scene {scene.scene_number}: {scene.visual_concept}"
    if not prompt:
        raise InvalidInputError("Scene has no image prompt to visualize")

    payload = {"prompt": prompt, "scene_id": scene_id}
    key = _idempotency_key("media_image", payload | {"script_id": script_id}, user_id)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    if not regenerate:
        existing = (
            db.query(MediaAsset)
            .filter(
                MediaAsset.script_id == script_id,
                MediaAsset.scene_id == scene_id,
                MediaAsset.asset_type == "image",
                MediaAsset.idempotency_key == key,
                MediaAsset.created_at >= since,
                MediaAsset.status == "ready",
            )
            .order_by(MediaAsset.created_at.desc())
            .first()
        )
        if existing is not None:
            return _media_asset_read(existing)

    image_provider = _provider_for(provider_factory, "image", provider, model, cfg)
    if not image_provider.capabilities.generates_images:
        raise ProviderUnavailableError(f"Provider {image_provider.name} cannot generate images")

    from app.ai.media.providers.images.base import ImageRequest

    run = runs.create_run(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name="media_image",
        provider=image_provider.name,
        model=image_provider.model,
        input_payload=payload,
        status="running",
        idempotency_key=key,
    )

    try:
        result = run_with_retry(
            lambda: image_provider.generate_image(
                ImageRequest(
                    prompt=prompt,
                    aspect_ratio=None,
                    width=None,
                    height=None,
                    style_reference=None,
                )
            ),
            attempts=max(1, int(cfg.media_max_retries) + 1),
            retryable=_RETRYABLE,
        )
        usage = {
            "input_tokens": None,
            "output_tokens": None,
            "total_tokens": None,
            "estimated_cost": result.cost,
            "actual_cost": result.cost,
        }
        runs.finish_success(
            db, run,
            output={"image_path": result.image_path, "mime_type": result.mime_type},
            usage=usage,
            duration_ms=getattr(result, "duration_ms", 0) or 0,
        )
    except Exception as exc:
        runs.finish_failure(
            db, run,
            error_code=getattr(exc, "code", "PROVIDER_ERROR"),
            error_message=sanitize_error(exc),
        )
        raise

    import pathlib
    src = pathlib.Path(result.image_path)
    data = src.read_bytes()
    stored_path, size = store_bytes(data, "image", result.mime_type)

    asset = MediaAsset(
        workspace_id=script.workspace_id,
        script_id=script_id,
        scene_id=scene_id,
        asset_type="image",
        provider=image_provider.name,
        model=image_provider.model,
        storage_path=str(stored_path),
        storage_url=media_url_for(str(stored_path)),
        mime_type=result.mime_type,
        file_size_bytes=size,
        width=result.width,
        height=result.height,
        cost=int((result.cost or 0) * 100),
        generation_settings={
            "prompt": prompt,
            "aspect_ratio": None,
            "width": result.width,
            "height": result.height,
            "provider": image_provider.name,
            "model": image_provider.model,
        },
        status="ready",
        idempotency_key=key,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return _media_asset_read(asset)


# --- Scene video ---


def generate_scene_video(
    db: Session,
    script_id: str,
    scene_id: str,
    user_id: str,
    provider_factory,
    cfg=settings,
    provider: str | None = None,
    model: str | None = None,
    regenerate: bool = False,
) -> dict:
    script = _owned_script(db, script_id, user_id)
    scene = (
        db.query(StoryboardScene)
        .filter(StoryboardScene.id == scene_id, StoryboardScene.script_id == script_id)
        .first()
    )
    if scene is None:
        raise NotFoundError("SCENE_NOT_FOUND", "Storyboard scene not found")

    prompt = scene.image_prompt or f"Scene {scene.scene_number}: {scene.visual_concept}"
    if not prompt:
        raise InvalidInputError("Scene has no image prompt to visualize")

    # Find the latest ready image asset for this scene to use as reference
    visual_asset = _latest_ready_asset(db, script_id, str(scene.id), "scene_id", "image")

    payload = {
        "prompt": prompt,
        "scene_id": scene_id,
    }
    key = _idempotency_key("media_video", payload | {"script_id": script_id}, user_id)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    if not regenerate:
        existing = (
            db.query(MediaAsset)
            .filter(
                MediaAsset.script_id == script_id,
                MediaAsset.scene_id == scene_id,
                MediaAsset.asset_type == "video",
                MediaAsset.idempotency_key == key,
                MediaAsset.created_at >= since,
                MediaAsset.status == "ready",
            )
            .order_by(MediaAsset.created_at.desc())
            .first()
        )
        if existing is not None:
            return _media_asset_read(existing)

    video_provider = _provider_for(provider_factory, "video", provider, model, cfg)
    if not video_provider.capabilities.generates_video:
        raise ProviderUnavailableError(f"Provider {video_provider.name} cannot generate video")

    from app.ai.media.providers.video.base import VideoRequest

    video_req = VideoRequest(
        prompt=prompt,
        image_path=visual_asset.storage_path if visual_asset else None,
        width=None,
        height=None,
        duration_seconds=scene.estimated_duration_seconds or 5,
        model=model,
    )

    run = runs.create_run(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name="media_video",
        provider=video_provider.name,
        model=video_provider.model,
        input_payload=payload,
        status="running",
        idempotency_key=key,
    )

    try:
        result = run_with_retry(
            lambda: video_provider.generate_video(video_req),
            attempts=max(1, int(cfg.media_max_retries) + 1),
            retryable=_RETRYABLE,
        )
        usage = {
            "input_tokens": None,
            "output_tokens": None,
            "total_tokens": None,
            "estimated_cost": result.cost,
            "actual_cost": result.cost,
        }
        runs.finish_success(
            db, run,
            output={"video_path": result.video_path, "mime_type": result.mime_type},
            usage=usage,
            duration_ms=getattr(result, "duration_ms", 0) or 0,
        )
    except Exception as exc:
        runs.finish_failure(
            db, run,
            error_code=getattr(exc, "code", "PROVIDER_ERROR"),
            error_message=sanitize_error(exc),
        )
        raise

    import pathlib
    src = pathlib.Path(result.video_path)
    data = src.read_bytes()
    stored_path, size = store_bytes(data, "video", result.mime_type)

    asset = MediaAsset(
        workspace_id=script.workspace_id,
        script_id=script_id,
        scene_id=scene_id,
        asset_type="video",
        provider=video_provider.name,
        model=video_provider.model,
        storage_path=str(stored_path),
        storage_url=media_url_for(str(stored_path)),
        mime_type=result.mime_type,
        file_size_bytes=size,
        width=result.width,
        height=result.height,
        duration_seconds=result.duration_seconds,
        cost=int((result.cost or 0) * 100),
        generation_settings={
            "prompt": prompt,
            "image_path": visual_asset.storage_path if visual_asset else None,
            "width": result.width,
            "height": result.height,
            "duration_seconds": result.duration_seconds,
            "provider": video_provider.name,
            "model": video_provider.model,
        },
        status="ready",
        idempotency_key=key,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return _media_asset_read(asset)


# --- Stock media ---


def search_stock(
    db: Session,
    script_id: str,
    user_id: str,
    query: str,
    provider_factory,
    cfg=settings,
    provider: str | None = None,
    per_page: int = 10,
) -> dict:
    _owned_script(db, script_id, user_id)
    stock_provider = _provider_for(provider_factory, "stock", provider, None, cfg)
    if not stock_provider.capabilities.searches_stock:
        raise ProviderUnavailableError(f"Provider {stock_provider.name} cannot search stock media")

    from app.ai.media.providers.stock.base import StockSearchRequest

    result = stock_provider.search(StockSearchRequest(query=query, per_page=per_page))
    return {
        "query": result.query,
        "total": result.total,
        "assets": [
            {
                "id": a.id,
                "title": a.title,
                "url": a.url,
                "preview_url": a.preview_url,
                "provider": a.provider,
                "license": a.license,
                "creator": a.creator,
                "width": a.width,
                "height": a.height,
                "source_provenance": a.source_provenance,
            }
            for a in result.assets
        ],
    }


def download_stock(
    db: Session,
    script_id: str,
    scene_id: str | None,
    user_id: str,
    provider_factory,
    cfg=settings,
    provider: str | None = None,
    asset_ref: dict | None = None,
    authorized: bool = False,
) -> dict:
    script = _owned_script(db, script_id, user_id)
    if scene_id is not None:
        scene = (
            db.query(StoryboardScene)
            .filter(StoryboardScene.id == scene_id, StoryboardScene.script_id == script_id)
            .first()
        )
        if scene is None:
            raise NotFoundError("SCENE_NOT_FOUND", "Storyboard scene not found")

    if not asset_ref:
        raise InvalidInputError("A stock asset reference is required")
    if not authorized:
        raise InvalidInputError("Stock assets must be explicitly authorized before download")

    stock_provider = _provider_for(provider_factory, "stock", provider, None, cfg)
    if not stock_provider.capabilities.searches_stock:
        raise ProviderUnavailableError(f"Provider {stock_provider.name} cannot download stock media")

    from app.ai.media.providers.stock.base import StockAsset

    asset = StockAsset(
        id=str(asset_ref.get("id")),
        title=str(asset_ref.get("title", "")),
        url=str(asset_ref.get("url", "")),
        preview_url=asset_ref.get("preview_url"),
        provider=str(asset_ref.get("provider", stock_provider.name)),
        license=str(asset_ref.get("license", "unknown")),
        creator=asset_ref.get("creator"),
        width=asset_ref.get("width"),
        height=asset_ref.get("height"),
        source_provenance=asset_ref.get("source_provenance", {}),
    )

    key = _idempotency_key(
        "media_stock",
        {"script_id": script_id, "scene_id": scene_id, "asset_id": asset.id},
        user_id,
    )
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    existing = (
        db.query(MediaAsset)
        .filter(
            MediaAsset.script_id == script_id,
            MediaAsset.asset_type == "stock",
            MediaAsset.idempotency_key == key,
            MediaAsset.created_at >= since,
            MediaAsset.status == "ready",
        )
        .order_by(MediaAsset.created_at.desc())
        .first()
    )
    if existing is not None:
        return _media_asset_read(existing)

    run = runs.create_run(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name="media_stock",
        provider=stock_provider.name,
        model=stock_provider.model,
        input_payload={"asset_id": asset.id, "scene_id": scene_id},
        status="running",
        idempotency_key=key,
    )

    try:
        download_info = run_with_retry(
            lambda: stock_provider.download(asset, authorized=True),
            attempts=max(1, int(cfg.media_max_retries) + 1),
            retryable=_RETRYABLE,
        )
        usage = {
            "input_tokens": None,
            "output_tokens": None,
            "total_tokens": None,
            "estimated_cost": 0,
            "actual_cost": 0,
        }
        runs.finish_success(
            db, run,
            output=download_info,
            usage=usage,
            duration_ms=0,
        )
    except Exception as exc:
        runs.finish_failure(
            db, run,
            error_code=getattr(exc, "code", "PROVIDER_ERROR"),
            error_message=sanitize_error(exc),
        )
        raise

    import pathlib

    # Persist selected stock media locally (not just a remote URL pointer) when
    # the adapter returned downloadable bytes.
    content_bytes = download_info.get("content_bytes")
    stored_path = None
    mime = download_info.get("mime_type") or asset.mime_type or "application/octet-stream"
    file_size = download_info.get("file_size_bytes")
    if content_bytes:
        stored_path_obj, file_size = store_bytes(content_bytes, "stock", mime)
        stored_path = str(stored_path_obj)
    else:
        stored_path = f"stock/{stock_provider.name}/{asset.id}"

    db_asset = MediaAsset(
        workspace_id=script.workspace_id,
        script_id=script_id,
        section_id=None,
        scene_id=scene_id,
        asset_type="stock",
        provider=stock_provider.name,
        model=stock_provider.model,
        storage_path=stored_path,
        storage_url=media_url_for(stored_path) if stored_path else asset.url,
        mime_type=mime,
        file_size_bytes=file_size,
        width=asset.width,
        height=asset.height,
        cost=0,
        generation_settings={
            "query": None,
            "provider": stock_provider.name,
            "authorized": True,
        },
        status="ready",
        source_url=asset.url,
        source_creator=asset.creator,
        source_license=asset.license,
        source_provenance=asset.source_provenance,
        idempotency_key=key,
    )
    db.add(db_asset)
    db.commit()
    db.refresh(db_asset)
    return _media_asset_read(db_asset)


# --- Asset library ---


def list_media_assets(
    db: Session,
    script_id: str,
    user_id: str,
    asset_type: str | None = None,
    section_id: str | None = None,
    scene_id: str | None = None,
) -> list[dict]:
    _owned_script(db, script_id, user_id)
    query = db.query(MediaAsset).filter(MediaAsset.script_id == script_id)
    if asset_type:
        query = query.filter(MediaAsset.asset_type == asset_type)
    if section_id is not None:
        query = query.filter(MediaAsset.section_id == section_id)
    if scene_id is not None:
        query = query.filter(MediaAsset.scene_id == scene_id)
    assets = query.order_by(MediaAsset.created_at.desc()).all()
    return [_media_asset_read(a) for a in assets]


def get_media_asset(db: Session, asset_id: str, user_id: str) -> dict:
    asset = db.query(MediaAsset).filter(MediaAsset.id == asset_id).first()
    if asset is None:
        raise NotFoundError("MEDIA_ASSET_NOT_FOUND", "Media asset not found")
    _owned_script(db, asset.script_id, user_id)
    return _media_asset_read(asset)


def regenerate_media_asset(
    db: Session,
    asset_id: str,
    user_id: str,
    provider_factory,
    cfg=settings,
    provider: str | None = None,
    model: str | None = None,
) -> dict:
    asset = db.query(MediaAsset).filter(MediaAsset.id == asset_id).first()
    if asset is None:
        raise NotFoundError("MEDIA_ASSET_NOT_FOUND", "Media asset not found")
    script = _owned_script(db, asset.script_id, user_id)

    provider = provider or asset.provider
    model = model or asset.model

    # Regeneration creates a fresh generation (new row + file); never overwrites.
    if asset.asset_type == "tts" and asset.section_id:
        return generate_voiceover(
            db, script.id, asset.section_id, user_id, provider_factory, cfg,
            provider=provider, model=model, regenerate=True,
        )
    if asset.asset_type == "image" and asset.scene_id:
        return generate_scene_image(
            db, script.id, asset.scene_id, user_id, provider_factory, cfg,
            provider=provider, model=model, regenerate=True,
        )
    if asset.asset_type == "video" and asset.scene_id:
        return generate_scene_video(
            db, script.id, asset.scene_id, user_id, provider_factory, cfg,
            provider=provider, model=model, regenerate=True,
        )
    if asset.asset_type == "stock" and asset.scene_id:
        return download_stock(
            db, script.id, asset.scene_id, user_id, provider_factory, cfg,
            provider=asset.provider, asset_ref={
                "id": asset.source_url or asset.id,
                "title": "",
                "url": asset.source_url or "",
                "provider": asset.provider,
                "license": asset.source_license or "unknown",
                "creator": asset.source_creator,
                "width": asset.width,
                "height": asset.height,
                "source_provenance": asset.source_provenance,
            },
            authorized=True,
        )
    raise InvalidInputError("Asset type cannot be regenerated")


def delete_media_asset(db: Session, asset_id: str, user_id: str) -> None:
    asset = db.query(MediaAsset).filter(MediaAsset.id == asset_id).first()
    if asset is None:
        raise NotFoundError("MEDIA_ASSET_NOT_FOUND", "Media asset not found")
    script = _owned_script(db, asset.script_id, user_id)

    import pathlib
    delete_file(pathlib.Path(asset.storage_path))
    db.delete(asset)
    db.commit()


# --- Background: generate all missing media for a script ---


def execute_media_generation(
    db: Session, script_id: str, user_id: str, provider_factory, cfg=settings
) -> dict:
    script = _owned_script(db, script_id, user_id)
    if script.status != "ready":
        raise InvalidInputError("Script must be ready before media generation")

    req = list_media_requirements(db, script_id, user_id)
    generated = []
    errors = []

    for sec in req["sections"]:
        if sec["status"] != "pending":
            continue
        try:
            asset = generate_voiceover(
                db, script_id, sec["section_id"], user_id, provider_factory, cfg
            )
            generated.append(asset)
        except Exception as exc:  # track partial failures, keep going
            errors.append({"section_id": sec["section_id"], "error": sanitize_error(exc)})

    for sc in req["scenes"]:
        if sc["status"] != "pending":
            continue
        try:
            asset = generate_scene_image(
                db, script_id, sc["scene_id"], user_id, provider_factory, cfg
            )
            generated.append(asset)
        except Exception as exc:
            errors.append({"scene_id": sc["scene_id"], "error": sanitize_error(exc)})

    return {
        "script_id": script_id,
        "generated": generated,
        "errors": errors,
        "complete": len(errors) == 0,
    }
