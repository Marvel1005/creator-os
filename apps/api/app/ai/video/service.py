"""Phase 6 Video Production Engine service layer."""

from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.ai.exceptions import AIError, InvalidInputError
from app.ai.media.storage import delete_file
from app.ai.providers.base import sanitize_error
from app.ai.video.renderer import (
    FFmpegNotFoundError,
    RenderCancelledError,
    RenderError,
    RenderPreset,
    detect_ffmpeg,
    parse_presets,
    render_video,
)
from app.ai.video.qa import run_video_qa
from app.ai.video.schemas import CreateRenderRequest
from app.config import settings
from app.errors import ConflictError, NotFoundError
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.user import Workspace
from app.models.video import VideoQAReport, VideoRender
from app.repositories import agent_run_repository as runs
from app.repositories.agent_run_repository import _as_utc

_AUDIO_EXTENSIONS = {".mp3", ".wav", ".aac", ".m4a", ".ogg", ".flac"}


def _owned_script(db: Session, script_id: str, user_id: str) -> Script:
    script = (
        db.query(Script)
        .join(Workspace, Script.workspace_id == Workspace.id)
        .filter(Script.id == script_id, Workspace.owner_id == user_id)
        .first()
    )
    if script is None:
        raise NotFoundError("SCRIPT_NOT_FOUND", "Script not found")
    return script


def _owned_render(db: Session, render_id: str, user_id: str) -> VideoRender:
    render = (
        db.query(VideoRender)
        .join(Workspace, VideoRender.workspace_id == Workspace.id)
        .filter(VideoRender.id == render_id, Workspace.owner_id == user_id)
        .first()
    )
    if render is None:
        raise NotFoundError("RENDER_NOT_FOUND", "Video render not found")
    return render


def _idempotency_key(script_id: str, user_id: str, settings_payload: dict[str, Any]) -> str:
    raw = json.dumps(
        {"script_id": script_id, "user_id": user_id, "settings": settings_payload},
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:64]


def _render_output_path(workspace_id: str, render_id: str, cfg=settings) -> Path:
    base = Path(cfg.video_storage_path)
    return base / str(workspace_id) / f"{render_id}.mp4"


def _even_dim(value: int) -> int:
    val = max(2, int(value))
    return val - (val % 2)


def _resolve_preset(
    preset_name: str,
    req: CreateRenderRequest | None = None,
    cfg=settings,
) -> RenderPreset:
    presets = parse_presets(cfg.video_presets)
    if preset_name not in presets:
        raise InvalidInputError(f"Unsupported video preset: {preset_name}")
    base = presets[preset_name]
    width = _even_dim(req.width) if req and req.width is not None else _even_dim(base.width)
    height = _even_dim(req.height) if req and req.height is not None else _even_dim(base.height)
    fps = int(req.fps) if req and req.fps is not None else int(base.fps)
    bitrate = str(req.bitrate).strip() if req and req.bitrate else base.bitrate
    return RenderPreset(
        name=base.name,
        width=width,
        height=height,
        fps=fps,
        bitrate=bitrate,
    )


def list_render_presets() -> list[dict[str, Any]]:
    presets = parse_presets(settings.video_presets)
    order = ["9:16", "16:9", "1:1"]
    ordered_keys = [k for k in order if k in presets] + [
        k for k in presets if k not in order
    ]
    return [
        {
            "name": presets[k].name,
            "width": presets[k].width,
            "height": presets[k].height,
            "fps": presets[k].fps,
            "bitrate": presets[k].bitrate,
        }
        for k in ordered_keys
    ]


