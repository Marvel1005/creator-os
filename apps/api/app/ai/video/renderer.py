"""Phase 6 Video Production Engine — FFmpeg CLI rendering pipeline.

Converts a Phase 4 script + storyboard and existing Phase 5 local media assets
into a downloadable MP4 video without calling media providers or using MoviePy.
Supports 9:16, 16:9, 1:1 presets, quality overrides, image + downloaded-video
scenes, audio-synchronized timelines, transitions/motion effects, SRT/ASS
subtitles & overlays, optional background music mixing, progress & cancellation.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.ai.exceptions import AIError
from app.config import settings

_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".avi"}


class FFmpegNotFoundError(AIError):
    status_code = 503
    code = "FFMPEG_NOT_FOUND"


class RenderError(AIError):
    status_code = 500
    code = "RENDER_ERROR"


class RenderCancelledError(AIError):
    status_code = 409
    code = "RENDER_CANCELLED"


@dataclass
class RenderPreset:
    name: str  # "9:16" | "16:9" | "1:1"
    width: int
    height: int
    fps: int
    bitrate: str


PRESETS: dict[str, RenderPreset] = {
    "9:16": RenderPreset("9:16", 1080, 1920, 25, "2500k"),
    "16:9": RenderPreset("16:9", 1920, 1080, 25, "4000k"),
    "1:1": RenderPreset("1:1", 1080, 1080, 25, "3000k"),
}

QUALITY_MAP: dict[str, tuple[int, str]] = {
    "draft": (28, "ultrafast"),
    "balanced": (23, "fast"),
    "high": (19, "medium"),
}


def parse_presets(csv: str | None) -> dict[str, RenderPreset]:
    """Parse `video_presets` csv into preset map; fall back to defaults."""
    presets: dict[str, RenderPreset] = dict(PRESETS)
    if not csv:
        return presets
    for item in csv.split(","):
        parts = item.strip().rsplit(":", 4)
        if len(parts) != 5:
            continue
        name, w, h, fps, br = parts
        try:
            presets[name] = RenderPreset(name, int(w), int(h), int(fps), br)
        except ValueError:
            continue
    return presets


def detect_ffmpeg() -> str:
    """Return the ffmpeg binary path, or raise FFmpegNotFoundError clearly."""
    binary = settings.ffmpeg_binary or "ffmpeg"
    path = shutil.which(binary)
    if not path:
        raise FFmpegNotFoundError(
            "ffmpeg binary is not installed or not on PATH. Install ffmpeg "
            "(e.g. `winget install ffmpeg` or container apt `ffmpeg`) and set "
            "FFMPEG_BINARY if it is not on PATH."
        )
    return path


def detect_ffprobe() -> str:
    binary = settings.ffprobe_binary or "ffprobe"
    path = shutil.which(binary)
    if not path:
        raise FFmpegNotFoundError("ffprobe binary is not installed or not on PATH.")
    return path


def probe_duration(path: str | Path) -> float:
    """Return media duration in seconds via ffprobe, or 0.0 if unavailable."""
    try:
        result = subprocess.run(
            [
                detect_ffprobe(),
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        return float(result.stdout.strip() or 0)
    except Exception:
        return 0.0


def _is_video_asset(path: str | None, mime_type: str | None = None) -> bool:
    if mime_type and mime_type.lower().startswith("video/"):
        return True
    if not path:
        return False
    return Path(path).suffix.lower() in _VIDEO_EXTENSIONS


def _escape_ffmpeg_filter_path(path: str) -> str:
    """Escape a file path for FFmpeg subtitles/ass filter (Windows-safe)."""
    p = str(path).replace("\\", "/")
    return p.replace(":", "\\:").replace("'", "\\'")


def _ass_color(hex_color: str) -> str:
    """Convert `#RRGGBB` into ASS `&H00BBGGRR`."""
    h = hex_color.lstrip("#")
    if len(h) != 6:
        return "&H00FFFFFF"
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b.upper()}{g.upper()}{r.upper()}"


def _srt_timestamp(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h = ms // 3_600_000
    ms %= 3_600_000
    m = ms // 60_000
    ms %= 60_000
    s = ms // 1_000
    ms %= 1_000
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _ass_timestamp(seconds: float) -> str:
    cs = max(0, int(round(seconds * 100)))
    h = cs // 360_000
    cs %= 360_000
    m = cs // 6_000
    cs %= 6_000
    s = cs // 100
    cs %= 100
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _ass_text(text: str) -> str:
    return text.replace("\r\n", " ").replace("\n", "\\N").replace("{", "(").replace("}", ")")


def build_timeline(
    *,
    sections: list[dict[str, Any]],
    scenes: list[dict[str, Any]],
    sync_to_audio: bool = True,
    transition: str = "fade",
    transition_duration: float = 0.5,
    intro_text: str | None = None,
    intro_duration: float = 2.5,
    outro_text: str | None = None,
    outro_duration: float = 2.5,
) -> dict[str, Any]:
    """Convert script sections + storyboard scenes into a synchronized timeline."""
    audio_by_section: dict[str, tuple[str, float]] = {}
    for sec in sections:
        sid = str(sec.get("section_id") or "")
        ap = sec.get("audio_path")
        if ap and Path(ap).exists():
            dur = probe_duration(ap) or float(sec.get("duration_seconds") or 0)
            audio_by_section[sid] = (str(ap), float(dur))

    # Clone scenes and synchronize scene durations to section audio length.
    ordered_scenes = [dict(sc) for sc in scenes]
    section_groups: dict[str, list[dict[str, Any]]] = {}
    for sc in ordered_scenes:
        sid = str(sc.get("section_id") or "")
        section_groups.setdefault(sid, []).append(sc)
        sc["duration_seconds"] = max(2.0, float(sc.get("duration_seconds") or 5.0))

    if sync_to_audio:
        for sid, grp in section_groups.items():
            if sid not in audio_by_section:
                continue
            _ap, audio_dur = audio_by_section[sid]
            if audio_dur <= 0:
                continue
            target_dur = audio_dur + 0.35
            total_planned = sum(float(s["duration_seconds"]) for s in grp)
            if total_planned < target_dur and total_planned > 0:
                scale = target_dur / total_planned
                for s in grp:
                    s["duration_seconds"] = round(float(s["duration_seconds"]) * scale, 2)

    timeline_clips: list[dict[str, Any]] = []
    if intro_text and intro_text.strip():
        timeline_clips.append(
            {
                "kind": "intro",
                "section_id": None,
                "duration_seconds": max(1.0, float(intro_duration)),
                "visual_path": None,
                "visual_mime": None,
                "narration_text": "",
                "overlay_text": "",
                "card_text": intro_text.strip(),
            }
        )

    for sc in ordered_scenes:
        timeline_clips.append(
            {
                "kind": "scene",
                "scene_id": sc.get("scene_id"),
                "section_id": sc.get("section_id"),
                "duration_seconds": float(sc["duration_seconds"]),
                "visual_path": sc.get("visual_path") or sc.get("image_path"),
                "visual_mime": sc.get("visual_mime"),
                "narration_text": (sc.get("narration_text") or "").strip(),
                "overlay_text": (sc.get("overlay_text") or sc.get("on_screen_text") or "").strip(),
                "card_text": "",
            }
        )

    if outro_text and outro_text.strip():
        timeline_clips.append(
            {
                "kind": "outro",
                "section_id": None,
                "duration_seconds": max(1.0, float(outro_duration)),
                "visual_path": None,
                "visual_mime": None,
                "narration_text": "",
                "overlay_text": "",
                "card_text": outro_text.strip(),
            }
        )

    # Compute exact cumulative start/end timestamps (accounting for xfade overlap).
    xfade_d = (
        min(float(transition_duration), 1.5)
        if transition == "crossfade" and len(timeline_clips) >= 2
        else 0.0
    )
    cursor = 0.0
    section_first_start: dict[str, float] = {}
    for idx, clip in enumerate(timeline_clips):
        dur = float(clip["duration_seconds"])
        if idx > 0 and xfade_d > 0:
            effective_xfade = min(xfade_d, dur * 0.4, float(timeline_clips[idx - 1]["duration_seconds"]) * 0.4)
            cursor = max(0.0, cursor - effective_xfade)
        clip["start_seconds"] = round(cursor, 3)
        clip["end_seconds"] = round(cursor + dur, 3)
        sid = clip.get("section_id")
        if sid and sid not in section_first_start:
            section_first_start[str(sid)] = clip["start_seconds"]
        cursor += dur

    audio_tracks: list[dict[str, Any]] = []
    for sec in sections:
        sid = str(sec.get("section_id") or "")
        if sid in audio_by_section and sid in section_first_start:
            ap, a_dur = audio_by_section[sid]
            audio_tracks.append(
                {
                    "section_id": sid,
                    "audio_path": ap,
                    "start_seconds": section_first_start[sid],
                    "duration_seconds": a_dur,
                }
            )

    return {
        "clips": timeline_clips,
        "audio_tracks": audio_tracks,
        "total_duration": round(cursor, 3),
        "xfade_duration": xfade_d,
    }


def build_srt(clips: list[dict[str, Any]]) -> str:
    """Build SRT subtitles from timeline clips or raw scene dicts."""
    lines: list[str] = []
    index = 1
    t = 0.0
    for item in clips:
        text = (item.get("narration_text") or "").strip()
        dur = float(item.get("duration_seconds") or 5.0)
        start_sec = float(item["start_seconds"]) if "start_seconds" in item else t
        end_sec = float(item["end_seconds"]) if "end_seconds" in item else (start_sec + dur)
        if text:
            lines.append(str(index))
            lines.append(f"{_srt_timestamp(start_sec)} --> {_srt_timestamp(end_sec)}")
            lines.append(text)
            lines.append("")
            index += 1
        t += dur
    return "\n".join(lines)


def build_ass(
    clips: list[dict[str, Any]],
    *,
    width: int,
    height: int,
    subtitles_enabled: bool = True,
    font_name: str = "DejaVu Sans",
    font_size: int = 28,
    primary_color: str = "#FFFFFF",
    position: str = "bottom",
    show_overlays: bool = True,
) -> str:
    """Build ASS subtitle + overlay + intro/outro card script."""
    align = {"bottom": 2, "center": 5, "top": 8}.get(position, 2)
    margin_v = max(24, int(height * 0.06))
    scaled_size = max(14, int(font_size * (height / 1080.0)))
    overlay_size = max(16, int(scaled_size * 1.05))
    card_size = max(22, int(scaled_size * 1.45))
    ass_primary = _ass_color(primary_color)

    header = "\n".join(
        [
            "[Script Info]",
            "ScriptType: v4.00+",
            f"PlayResX: {width}",
            f"PlayResY: {height}",
            "WrapStyle: 0",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
            "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, "
            "Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            f"Style: Default,{font_name},{scaled_size},{ass_primary},&H000000FF,&H00000000,&H64000000,"
            f"0,0,0,0,100,100,0,0,1,2,1,{align},32,32,{margin_v},1",
            f"Style: Overlay,{font_name},{overlay_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
            f"1,0,0,0,100,100,0,0,3,2,0,8,32,32,{margin_v},1",
            f"Style: Card,{font_name},{card_size},&H00FFFFFF,&H000000FF,&H00000000,&H80000000,"
            f"1,0,0,0,100,100,0,0,1,3,1,5,48,48,32,1",
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )

    events: list[str] = [header]
    for clip in clips:
        st = _ass_timestamp(float(clip.get("start_seconds") or 0.0))
        et = _ass_timestamp(float(clip.get("end_seconds") or 5.0))
        if clip.get("card_text"):
            events.append(f"Dialogue: 2,{st},{et},Card,,0,0,0,,{_ass_text(clip['card_text'])}")
            continue
        if show_overlays and clip.get("overlay_text"):
            events.append(f"Dialogue: 1,{st},{et},Overlay,,0,0,0,,{_ass_text(clip['overlay_text'])}")
        if subtitles_enabled and clip.get("narration_text"):
            events.append(f"Dialogue: 0,{st},{et},Default,,0,0,0,,{_ass_text(clip['narration_text'])}")

    return "\n".join(events) + "\n"


def _run_ffmpeg_cancellable(
    cmd: list[str],
    *,
    timeout: int,
    cancel_check: Callable[[], bool] | None = None,
    error_prefix: str = "FFmpeg command failed",
) -> None:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    deadline = time.monotonic() + timeout
    while True:
        ret = proc.poll()
        if ret is not None:
            _out, err = proc.communicate()
            if ret != 0:
                raise RenderError(f"{error_prefix}: {(err or '')[-500:]}")
            return
        if cancel_check is not None and cancel_check():
            proc.terminate()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            raise RenderCancelledError("Render cancelled by user")
        if time.monotonic() > deadline:
            proc.kill()
            proc.wait()
            raise RenderError(f"{error_prefix}: timed out after {timeout}s")
        time.sleep(0.2)


def _motion_filter(
    preset: RenderPreset,
    duration: float,
    motion_effect: str,
    transition: str,
    transition_duration: float,
    *,
    is_video: bool,
) -> str:
    w, h, fps = preset.width, preset.height, preset.fps
    frames = max(1, int(round(duration * fps)))
    if is_video or motion_effect == "static":
        base = f"scale=w={w}:h={h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},setsar=1"
    elif motion_effect == "zoom_out":
        base = (
            f"scale=w={w}:h={h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"zoompan=z='if(lte(on,1),1.15,max(1.0,zoom-0.0015))':x='iw/2-(iw/zoom)/2':"
            f"y='ih/2-(ih/zoom)/2':d={frames}:s={w}x{h}:fps={fps},setsar=1"
        )
    elif motion_effect == "pan":
        pw, ph = int(w * 1.16), int(h * 1.16)
        safe_dur = max(0.5, duration)
        base = (
            f"scale=w={pw}:h={ph}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h}:x='(iw-{w})*min(1,t/{safe_dur})':y='(ih-{h})/2',fps={fps},setsar=1"
        )
    else:  # zoom_in default
        base = (
            f"scale=w={w}:h={h}:force_original_aspect_ratio=increase,crop={w}:{h},"
            f"zoompan=z='min(zoom+0.0015,1.15)':x='iw/2-(iw/zoom)/2':"
            f"y='ih/2-(ih/zoom)/2':d={frames}:s={w}x{h}:fps={fps},setsar=1"
        )

    if transition == "fade":
        fade_d = round(min(float(transition_duration), max(0.15, duration / 2.5)), 2)
        fade_out_start = round(max(0.0, duration - fade_d), 2)
        base += f",fade=t=in:st=0:d={fade_d},fade=t=out:st={fade_out_start}:d={fade_d}"

    return f"[0:v]{base},format=yuv420p[v]"


def render_clip(
    ffmpeg: str,
    clip: dict[str, Any],
    preset: RenderPreset,
    out_path: Path,
    *,
    crf: int = 23,
    encoder_preset: str = "fast",
    motion_effect: str = "zoom_in",
    transition: str = "fade",
    transition_duration: float = 0.5,
    cancel_check: Callable[[], bool] | None = None,
) -> None:
    """Render a single timeline clip (image, downloaded video, or intro/outro card) video-only."""
    duration = max(1.0, float(clip.get("duration_seconds") or 5.0))
    vpath = clip.get("visual_path")
    vmime = clip.get("visual_mime")
    has_file = bool(vpath and Path(vpath).exists())
    is_vid = has_file and _is_video_asset(vpath, vmime)

    cmd: list[str] = [ffmpeg, "-y", "-loglevel", "error"]
    if is_vid:
        cmd += ["-stream_loop", "-1", "-i", str(vpath)]
    elif has_file:
        cmd += ["-loop", "1", "-i", str(vpath)]
    else:
        cmd += [
            "-f",
            "lavfi",
            "-i",
            f"color=c=#14141C:s={preset.width}x{preset.height}:r={preset.fps}",
        ]

    vf = _motion_filter(
        preset,
        duration,
        "static" if not has_file else motion_effect,
        transition,
        transition_duration,
        is_video=is_vid,
    )
    cmd += [
        "-filter_complex",
        vf,
        "-map",
        "[v]",
        "-an",
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        encoder_preset,
        "-crf",
        str(crf),
        "-r",
        str(preset.fps),
        "-pix_fmt",
        "yuv420p",
        str(out_path),
    ]
    _run_ffmpeg_cancellable(
        cmd,
        timeout=min(300, settings.video_render_timeout_seconds),
        cancel_check=cancel_check,
        error_prefix="Clip render failed",
    )


def render_video(
    *,
    scenes: list[dict[str, Any]],
    sections: list[dict[str, Any]] | None = None,
    preset: RenderPreset,
    output_path: Path,
    quality: str = "balanced",
    transition: str = "fade",
    transition_duration: float = 0.5,
    motion_effect: str = "zoom_in",
    subtitles_enabled: bool = True,
    subtitle_format: str = "ass",
    subtitle_font: str = "DejaVu Sans",
    subtitle_font_size: int = 28,
    subtitle_color: str = "#FFFFFF",
    subtitle_position: str = "bottom",
    show_overlays: bool = True,
    sync_to_audio: bool = True,
    voice_volume: float = 1.0,
    music_volume: float = 0.2,
    background_music: str | None = None,
    intro_text: str | None = None,
    outro_text: str | None = None,
    intro_duration_seconds: float = 2.5,
    outro_duration_seconds: float = 2.5,
    progress_cb: Callable[[int], None] | None = None,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Render a full synchronized video MP4 on local disk."""
    if not scenes:
        raise RenderError("No scenes to render.")

    ffmpeg = detect_ffmpeg()
    crf, enc_preset = QUALITY_MAP.get(quality, (settings.video_crf, settings.video_encoder_preset))

    effective_sections = sections if sections is not None else []
    if not effective_sections:
        # Derive section audio fallback if caller passed direct scene audio_path entries.
        seen_sids: set[str] = set()
        for idx, sc in enumerate(scenes):
            sid = str(sc.get("section_id") or f"sec_{idx + 1}")
            sc["section_id"] = sid
            if sid not in seen_sids:
                seen_sids.add(sid)
                effective_sections.append(
                    {
                        "section_id": sid,
                        "duration_seconds": sc.get("duration_seconds", 5),
                        "audio_path": sc.get("audio_path"),
                    }
                )

    timeline = build_timeline(
        sections=effective_sections,
        scenes=scenes,
        sync_to_audio=sync_to_audio,
        transition=transition,
        transition_duration=transition_duration,
        intro_text=intro_text,
        intro_duration=intro_duration_seconds,
        outro_text=outro_text,
        outro_duration=outro_duration_seconds,
    )
    clips_meta: list[dict[str, Any]] = timeline["clips"]
    audio_tracks: list[dict[str, Any]] = timeline["audio_tracks"]
    total_dur = max(1.0, float(timeline["total_duration"]))
    xfade_d = float(timeline["xfade_duration"])

    if progress_cb:
        progress_cb(10)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="creatoros-render-") as tmp:
        tmp_path = Path(tmp)
        clip_files: list[Path] = []
        total_clips = len(clips_meta)

        for idx, clip in enumerate(clips_meta, start=1):
            if cancel_check and cancel_check():
                raise RenderCancelledError("Render cancelled by user")
            clip_path = tmp_path / f"clip_{idx:03d}.mp4"
            render_clip(
                ffmpeg,
                clip,
                preset,
                clip_path,
                crf=crf,
                encoder_preset=enc_preset,
                motion_effect=motion_effect,
                transition="cut" if transition == "crossfade" else transition,
                transition_duration=transition_duration,
                cancel_check=cancel_check,
            )
            clip_files.append(clip_path)
            if progress_cb:
                progress_cb(10 + int(60 * (idx / total_clips)))

        combined = tmp_path / "combined_video.mp4"
        if len(clip_files) == 1:
            combined = clip_files[0]
        elif transition == "crossfade" and xfade_d > 0:
            xfade_cmd: list[str] = [ffmpeg, "-y", "-loglevel", "error"]
            for cf in clip_files:
                xfade_cmd += ["-i", str(cf)]
            parts: list[str] = []
            prev_label = "[0:v]"
            for idx in range(1, len(clip_files)):
                offset = max(0.1, float(clips_meta[idx]["start_seconds"]))
                out_label = "[vout]" if idx == len(clip_files) - 1 else f"[vx{idx}]"
                parts.append(
                    f"{prev_label}[{idx}:v]xfade=transition=fade:duration={xfade_d:.2f}:offset={offset:.3f}{out_label}"
                )
                prev_label = out_label
            xfade_cmd += [
                "-filter_complex",
                ";".join(parts),
                "-map",
                "[vout]",
                "-c:v",
                "libx264",
                "-preset",
                enc_preset,
                "-crf",
                str(crf),
                "-pix_fmt",
                "yuv420p",
                str(combined),
            ]
            _run_ffmpeg_cancellable(
                xfade_cmd,
                timeout=settings.video_render_timeout_seconds,
                cancel_check=cancel_check,
                error_prefix="Crossfade concat failed",
            )
        else:
            concat_list = tmp_path / "concat.txt"
            concat_list.write_text(
                "\n".join(f"file '{str(c)}'" for c in clip_files),
                encoding="utf-8",
            )
            _run_ffmpeg_cancellable(
                [
                    ffmpeg,
                    "-y",
                    "-loglevel",
                    "error",
                    "-f",
                    "concat",
                    "-safe",
                    "0",
                    "-i",
                    str(concat_list),
                    "-c",
                    "copy",
                    str(combined),
                ],
                timeout=settings.video_render_timeout_seconds,
                cancel_check=cancel_check,
                error_prefix="Concat failed",
            )

        if progress_cb:
            progress_cb(80)

        # Build subtitles/overlays file
        srt_text = build_srt(clips_meta)
        has_ass_content = subtitles_enabled or show_overlays or bool(intro_text or outro_text)
        final_cmd: list[str] = [ffmpeg, "-y", "-loglevel", "error", "-i", str(combined)]
        filter_parts: list[str] = []

        if has_ass_content:
            if subtitle_format == "srt" and subtitles_enabled and not show_overlays and not intro_text and not outro_text:
                sub_path = tmp_path / "subtitles.srt"
                sub_path.write_text(srt_text or "1\n00:00:00,000 --> 00:00:00,500\n \n", encoding="utf-8")
                align = {"bottom": 2, "center": 5, "top": 8}.get(subtitle_position, 2)
                force_style = (
                    f"FontName={subtitle_font},FontSize={subtitle_font_size},"
                    f"PrimaryColour={_ass_color(subtitle_color)},Alignment={align}"
                )
                sub_filter = f"subtitles='{_escape_ffmpeg_filter_path(str(sub_path))}':force_style='{force_style}'"
            else:
                ass_text = build_ass(
                    clips_meta,
                    width=preset.width,
                    height=preset.height,
                    subtitles_enabled=subtitles_enabled,
                    font_name=subtitle_font,
                    font_size=subtitle_font_size,
                    primary_color=subtitle_color,
                    position=subtitle_position,
                    show_overlays=show_overlays,
                )
                ass_path = tmp_path / "subtitles.ass"
                ass_path.write_text(ass_text, encoding="utf-8")
                sub_filter = f"ass='{_escape_ffmpeg_filter_path(str(ass_path))}'"
            filter_parts.append(f"[0:v]{sub_filter}[v]")
            v_map = "[v]"
        else:
            v_map = "0:v"

        # Build timeline audio mix (delayed voiceover tracks + looped background music or silent bed).
        audio_inputs: list[str] = []
        audio_labels: list[str] = []
        next_idx = 1

        for track in audio_tracks:
            audio_inputs += ["-i", str(track["audio_path"])]
            delay_ms = max(0, int(round(float(track["start_seconds"]) * 1000)))
            lbl = f"[vo{next_idx}]"
            filter_parts.append(
                f"[{next_idx}:a]aresample=44100,aformat=channel_layouts=stereo,"
                f"volume={voice_volume:.2f},adelay={delay_ms}|{delay_ms}{lbl}"
            )
            audio_labels.append(lbl)
            next_idx += 1

        if background_music and Path(background_music).exists():
            audio_inputs += ["-stream_loop", "-1", "-i", str(background_music)]
            lbl = f"[bgm{next_idx}]"
            fade_out_st = max(0.0, total_dur - 1.0)
            filter_parts.append(
                f"[{next_idx}:a]atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS,"
                f"aresample=44100,aformat=channel_layouts=stereo,"
                f"volume={music_volume:.2f},afade=t=out:st={fade_out_st:.2f}:d=1{lbl}"
            )
            audio_labels.append(lbl)
            next_idx += 1

        if not audio_labels:
            audio_inputs += ["-f", "lavfi", "-t", f"{total_dur:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
            a_map = f"{next_idx}:a"
        elif len(audio_labels) == 1:
            filter_parts.append(f"{audio_labels[0]}apad=whole_dur={total_dur:.3f}[aout]")
            a_map = "[aout]"
        else:
            joined = "".join(audio_labels)
            filter_parts.append(
                f"{joined}amix=inputs={len(audio_labels)}:duration=longest:normalize=0,"
                f"atrim=0:{total_dur:.3f},asetpts=PTS-STARTPTS[aout]"
            )
            a_map = "[aout]"

        final_cmd += audio_inputs
        if filter_parts:
            final_cmd += ["-filter_complex", ";".join(filter_parts)]
        final_cmd += [
            "-map",
            v_map,
            "-map",
            a_map,
            "-t",
            f"{total_dur:.3f}",
            "-c:v",
            "libx264",
            "-preset",
            enc_preset,
            "-crf",
            str(crf),
            "-r",
            str(preset.fps),
            "-b:v",
            preset.bitrate,
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(output_path),
        ]

        _run_ffmpeg_cancellable(
            final_cmd,
            timeout=settings.video_render_timeout_seconds,
            cancel_check=cancel_check,
            error_prefix="Final encode failed",
        )

    if progress_cb:
        progress_cb(95)

    if not output_path.exists():
        raise RenderError("Render completed but output file was not produced.")

    duration = probe_duration(output_path)
    size = output_path.stat().st_size
    return {
        "output_path": str(output_path),
        "duration_seconds": int(round(duration)) if duration else int(round(total_dur)),
        "file_size_bytes": size,
        "srt_preview": srt_text,
    }
