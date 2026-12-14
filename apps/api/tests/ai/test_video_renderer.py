"""Tests for Phase 6 FFmpeg CLI rendering pipeline."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.ai.video.renderer import (
    FFmpegNotFoundError,
    RenderCancelledError,
    RenderPreset,
    build_ass,
    build_srt,
    build_timeline,
    detect_ffmpeg,
    parse_presets,
    probe_duration,
    render_clip,
    render_video,
)


def test_parse_presets_supports_defaults_and_overrides():
    presets = parse_presets("9:16:720:1280:30:3000k,16:9:1280:720:24:2500k")
    assert presets["9:16"] == RenderPreset("9:16", 720, 1280, 30, "3000k")
    assert presets["16:9"] == RenderPreset("16:9", 1280, 720, 24, "2500k")
    assert "1:1" in presets


def test_detect_ffmpeg_missing_raises_clear_error(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda _name: None)
    with pytest.raises(FFmpegNotFoundError, match="ffmpeg binary is not installed"):
        detect_ffmpeg()


def test_build_timeline_aligns_audio_scenes_and_intro_outro(tmp_path, monkeypatch):
    audio1 = tmp_path / "sec1.mp3"
    audio1.write_bytes(b"fake-mp3")
    monkeypatch.setattr("app.ai.video.renderer.probe_duration", lambda _p: 8.5)

    timeline = build_timeline(
        sections=[
            {"section_id": "sec_1", "audio_path": str(audio1), "duration_seconds": 5},
        ],
        scenes=[
            {
                "scene_id": "sc_1",
                "section_id": "sec_1",
                "duration_seconds": 3,
                "narration_text": "Part one narration.",
                "overlay_text": "Scene 1",
                "visual_path": None,
            },
            {
                "scene_id": "sc_2",
                "section_id": "sec_1",
                "duration_seconds": 3,
                "narration_text": "Part two narration.",
                "overlay_text": "Scene 2",
                "visual_path": None,
            },
        ],
        sync_to_audio=True,
        transition="crossfade",
        transition_duration=0.5,
        intro_text="Welcome Intro",
        intro_duration=2.0,
        outro_text="Thanks Outro",
        outro_duration=2.0,
    )

    clips = timeline["clips"]
    assert [c["kind"] for c in clips] == ["intro", "scene", "scene", "outro"]
    # Section planned 6s -> scaled up to 8.85s (8.5 + 0.35 pad) proportionally across both scenes.
    scene_sum = clips[1]["duration_seconds"] + clips[2]["duration_seconds"]
    assert scene_sum >= 8.8
    assert timeline["audio_tracks"][0]["start_seconds"] == 1.5
    assert timeline["total_duration"] > 10.0


def test_build_srt_and_ass_formatting():
    clips = [
        {
            "kind": "scene",
            "start_seconds": 0.0,
            "end_seconds": 4.5,
            "narration_text": "Creators ship faster with reproducible timelines.",
            "overlay_text": "Step 1: Script",
            "card_text": "",
        }
    ]
    srt = build_srt(clips)
    assert "00:00:00,000 --> 00:00:04,500" in srt
    assert "reproducible timelines" in srt

    ass = build_ass(
        clips,
        width=1080,
        height=1920,
        subtitles_enabled=True,
        font_name="DejaVu Sans",
        font_size=30,
        primary_color="#FFCC00",
        position="top",
        show_overlays=True,
    )
    assert "DejaVu Sans,53,&H0000CCFF" in ass  # 30 * (1920/1080) = 53
    assert ",8,32,32," in ass  # top alignment=8
    assert "Dialogue: 0,0:00:00.00,0:00:04.50,Default" in ass
    assert "Dialogue: 1,0:00:00.00,0:00:04.50,Overlay" in ass


def test_render_clip_supports_stock_video_and_motion_effects(tmp_path, monkeypatch):
    recorded_cmds: list[list[str]] = []

    class _DoneProc:
        def poll(self):
            return 0

        def communicate(self):
            return ("", "")

    def _fake_popen(cmd, **_kwargs):
        recorded_cmds.append(cmd)
        return _DoneProc()

    monkeypatch.setattr(subprocess, "Popen", _fake_popen)
    preset = RenderPreset("16:9", 1280, 720, 25, "2500k")

    stock_mp4 = tmp_path / "stock.mp4"
    stock_mp4.write_bytes(b"mp4data")
    render_clip(
        "ffmpeg",
        {
            "kind": "scene",
            "duration_seconds": 4.0,
            "visual_path": str(stock_mp4),
            "visual_mime": "video/mp4",
        },
        preset,
        tmp_path / "out1.mp4",
        motion_effect="zoom_in",
    )
    assert "-stream_loop" in recorded_cmds[0]

    img = tmp_path / "scene.jpg"
    img.write_bytes(b"jpgdata")
    render_clip(
        "ffmpeg",
        {
            "kind": "scene",
            "duration_seconds": 4.0,
            "visual_path": str(img),
            "visual_mime": "image/jpeg",
        },
        preset,
        tmp_path / "out2.mp4",
        motion_effect="pan",
    )
    cmd2_str = " ".join(recorded_cmds[1])
    assert "crop=1280:720" in cmd2_str


def test_render_clip_cancellation_terminates_process(tmp_path, monkeypatch):
    mock_proc = MagicMock()
    mock_proc.poll.return_value = None

    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: mock_proc)

    with pytest.raises(RenderCancelledError):
        render_clip(
            "ffmpeg",
            {"kind": "scene", "duration_seconds": 4.0, "visual_path": None},
            RenderPreset("9:16", 720, 1280, 25, "2000k"),
            tmp_path / "cancel.mp4",
            cancel_check=lambda: True,
        )
    mock_proc.terminate.assert_called_once()


@pytest.mark.skipif(
    os.environ.get("RUN_FFMPEG_TESTS") != "1" or not shutil.which("ffmpeg"),
    reason="Set RUN_FFMPEG_TESTS=1 with ffmpeg installed to run real rendering tests",
)
@pytest.mark.parametrize(
    "preset_name,preset",
    [
        ("9:16", RenderPreset("9:16", 360, 640, 24, "800k")),
        ("16:9", RenderPreset("16:9", 640, 360, 24, "800k")),
        ("1:1", RenderPreset("1:1", 480, 480, 24, "800k")),
    ],
)
def test_real_ffmpeg_renders_all_aspect_ratios_and_subtitles(tmp_path, preset_name, preset):
    # Generate tiny real test image and silent/tone audio or use existing repo Edge-TTS/Pollinations if present.
    repo_media = Path(__file__).resolve().parents[2] / "storage" / "media"
    img_candidates = list((repo_media / "image").glob("*.jpg"))
    tts_candidates = list((repo_media / "tts").glob("*.mp3"))

    img_path = img_candidates[0] if img_candidates else tmp_path / "frame.png"
    if not img_candidates:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=c=#2563EB:s=640x640:d=1", "-frames:v", "1", str(img_path)],
            check=True,
        )
    tts_path = tts_candidates[0] if tts_candidates else tmp_path / "voice.mp3"
    if not tts_candidates:
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "libmp3lame", str(tts_path)],
            check=True,
        )

    out_mp4 = tmp_path / f"real_{preset_name.replace(':', 'x')}.mp4"
    res = render_video(
        sections=[{"section_id": "sec_1", "duration_seconds": 3, "audio_path": str(tts_path)}],
        scenes=[
            {
                "scene_id": "sc_1",
                "section_id": "sec_1",
                "duration_seconds": 3,
                "narration_text": "CreatorOS Phase 6 renders real synchronized MP4 files.",
                "overlay_text": f"Preset {preset_name}",
                "visual_path": str(img_path),
                "visual_mime": "image/jpeg",
            },
            {
                "scene_id": "sc_2",
                "section_id": "sec_1",
                "duration_seconds": 2,
                "narration_text": "Missing visual falls back to a clean slate card.",
                "overlay_text": "Fallback Slate",
                "visual_path": None,
            },
        ],
        preset=preset,
        output_path=out_mp4,
        quality="draft",
        transition="fade",
        motion_effect="zoom_in",
        subtitles_enabled=True,
        subtitle_format="ass",
        intro_text="Real FFmpeg Test",
        outro_text="Done",
    )
    assert out_mp4.exists()
    assert res["file_size_bytes"] > 1000
    assert probe_duration(out_mp4) >= 4.0