def to_read(r: VideoRender) -> dict[str, Any]:
    return {
        "id": str(r.id),
        "workspace_id": str(r.workspace_id),
        "script_id": str(r.script_id),
        "status": r.status,
        "progress": int(r.progress or 0),
        "preset": r.preset,
        "width": int(r.width),
        "height": int(r.height),
        "fps": int(r.fps),
        "bitrate": r.bitrate,
        "output_path": r.output_path,
        "output_url": r.output_url,
        "mime_type": r.mime_type,
        "file_size_bytes": r.file_size_bytes,
        "duration_seconds": r.duration_seconds,
        "settings": r.settings or {},
        "error_code": r.error_code,
        "error_message": r.error_message,
        "idempotency_key": r.idempotency_key,
        "celery_task_id": r.celery_task_id,
        "attempt": int(r.attempt or 1),
        "retry_of_id": str(r.retry_of_id) if r.retry_of_id else None,
        "render_duration_ms": int(r.render_duration_ms or 0),
        "agent_run_id": str(r.agent_run_id) if r.agent_run_id else None,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _resolve_background_music(
    db: Session, workspace_id: str, asset_id: str | None
) -> str | None:
    if not asset_id:
        return None
    asset = (
        db.query(MediaAsset)
        .filter(
            MediaAsset.id == asset_id,
            MediaAsset.workspace_id == workspace_id,
            MediaAsset.status == "ready",
        )
        .first()
    )
    if asset is None or not asset.storage_path or not Path(asset.storage_path).exists():
        raise NotFoundError(
            "MUSIC_ASSET_NOT_FOUND",
            "Background music asset not found or file is missing on disk",
        )
    mime = (asset.mime_type or "").lower()
    ext = Path(asset.storage_path).suffix.lower()
    if not (mime.startswith("audio/") or ext in _AUDIO_EXTENSIONS):
        raise InvalidInputError("Selected background music asset must be an audio file")
    return asset.storage_path


def _scene_media_assets(
    db: Session, script: Script
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Build synchronized section & scene render inputs from persisted Phase 4/5 records."""
    ready_assets = (
        db.query(MediaAsset)
        .filter(
            MediaAsset.script_id == script.id,
            MediaAsset.status == "ready",
        )
        .order_by(MediaAsset.created_at.desc())
        .all()
    )

    def _pick_asset(asset_types: tuple[str, ...], key_field: str, target_id: str) -> MediaAsset | None:
        for asset_type in asset_types:
            for item in ready_assets:
                if (
                    item.asset_type == asset_type
                    and str(getattr(item, key_field) or "") == target_id
                    and item.storage_path
                    and Path(item.storage_path).exists()
                ):
                    return item
        return None

    missing_warnings: list[str] = []
    render_sections: list[dict[str, Any]] = []

    for idx, sec in enumerate(script.active_sections or [], start=1):
        sid = str(sec.get("section_id") or f"sec_{idx}")
        tts_asset = _pick_asset(("tts",), "section_id", sid)
        if tts_asset is None:
            missing_warnings.append(f"Missing voiceover audio for section '{sec.get('heading') or sid}'")
        sec_entry = {
            "section_id": sid,
            "heading": sec.get("heading") or f"Section {idx}",
            "narration_text": sec.get("narration_text") or "",
            "on_screen_text": sec.get("on_screen_text") or "",
            "duration_seconds": sec.get("estimated_duration_seconds") or 5,
            "audio_path": tts_asset.storage_path if tts_asset else None,
            "audio_asset_id": str(tts_asset.id) if tts_asset else None,
        }
        render_sections.append(sec_entry)

    scenes: list[StoryboardScene] = (
        db.query(StoryboardScene)
        .filter(StoryboardScene.script_id == script.id)
        .order_by(StoryboardScene.scene_number.asc())
        .all()
    )

    render_scenes: list[dict[str, Any]] = []
    if scenes:
        for sc in scenes:
            sc_id = str(sc.id)
            visual_asset = _pick_asset(("image", "stock"), "scene_id", sc_id)
            if visual_asset is None:
                missing_warnings.append(f"Missing visual media for scene {sc.scene_number}")
            render_scenes.append(
                {
                    "scene_id": sc_id,
                    "scene_number": sc.scene_number,
                    "section_id": sc.section_id,
                    "scene_purpose": sc.scene_purpose,
                    "visual_concept": sc.visual_concept,
                    "shot_type": sc.shot_type,
                    "duration_seconds": sc.estimated_duration_seconds or 5,
                    "narration_text": sc.narration_excerpt or "",
                    "overlay_text": sc.on_screen_text or "",
                    "visual_path": visual_asset.storage_path if visual_asset else None,
                    "visual_mime": visual_asset.mime_type if visual_asset else None,
                    "visual_asset_id": str(visual_asset.id) if visual_asset else None,
                    "visual_type": visual_asset.asset_type if visual_asset else None,
                }
            )
    else:
        for idx, sec in enumerate(render_sections, start=1):
            render_scenes.append(
                {
                    "scene_id": f"fallback_{sec['section_id']}",
                    "scene_number": idx,
                    "section_id": sec["section_id"],
                    "scene_purpose": sec["heading"],
                    "visual_concept": sec["heading"],
                    "shot_type": "medium",
                    "duration_seconds": sec["duration_seconds"],
                    "narration_text": sec["narration_text"],
                    "overlay_text": sec["on_screen_text"],
                    "visual_path": None,
                    "visual_mime": None,
                    "visual_asset_id": None,
                    "visual_type": None,
                }
            )

    return render_sections, render_scenes, missing_warnings


def get_render_timeline_preview(db: Session, script_id: str, user_id: str) -> dict[str, Any]:
    script = _owned_script(db, script_id, user_id)
    render_sections, render_scenes, missing_warnings = _scene_media_assets(db, script)
    workspace_audio = (
        db.query(MediaAsset)
        .filter(
            MediaAsset.workspace_id == script.workspace_id,
            MediaAsset.status == "ready",
        )
        .order_by(MediaAsset.created_at.desc())
        .limit(50)
        .all()
    )
    music_candidates = [
        {
            "id": str(a.id),
            "asset_type": a.asset_type,
            "mime_type": a.mime_type,
            "prompt": (a.generation_settings or {}).get("prompt"),
            "duration_seconds": a.duration_seconds,
            "file_size_bytes": a.file_size_bytes,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        }
        for a in workspace_audio
        if a.storage_path
        and Path(a.storage_path).exists()
        and (
            (a.mime_type or "").lower().startswith("audio/")
            or Path(a.storage_path).suffix.lower() in _AUDIO_EXTENSIONS
        )
    ]
    return {
        "script_id": str(script.id),
        "workspace_id": str(script.workspace_id),
        "title": script.title,
        "platform": script.platform,
        "content_format": script.content_format,
        "tone": script.tone,
        "sections_count": len(render_sections),
        "scenes_count": len(render_scenes),
        "audio_ready_count": sum(1 for s in render_sections if s["audio_path"]),
        "visuals_ready_count": sum(1 for s in render_scenes if s["visual_path"]),
        "missing_assets": missing_warnings,
        "sections": render_sections,
        "scenes": render_scenes,
        "audio_assets": music_candidates,
    }


def create_render_job(
    db: Session,
    script_id: str,
    user_id: str,
    req: CreateRenderRequest | dict[str, Any] | None = None,
    dispatcher=None,
    cfg=settings,
) -> dict[str, Any]:
    script = _owned_script(db, script_id, user_id)
    parsed = (
        req
        if isinstance(req, CreateRenderRequest)
        else CreateRenderRequest.model_validate(req or {})
    )

    if not (script.storyboard_scenes or script.active_sections):
        raise InvalidInputError(
            "Script must have storyboard scenes or script sections before rendering."
        )

    _resolve_background_music(db, str(script.workspace_id), parsed.background_music_asset_id)
    preset = _resolve_preset(parsed.preset, parsed, cfg=cfg)

    render_settings = parsed.model_dump(exclude={"force_regenerate"})
    render_settings["width"] = preset.width
    render_settings["height"] = preset.height
    render_settings["fps"] = preset.fps
    render_settings["bitrate"] = preset.bitrate

    key = _idempotency_key(script_id, user_id, render_settings)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)

    if not parsed.force_regenerate:
        existing = (
            db.query(VideoRender)
            .filter(
                VideoRender.script_id == script_id,
                VideoRender.idempotency_key == key,
                VideoRender.created_at >= since,
                VideoRender.status.in_(["queued", "running", "succeeded"]),
            )
            .order_by(VideoRender.created_at.desc())
            .first()
        )
        if existing is not None:
            if existing.status != "succeeded" or (
                existing.output_path and Path(existing.output_path).exists()
            ):
                return to_read(existing)

    render = VideoRender(
        id=str(uuid.uuid4()),
        workspace_id=script.workspace_id,
        script_id=script.id,
        status="queued",
        progress=0,
        preset=preset.name,
        width=preset.width,
        height=preset.height,
        fps=preset.fps,
        bitrate=preset.bitrate,
        settings=render_settings,
        idempotency_key=key,
        attempt=1,
    )
    db.add(render)
    db.commit()
    db.refresh(render)

    if dispatcher is not None:
        task_id = dispatcher(str(render.id), str(script.id), user_id, preset.name)
        render.celery_task_id = task_id
        db.commit()
        db.refresh(render)

    # New render invalidates prior pending approvals for this script (content
    # is being regenerated, so old approvals no longer bind).
    from app.ai.video.approval_service import invalidate_approvals_for_script

    invalidate_approvals_for_script(
        db, str(script.id), user_id, exclude_render_id=str(render.id)
    )

    return to_read(render)


def get_render(db: Session, render_id: str, user_id: str) -> dict[str, Any]:
    render = _owned_render(db, render_id, user_id)
    return to_read(render)


def list_renders(
    db: Session, script_id: str, user_id: str, limit: int = 20
) -> list[dict[str, Any]]:
    _owned_script(db, script_id, user_id)
    rows = (
        db.query(VideoRender)
        .filter(VideoRender.script_id == script_id)
        .order_by(VideoRender.created_at.desc())
        .limit(max(1, min(limit, 100)))
        .all()
    )
    return [to_read(r) for r in rows]


def cancel_render(db: Session, render_id: str, user_id: str) -> dict[str, Any]:
    render = _owned_render(db, render_id, user_id)
    if render.status in ("succeeded", "failed", "cancelled"):
        return to_read(render)
    now = datetime.now(timezone.utc)
    render.status = "cancelled"
    render.error_code = "RENDER_CANCELLED"
    render.error_message = "Render cancelled by user"
    render.lease_expires_at = None
    render.completed_at = now
    render.updated_at = now
    db.commit()
    db.refresh(render)
    return to_read(render)


def retry_render(
    db: Session,
    render_id: str,
    user_id: str,
    dispatcher=None,
    cfg=settings,
) -> dict[str, Any]:
    prev = _owned_render(db, render_id, user_id)
    if prev.status not in ("failed", "cancelled"):
        raise ConflictError(
            "INVALID_RENDER_STATE",
            f"Cannot retry render in status '{prev.status}'",
        )
    max_attempts = max(1, int(cfg.video_max_retries) + 1)
    if int(prev.attempt or 1) >= max_attempts:
        raise ConflictError(
            "MAX_RETRIES_EXCEEDED",
            f"Render retry limit ({cfg.video_max_retries}) exceeded",
        )

    retry_settings = dict(prev.settings or {})
    new_render = VideoRender(
        id=str(uuid.uuid4()),
        workspace_id=prev.workspace_id,
        script_id=prev.script_id,
        status="queued",
        progress=0,
        preset=prev.preset,
        width=prev.width,
        height=prev.height,
        fps=prev.fps,
        bitrate=prev.bitrate,
        settings=retry_settings,
        idempotency_key=f"retry:{prev.id}:{uuid.uuid4().hex[:12]}",
        attempt=int(prev.attempt or 1) + 1,
        retry_of_id=prev.id,
    )
    db.add(new_render)
    db.commit()
    db.refresh(new_render)

    if dispatcher is not None:
        task_id = dispatcher(
            str(new_render.id), str(new_render.script_id), user_id, new_render.preset
        )
        new_render.celery_task_id = task_id
        db.commit()
        db.refresh(new_render)

    return to_read(new_render)


def delete_render(db: Session, render_id: str, user_id: str) -> dict[str, Any]:
    render = _owned_render(db, render_id, user_id)
    if render.output_path:
        delete_file(render.output_path)
    db.delete(render)
    db.commit()
    return {"id": render_id, "deleted": True}


def get_render_file_path(
    db: Session, render_id: str, user_id: str
) -> tuple[Path, str, str]:
    render = _owned_render(db, render_id, user_id)
    if render.status != "succeeded" or not render.output_path:
        raise NotFoundError(
            "RENDER_FILE_NOT_FOUND",
            "Rendered video output is not available yet",
        )
    path = Path(render.output_path)
    if not path.exists() or not path.is_file():
        raise NotFoundError(
            "RENDER_FILE_NOT_FOUND",
            "Rendered video file is missing from storage",
        )
    script = db.query(Script).filter(Script.id == render.script_id).first()
    raw_title = script.title if script else f"video-{render_id[:8]}"
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", raw_title).strip("-").lower() or "creatoros-video"
    filename = f"{slug[:60]}_{render.preset.replace(':', 'x')}.mp4"
    return path, (render.mime_type or "video/mp4"), filename


def get_qa_report(
    db: Session, render_id: str, user_id: str
) -> dict[str, Any] | None:
    """Return the latest QA report for a render, or None if none exists."""
    render = _owned_render(db, render_id, user_id)
    row = (
        db.query(VideoQAReport)
        .filter(VideoQAReport.render_id == render_id)
        .order_by(VideoQAReport.created_at.desc())
        .first()
    )
    if row is None:
        return None
    return {
        "id": str(row.id),
        "workspace_id": str(row.workspace_id),
        "render_id": str(row.render_id),
        "script_id": str(row.script_id),
        "overall_status": row.overall_status,
        "checks": row.checks or [],
        "report": row.report or {},
        "checked_by": str(row.checked_by) if row.checked_by else None,
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def run_render_qa(
    db: Session, render_id: str, user_id: str
) -> dict[str, Any]:
    """Run QA on a render and persist the report."""
    from app.ai.video.qa import run_video_qa

    return run_video_qa(db, render_id, user_id, store=True)


def recheck_render_qa(
    db: Session, render_id: str, user_id: str
) -> dict[str, Any]:
    """Re-run QA on a render (store a fresh report)."""
    from app.ai.video.qa import run_video_qa

    return run_video_qa(db, render_id, user_id, store=True)


def recover_stale_video_renders(db: Session, now: datetime | None = None) -> int:
    """Mark crashed renders whose execution lease expired as failed so they can be retried."""
    current = now or datetime.now(timezone.utc)
    candidates = (
        db.query(VideoRender)
        .filter(
            VideoRender.status == "running",
            VideoRender.lease_expires_at.isnot(None),
        )
        .all()
    )
    recovered = 0
    for render in candidates:
        lease = _as_utc(render.lease_expires_at)
        if lease is not None and lease <= current:
            render.status = "failed"
            render.error_code = "WORKER_INTERRUPTED"
            render.error_message = "Render execution lease expired before completion"
            render.lease_expires_at = None
            render.completed_at = current
            render.updated_at = current
            recovered += 1
    if recovered:
        db.commit()
    return recovered


def execute_render(
    db: Session,
    render_id: str,
    user_id: str,
    preset_name: str | None = None,
    renderer_fn=None,
    cfg=settings,
) -> dict[str, Any]:
    """Execute one persisted video render job using existing local media files."""
    render = _owned_render(db, render_id, user_id)
    if render.status == "cancelled":
        return to_read(render)
    if render.status == "succeeded" and render.output_path and Path(render.output_path).exists():
        return to_read(render)

    script = _owned_script(db, str(render.script_id), user_id)
    now = datetime.now(timezone.utc)
    lease_seconds = max(60, int(cfg.video_render_timeout_seconds) + 60)

    render.status = "running"
    render.progress = max(5, int(render.progress or 0))
    render.error_code = None
    render.error_message = None
    render.started_at = now
    render.lease_expires_at = now + timedelta(seconds=lease_seconds)
    render.updated_at = now

    preset = RenderPreset(
        name=preset_name or render.preset,
        width=int(render.width),
        height=int(render.height),
        fps=int(render.fps),
        bitrate=render.bitrate,
    )
    cfg_dict = dict(render.settings or {})

    run = runs.create_run(
        db,
        workspace_id=str(script.workspace_id),
        niche_id=str(script.niche_id),
        agent_name="video_render",
        provider="ffmpeg",
        model=f"libx264-{preset.name}",
        input_payload={
            "script_id": str(script.id),
            "render_id": str(render.id),
            "preset": preset.name,
            "quality": cfg_dict.get("quality", "balanced"),
        },
        attempt=int(render.attempt or 1),
        retry_of_id=None,
        status="running",
        celery_task_id=render.celery_task_id,
    )
    render.agent_run_id = run.id
    db.commit()
    db.refresh(render)

    out_path = _render_output_path(str(render.workspace_id), str(render.id), cfg=cfg)
    t0 = time.monotonic()
    last_progress = int(render.progress or 5)

    def _progress_cb(pct: int) -> None:
        nonlocal last_progress
        bounded = max(5, min(99, int(pct)))
        if bounded - last_progress < 5 and bounded not in (10, 95):
            return
        last_progress = bounded
        render.progress = bounded
        render.updated_at = datetime.now(timezone.utc)
        db.commit()

    def _cancel_check() -> bool:
        # Refresh scalar status directly from DB so external cancel requests are observed.
        db.expire(render)
        latest_status = (
            db.query(VideoRender.status)
            .filter(VideoRender.id == render.id)
            .scalar()
        )
        return latest_status == "cancelled"

    try:
        if renderer_fn is None:
            detect_ffmpeg()

        render_sections, render_scenes, missing_warnings = _scene_media_assets(db, script)
        if missing_warnings:
            updated_settings = dict(render.settings or {})
            updated_settings["missing_assets"] = missing_warnings
            render.settings = updated_settings
            db.commit()

        bg_music = _resolve_background_music(
            db, str(script.workspace_id), cfg_dict.get("background_music_asset_id")
        )

        fn = renderer_fn or render_video
        result = fn(
            scenes=render_scenes,
            sections=render_sections,
            preset=preset,
            output_path=out_path,
            quality=cfg_dict.get("quality", "balanced"),
            transition=cfg_dict.get("transition", "fade"),
            transition_duration=float(cfg_dict.get("transition_duration", 0.5)),
            motion_effect=cfg_dict.get("motion_effect", "zoom_in"),
            subtitles_enabled=bool(cfg_dict.get("subtitles_enabled", True)),
            subtitle_format=cfg_dict.get("subtitle_format", "ass"),
            subtitle_font=cfg_dict.get("subtitle_font", "DejaVu Sans"),
            subtitle_font_size=int(cfg_dict.get("subtitle_font_size", 28)),
            subtitle_color=cfg_dict.get("subtitle_color", "#FFFFFF"),
            subtitle_position=cfg_dict.get("subtitle_position", "bottom"),
            show_overlays=bool(cfg_dict.get("show_overlays", True)),
            sync_to_audio=bool(cfg_dict.get("sync_to_audio", True)),
            voice_volume=float(cfg_dict.get("voice_volume", 1.0)),
            music_volume=float(cfg_dict.get("music_volume", 0.2)),
            background_music=bg_music,
            intro_text=cfg_dict.get("intro_text"),
            outro_text=cfg_dict.get("outro_text"),
            intro_duration_seconds=float(cfg_dict.get("intro_duration_seconds", 2.5)),
            outro_duration_seconds=float(cfg_dict.get("outro_duration_seconds", 2.5)),
            progress_cb=_progress_cb,
            cancel_check=_cancel_check,
        )

        # Final race check: if user cancelled while encoding final frame, honour cancellation.
        if _cancel_check():
            raise RenderCancelledError("Render cancelled by user")

        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        actual_path = Path(result.get("output_path") or out_path)
        size_bytes = int(
            result.get("file_size_bytes")
            or (actual_path.stat().st_size if actual_path.exists() else 0)
        )
        duration_seconds = int(result.get("duration_seconds") or 0)

        render.status = "succeeded"
        render.progress = 100
        render.output_path = str(actual_path)
        render.output_url = f"/api/v1/video/renders/{render.id}/file"
        render.mime_type = "video/mp4"
        render.file_size_bytes = size_bytes
        render.duration_seconds = duration_seconds
        render.render_duration_ms = duration_ms
        render.lease_expires_at = None
        render.completed_at = done_at
        render.updated_at = done_at

        runs.finish_success(
            db,
            run,
            output={
                "render_id": str(render.id),
                "preset": preset.name,
                "duration_seconds": duration_seconds,
                "file_size_bytes": size_bytes,
                "missing_assets": missing_warnings,
            },
            usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)

        # Auto-run QA after a successful render so a video is never silently
        # approved when it fails QA. Best-effort: QA failure must not roll back
        # a successful render.
        try:
            run_video_qa(db, str(render.id), str(user_id), store=True)
        except Exception:
            pass

        return to_read(render)

    except RenderCancelledError:
        delete_file(str(out_path))
        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        render.status = "cancelled"
        render.error_code = "RENDER_CANCELLED"
        render.error_message = "Render cancelled by user"
        render.render_duration_ms = duration_ms
        render.lease_expires_at = None
        render.completed_at = done_at
        render.updated_at = done_at
        runs.finish_failure(
            db,
            run,
            error_code="RENDER_CANCELLED",
            error_message="Render cancelled by user",
            usage={"estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)
        return to_read(render)

    except (FFmpegNotFoundError, RenderError, AIError) as exc:
        delete_file(str(out_path))
        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        err_msg = sanitize_error(str(exc))
        render.status = "failed"
        render.error_code = exc.code
        render.error_message = err_msg[:1000]
        render.render_duration_ms = duration_ms
        render.lease_expires_at = None
        render.completed_at = done_at
        render.updated_at = done_at
        runs.finish_failure(
            db,
            run,
            error_code=exc.code,
            error_message=err_msg,
            usage={"estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)
        raise

    except Exception as exc:
        delete_file(str(out_path))
        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        err_msg = sanitize_error(str(exc))
        render.status = "failed"
        render.error_code = "RENDER_ERROR"
        render.error_message = err_msg[:1000]
        render.render_duration_ms = duration_ms
        render.lease_expires_at = None
        render.completed_at = done_at
        render.updated_at = done_at
        runs.finish_failure(
            db,
            run,
            error_code="RENDER_ERROR",
            error_message=err_msg,
            usage={"estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)
        raise RenderError(f"Video render failed: {err_msg}") from exc
