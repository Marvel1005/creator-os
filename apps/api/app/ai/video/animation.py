"""Phase 6.5 — Procedural Animation Engine.

Optional local animation renderer using Remotion + React + HTML5 Canvas.
Renders code-driven motion graphics without AI video models or paid APIs.

Pipeline:
1. Python service receives a storyboard JSON (scenes, character, audio, subtitles).
2. Remotion renders a video-only MP4 from the storyboard (CPU, no GPU required).
3. FFmpeg muxes the animation with Edge-TTS audio and burns subtitles.
4. Result is stored as a MediaAsset + VideoRender, compatible with QA and Approval.

Compatible with existing Phase 6 FFmpeg renderer and cloud video providers.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.ai.exceptions import AIError
from app.ai.media.storage import store_bytes, delete_file
from app.ai.providers.base import sanitize_error
from app.ai.video.renderer import (
    FFmpegNotFoundError,
    RenderCancelledError,
    RenderError,
    detect_ffmpeg,
    _run_ffmpeg_cancellable,
)
from app.ai.video.service import (
    _owned_script,
    _resolve_background_music,
    to_read,
    _AUDIO_EXTENSIONS,
)
from app.ai.video.schemas import CreateRenderRequest
from app.config import settings
from app.errors import ConflictError, NotFoundError
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.user import Workspace
from app.models.video import VideoQAReport, VideoRender
from app.repositories import agent_run_repository as runs
from app.repositories.agent_run_repository import _as_utc


class AnimationError(AIError):
    status_code = 500
    code = "ANIMATION_ERROR"


class RemotionNotFoundError(AIError):
    status_code = 503
    code = "REMOTION_NOT_FOUND"


def _detect_node() -> str:
    """Return the node binary path, or raise RemotionNotFoundError."""
    import shutil

    path = shutil.which("node")
    if not path:
        raise RemotionNotFoundError(
            "node is not installed or not on PATH. Install Node.js "
            "(e.g. `winget install OpenJS.NodeJS`) to use the animation engine."
        )
    return path


def _detect_npx() -> str:
    """Return the npx binary path."""
    import shutil

    path = shutil.which("npx")
    if not path:
        raise RemotionNotFoundError(
            "npx is not installed or not on PATH. It comes with Node.js."
        )
    return path


def _animation_project_dir() -> Path:
    """Return the path to the Remotion animation project."""
    return Path(__file__).resolve().parents[3] / "animation"


def _storyboard_to_json(
    script: Script,
    sections: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    audio_path: str | None,
    subtitle_path: str | None,
    preset: str,
    quality: str,
    character_style: str = "story",
    character_color: str = "#4A90E2",
) -> dict[str, Any]:
    """Build a storyboard JSON input for the Remotion renderer.

    Reuses existing Phase 4/5 data: script sections, storyboard scenes,
    Edge-TTS audio assets, and existing image assets.
    """
    # Build character definition from script metadata or defaults
    from app.ai.media.providers.video.base import VideoRequest

    gen_settings = script.generation_settings or {}
    char_id = gen_settings.get("character_consistent_id", f"char_{script.id[:8]}")
    char_name = gen_settings.get("character_name", "Hero")
    char_style = gen_settings.get("character_style", character_style)
    char_color = gen_settings.get("character_primary_color", character_color)

    character: dict[str, Any] = {
        "consistent_id": char_id,
        "name": char_name,
        "style": char_style,
        "primary_color": char_color,
        "secondary_color": gen_settings.get("character_secondary_color", "#F5A623"),
        "accent_color": gen_settings.get("character_accent_color", "#7ED321"),
        "height_px": 180,
        "head_radius_px": 40,
        "body_width_px": 50,
        "expressions": ["neutral", "happy", "surprised", "sad", "angry"],
        "default_expression": "neutral",
        "default_pose": "idle",
    }

    # Build scene list
    animation_scenes: list[dict[str, Any]] = []
    for idx, sc in enumerate(scenes):
        scene_style = sc.get("animation_style", char_style)
        animation_scenes.append(
            {
                "scene_id": str(sc.get("scene_id", f"scene_{idx + 1}")),
                "section_id": str(sc.get("section_id", f"sec_{idx + 1}")),
                "scene_number": int(sc.get("scene_number", idx + 1)),
                "duration_seconds": float(sc.get("duration_seconds", 5)),
                "style": scene_style,
                "camera_effect": sc.get("camera_effect", "zoom_in"),
                "transition": sc.get("transition", "fade"),
                "character_action": sc.get("character_action", "idle"),
                "character_expression": sc.get("character_expression", "neutral"),
                "overlay_text": sc.get("overlay_text", sc.get("on_screen_text", "")),
                "narration_text": sc.get("narration_text", sc.get("narration_excerpt", "")),
                "image_path": sc.get("visual_path"),
                "diagram_text": sc.get("diagram_text", ""),
            }
        )

    # Build subtitles from scene narration
    subtitles: list[dict[str, Any]] = []
    cursor = 0.0
    for sc in animation_scenes:
        text = sc.get("narration_text") or sc.get("overlay_text", "")
        dur = sc["duration_seconds"]
        if text:
            subtitles.append(
                {
                    "start": round(cursor, 3),
                    "end": round(cursor + dur, 3),
                    "text": text,
                }
            )
        cursor += dur

    total_duration = sum(s["duration_seconds"] for s in animation_scenes)

    return {
        "video_id": str(script.id),
        "title": script.title,
        "preset": preset,
        "duration_seconds": total_duration,
        "fps": 30,
        "character": character,
        "scenes": animation_scenes,
        "subtitles": subtitles,
    }


def _render_animation_remotion(
    storyboard: dict[str, Any],
    audio_duration: float,
    output_path: Path,
    cancel_check=None,
) -> None:
    """Invoke Remotion CLI to render a video-only MP4 from the storyboard."""
    project_dir = _animation_project_dir()
    if not (project_dir / "package.json").exists():
        raise AnimationError(
            "Animation project not found. Expected package.json at "
            f"{project_dir}. Run `npm install` in apps/animation/ first."
        )

    node = _detect_node()
    npx = _detect_npx()

    # Write storyboard to temp JSON file
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".json", delete=False, encoding="utf-8"
    ) as f:
        json.dump({"storyboard": storyboard, "audio_duration": audio_duration}, f)
        props_path = f.name

    try:
        cmd = [
            node,
            npx,
            "remotion",
            "render",
            "src/index.ts",
            "StoryboardComposition",
            str(output_path),
            "--props",
            props_path,
            "--iframe",
            "2",
        ]

        env = None
        # Use the local node binary
        import os

        env = dict(os.environ)
        env["PATH"] = f"{Path(node).parent};{env.get('PATH', '')}"

        proc = subprocess.Popen(
            cmd,
            cwd=str(project_dir),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            env=env,
        )

        deadline = time.monotonic() + 1800  # 30 min max
        while True:
            ret = proc.poll()
            if ret is not None:
                _out, err = proc.communicate()
                if ret != 0:
                    raise AnimationError(
                        f"Remotion render failed: {(err or '')[-1000:]}"
                    )
                return
            if cancel_check is not None and cancel_check():
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
                raise RenderCancelledError("Animation render cancelled by user")
            if time.monotonic() > deadline:
                proc.kill()
                proc.wait()
                raise AnimationError("Animation render timed out after 30 minutes")
            time.sleep(0.5)
    finally:
        Path(props_path).unlink(missing_ok=True)


def _mux_with_ffmpeg(
    animation_path: Path,
    audio_path: str | None,
    subtitle_path: str | None,
    output_path: Path,
    preset_width: int,
    preset_height: int,
    preset_fps: int,
    cancel_check=None,
) -> dict[str, Any]:
    """Mux animation video with audio and subtitles using FFmpeg.

    Returns metadata about the output file.
    """
    ffmpeg = detect_ffmpeg()

    # Build filter complex
    filter_parts: list[str] = []
    audio_inputs: list[str] = []
    audio_labels: list[str] = []
    next_idx = 1

    # Add animation video input (already at index 0)
    v_map = "[v]"

    if audio_path and Path(audio_path).exists():
        audio_inputs += ["-i", str(audio_path)]
        lbl = f"[vo{next_idx}]"
        filter_parts.append(
            f"[{next_idx}:a]aresample=44100,aformat=channel_layouts=stereo,volume=1.0{lbl}"
        )
        audio_labels.append(lbl)
        next_idx += 1

    if subtitle_path and Path(subtitle_path).exists():
        sub_filter = f"ass='{str(subtitle_path).replace(chr(92), '/').replace(':', '\\:')}'"
        filter_parts.append(f"[0:v]{sub_filter}[v]")

    if not audio_labels:
        audio_inputs += ["-f", "lavfi", "-t", "60", "-i", "anullsrc=r=44100:cl=stereo"]
        a_map = f"{next_idx}:a"
    elif len(audio_labels) == 1:
        filter_parts.append(f"{audio_labels[0]}apad[aout]")
        a_map = "[aout]"
    else:
        joined = "".join(audio_labels)
        filter_parts.append(
            f"{joined}amix=inputs={len(audio_labels)}:duration=longest:normalize=0[aout]"
        )
        a_map = "[aout]"

    cmd: list[str] = [
        ffmpeg,
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(animation_path),
    ]
    cmd += audio_inputs

    if filter_parts:
        cmd += ["-filter_complex", ";".join(filter_parts)]

    cmd += [
        "-map",
        v_map,
        "-map",
        a_map,
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "23",
        "-r",
        str(preset_fps),
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(output_path),
    ]

    _run_ffmpeg_cancellable(
        cmd,
        timeout=600,
        cancel_check=cancel_check,
        error_prefix="Animation mux failed",
    )

    duration = 0.0
    try:
        result = subprocess.run(
            [
                ffmpeg.replace("ffmpeg", "ffprobe"),
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(output_path),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        duration = float(result.stdout.strip() or 0)
    except Exception:
        pass

    size = output_path.stat().st_size if output_path.exists() else 0

    return {
        "output_path": str(output_path),
        "duration_seconds": int(round(duration)),
        "file_size_bytes": size,
    }


def execute_animation_render(
    db: Session,
    render_id: str,
    user_id: str,
    preset_name: str | None = None,
    cfg=settings,
) -> dict[str, Any]:
    """Execute a procedural animation render job.

    1. Builds storyboard JSON from script + scenes + audio.
    2. Renders video-only MP4 via Remotion.
    3. Muxes with Edge-TTS audio + subtitles via FFmpeg.
    4. Stores result as MediaAsset + VideoRender.
    """
    render = (
        db.query(VideoRender)
        .filter(VideoRender.id == render_id)
        .first()
    )
    if render is None:
        raise NotFoundError("RENDER_NOT_FOUND", "Animation render not found")

    # Ownership check
    script = _owned_script(db, str(render.script_id), user_id)

    now = datetime.now(timezone.utc)
    lease_seconds = max(60, int(cfg.video_render_timeout_seconds) + 60)

    render.status = "running"
    render.progress = 5
    render.error_code = None
    render.error_message = None
    render.started_at = now
    render.lease_expires_at = now + timedelta(seconds=lease_seconds)
    render.updated_at = now
    db.commit()
    db.refresh(render)

    preset = (
        cfg.video_presets and __import__("app.ai.video.renderer", fromlist=["parse_presets"]).parse_presets(cfg.video_presets)
    )
    from app.ai.video.renderer import parse_presets, RenderPreset

    presets = parse_presets(cfg.video_presets)
    preset_name = preset_name or render.preset
    if preset_name not in presets:
        raise AnimationError(f"Unsupported animation preset: {preset_name}")
    base = presets[preset_name]
    render_preset = RenderPreset(
        name=base.name,
        width=int(render.width) or base.width,
        height=int(render.height) or base.height,
        fps=int(render.fps) or base.fps,
        bitrate=render.bitrate or base.bitrate,
    )

    cfg_dict = dict(render.settings or {})

    run = runs.create_run(
        db,
        workspace_id=str(script.workspace_id),
        niche_id=str(script.niche_id),
        agent_name="animation_render",
        provider="remotion",
        model=f"remotion-{render_preset.name}",
        input_payload={
            "script_id": str(script.id),
            "render_id": str(render.id),
            "preset": render_preset.name,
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

    out_path = Path(cfg.video_storage_path) / str(render.workspace_id) / f"{render_id}.mp4"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.monotonic()
    last_progress = 5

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
        db.expire(render)
        latest_status = (
            db.query(VideoRender.status)
            .filter(VideoRender.id == render.id)
            .scalar()
        )
        return latest_status == "cancelled"

    try:
        # Step 1: Build storyboard JSON
        render_sections, render_scenes, missing_warnings = _scene_media_assets_for_animation(
            db, script
        )

        # Get audio path
        audio_path = None
        for sec in render_sections:
            if sec.get("audio_path") and Path(sec["audio_path"]).exists():
                audio_path = sec["audio_path"]
                break

        # Get subtitle path (generate SRT from scenes)
        subtitle_path = None
        try:
            subtitle_path = _generate_srt_for_scenes(render_scenes, out_path)
        except Exception:
            subtitle_path = None

        storyboard = _storyboard_to_json(
            script=script,
            sections=render_sections,
            scenes=render_scenes,
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            preset=render_preset.name,
            quality=cfg_dict.get("quality", "balanced"),
            character_style=cfg_dict.get("character_style", "story"),
            character_color=cfg_dict.get("character_primary_color", "#4A90E2"),
        )

        _progress_cb(15)

        # Step 2: Render animation via Remotion (video only)
        anim_tmp = out_path.parent / f"{render_id}_animation.mp4"
        _render_animation_remotion(
            storyboard=storyboard,
            audio_duration=sum(s["duration_seconds"] for s in render_scenes),
            output_path=anim_tmp,
            cancel_check=_cancel_check,
        )

        _progress_cb(60)

        # Step 3: Mux with audio + subtitles via FFmpeg
        result = _mux_with_ffmpeg(
            animation_path=anim_tmp,
            audio_path=audio_path,
            subtitle_path=subtitle_path,
            output_path=out_path,
            preset_width=render_preset.width,
            preset_height=render_preset.height,
            preset_fps=render_preset.fps,
            cancel_check=_cancel_check,
        )

        # Clean up temp animation file
        delete_file(str(anim_tmp))

        # Final cancel check
        if _cancel_check():
            raise RenderCancelledError("Animation render cancelled by user")

        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        size_bytes = int(result.get("file_size_bytes") or 0)
        duration_seconds = int(result.get("duration_seconds") or 0)

        render.status = "succeeded"
        render.progress = 100
        render.output_path = str(out_path)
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
                "preset": render_preset.name,
                "duration_seconds": duration_seconds,
                "file_size_bytes": size_bytes,
                "animation_engine": "remotion",
                "missing_assets": missing_warnings,
            },
            usage={"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)

        # Auto-run QA
        try:
            run_video_qa(db, str(render.id), str(user_id), store=True)
        except Exception:
            pass

        return to_read(render)

    except RenderCancelledError:
        delete_file(str(out_path))
        delete_file(str(out_path.parent / f"{render_id}_animation.mp4"))
        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        render.status = "cancelled"
        render.error_code = "RENDER_CANCELLED"
        render.error_message = "Animation render cancelled by user"
        render.render_duration_ms = duration_ms
        render.lease_expires_at = None
        render.completed_at = done_at
        render.updated_at = done_at
        runs.finish_failure(
            db,
            run,
            error_code="RENDER_CANCELLED",
            error_message="Animation render cancelled by user",
            usage={"estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)
        return to_read(render)

    except (AnimationError, FFmpegNotFoundError, RenderError, AIError) as exc:
        delete_file(str(out_path))
        delete_file(str(out_path.parent / f"{render_id}_animation.mp4"))
        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        err_msg = sanitize_error(str(exc))
        render.status = "failed"
        render.error_code = exc.code if hasattr(exc, "code") else "ANIMATION_ERROR"
        render.error_message = err_msg[:1000]
        render.render_duration_ms = duration_ms
        render.lease_expires_at = None
        render.completed_at = done_at
        render.updated_at = done_at
        runs.finish_failure(
            db,
            run,
            error_code=err_msg[:50],
            error_message=err_msg,
            usage={"estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)
        raise

    except Exception as exc:
        delete_file(str(out_path))
        delete_file(str(out_path.parent / f"{render_id}_animation.mp4"))
        duration_ms = int((time.monotonic() - t0) * 1000)
        done_at = datetime.now(timezone.utc)
        err_msg = sanitize_error(str(exc))
        render.status = "failed"
        render.error_code = "ANIMATION_ERROR"
        render.error_message = err_msg[:1000]
        render.render_duration_ms = duration_ms
        render.lease_expires_at = None
        render.completed_at = done_at
        render.updated_at = done_at
        runs.finish_failure(
            db,
            run,
            error_code="ANIMATION_ERROR",
            error_message=err_msg,
            usage={"estimated_cost": 0, "actual_cost": 0},
            duration_ms=duration_ms,
        )
        db.commit()
        db.refresh(render)
        raise AnimationError(f"Animation render failed: {err_msg}") from exc


def _scene_media_assets_for_animation(
    db: Session, script: Script
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Build render inputs for animation from script + storyboard scenes."""
    ready_assets = (
        db.query(MediaAsset)
        .filter(
            MediaAsset.script_id == script.id,
            MediaAsset.status == "ready",
        )
        .order_by(MediaAsset.created_at.desc())
        .all()
    )

    def _pick_asset(asset_types, key_field, target_id):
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

    scenes = (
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
                    # Animation-specific overrides from scene metadata
                    "animation_style": sc.animation_style if hasattr(sc, "animation_style") else "story",
                    "camera_effect": sc.camera_effect if hasattr(sc, "camera_effect") else "zoom_in",
                    "character_action": sc.character_action if hasattr(sc, "character_action") else "idle",
                    "character_expression": sc.character_expression if hasattr(sc, "character_expression") else "neutral",
                    "diagram_text": sc.diagram_text if hasattr(sc, "diagram_text") else "",
                }
            )
    else:
        for idx, sec in enumerate(render_sections, start=1):
            render_scenes.append(
                {
                    "scene_id": f"anim_fallback_{sec['section_id']}",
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
                    "animation_style": "story",
                    "camera_effect": "zoom_in",
                    "character_action": "idle",
                    "character_expression": "neutral",
                    "diagram_text": "",
                }
            )

    return render_sections, render_scenes, missing_warnings


def _generate_srt_for_scenes(
    scenes: list[dict[str, Any]], output_path: Path
) -> str | None:
    """Generate an SRT subtitle file from scene narration text.

    Returns the path to the SRT file, or None if no subtitles.
    """
    subtitle_entries: list[str] = []
    index = 1
    cursor = 0.0

    for sc in scenes:
        text = (sc.get("narration_text") or sc.get("overlay_text", "")).strip()
        dur = float(sc.get("duration_seconds", 5))
        if text:
            start_ms = int(round(cursor * 1000))
            end_ms = int(round((cursor + dur) * 1000))
            def fmt(ms: int) -> str:
                h = ms // 3_600_000
                ms %= 3_600_000
                m = ms // 60_000
                ms %= 60_000
                s = ms // 1_000
                ms %= 1_000
                return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
            subtitle_entries.append(str(index))
            subtitle_entries.append(f"{fmt(start_ms)} --> {fmt(end_ms)}")
            subtitle_entries.append(text)
            subtitle_entries.append("")
            index += 1
        cursor += dur

    if not subtitle_entries:
        return None

    srt_path = output_path.parent / f"{output_path.stem}.srt"
    srt_path.write_text("\n".join(subtitle_entries), encoding="utf-8")
    return str(srt_path)


def create_animation_render_job(
    db: Session,
    script_id: str,
    user_id: str,
    req: CreateRenderRequest | dict[str, Any] | None = None,
    dispatcher=None,
    cfg=settings,
) -> dict[str, Any]:
    """Create an animation render job (idempotent, like FFmpeg renders)."""
    script = _owned_script(db, script_id, user_id)
    parsed = (
        req
        if isinstance(req, CreateRenderRequest)
        else CreateRenderRequest.model_validate(req or {})
    )

    if not (script.storyboard_scenes or script.active_sections):
        raise AnimationError(
            "Script must have storyboard scenes or script sections before animating."
        )

    _resolve_background_music(db, str(script.workspace_id), parsed.background_music_asset_id)

    from app.ai.video.renderer import parse_presets

    presets = parse_presets(cfg.video_presets)
    if parsed.preset not in presets:
        raise AnimationError(f"Unsupported animation preset: {parsed.preset}")
    base = presets[parsed.preset]

    render_settings = parsed.model_dump(exclude={"force_regenerate"})
    render_settings["width"] = base.width
    render_settings["height"] = base.height
    render_settings["fps"] = base.fps
    render_settings["bitrate"] = base.bitrate
    render_settings["render_engine"] = "remotion_animation"

    key = hashlib.sha256(
        json.dumps(
            {
                "script_id": script_id,
                "user_id": user_id,
                "settings": render_settings,
                "engine": "animation",
            },
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()[:64]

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
        preset=parsed.preset,
        width=base.width,
        height=base.height,
        fps=base.fps,
        bitrate=base.bitrate,
        settings=render_settings,
        idempotency_key=key,
        attempt=1,
    )
    db.add(render)
    db.commit()
    db.refresh(render)

    if dispatcher is not None:
        task_id = dispatcher(str(render.id), str(script.id), user_id, parsed.preset)
        render.celery_task_id = task_id
        db.commit()
        db.refresh(render)

    from app.ai.video.approval_service import invalidate_approvals_for_script

    invalidate_approvals_for_script(
        db, str(script.id), user_id, exclude_render_id=str(render.id)
    )

    return to_read(render)
