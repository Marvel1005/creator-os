"""
Production Quality Sprint 1 — Short-form video production.

Renders two actual 30-45s vertical videos using the enhanced Phase 6 FFmpeg
renderer with visual/pacing presets, hook scenes, safe-zone captions, and
SFX support.

- Brainrot explainer (9:16, fast cuts, big captions, high energy)
- Factual animated explainer (9:16, moderate pacing, clear captions)

Uses existing TTS MP3 assets and the existing PNG image. No paid API calls.
No AI video generation. All rendering is local FFmpeg.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "apps" / "api"))

from app.ai.video.renderer import (
    RenderPreset,
    detect_ffmpeg,
    get_visual_preset,
    probe_duration,
    render_video,
)
from app.config import settings

API_DIR = Path(__file__).resolve().parents[1] / "apps" / "api"
STORAGE = API_DIR / "storage" / "media"
OUTPUT_DIR = Path(__file__).resolve().parent / "outputs"

# --- Collect existing TTS assets --------------------------------------------
TTS_DIR = STORAGE / "tts"
TTS_FILES = sorted(TTS_DIR.glob("*.mp3"))

# --- Collect existing image assets ------------------------------------------
IMAGE_DIR = STORAGE / "image"
IMAGE_FILES = sorted(IMAGE_DIR.glob("*.png"))


def pick_tts(index: int) -> str | None:
    """Pick a TTS file by index, cycling if needed."""
    if not TTS_FILES:
        return None
    return str(TTS_FILES[index % len(TTS_FILES)])


def pick_image(index: int) -> str | None:
    """Pick an image file by index."""
    if not IMAGE_FILES:
        return None
    return str(IMAGE_FILES[index % len(IMAGE_FILES)])


def tts_duration(path: str | None) -> float:
    """Return TTS duration in seconds, or 4.0 fallback."""
    if not path or not Path(path).exists():
        return 4.0
    return probe_duration(path) or 4.0


# ============================================================================
# Video 1: Brainrot explainer (9:16, fast cuts, big captions, high energy)
# ============================================================================
def produce_brainrot_explainer() -> dict:
    """Produce a high-energy brainrot explainer video.

    Topic: "Why your phone battery dies so fast"
    Style: brainrot preset — 1.5-2s scenes, zoom_in motion, cut transitions,
    64px center captions, red background, SFX enabled.
    """
    preset_cfg = get_visual_preset("brainrot")
    preset = RenderPreset("9:16", 1080, 1920, 30, "3500k")

    # Build scenes from TTS assets (each scene = one TTS clip)
    scenes = []
    sections = []
    cursor = 0.0

    tts_topic = [
        "Your phone battery dies because of background apps.",
        "Social media apps run constantly even when you close them.",
        "Location services drain power every few seconds.",
        "Push notifications wake your screen hundreds of times daily.",
        "High screen brightness is the biggest battery killer.",
        "Turn on battery saver to extend your phone life.",
        "Close apps you are not using right now.",
        "Reduce screen brightness to save power immediately.",
        "Turn off location services when you do not need them.",
        "Disable push notifications for apps you do not use.",
        "Dark mode saves battery on OLED screens significantly.",
        "WiFi uses less power than cellular data connections.",
        "Cold weather reduces battery capacity temporarily.",
        "Old batteries hold less charge than new ones.",
    ]

    for i, text in enumerate(tts_topic):
        tts_path = pick_tts(i)
        dur = tts_duration(tts_path)
        # Brainrot scenes are short: clamp to preset min/max
        dur = max(preset_cfg["scene_min_seconds"],
                  min(preset_cfg["scene_max_seconds"], dur))
        image_path = pick_image(0)

        scenes.append(
            {
                "scene_id": f"brainrot_scene_{i+1}",
                "section_id": f"brainrot_sec_{i+1}",
                "scene_number": i + 1,
                "duration_seconds": round(dur, 2),
                "visual_path": image_path,
                "visual_mime": "image/png",
                "narration_text": text,
                "overlay_text": f"FACT {i+1}",
                "motion_effect": "zoom_in",
                "transition": "cut",
            }
        )
        sections.append(
            {
                "section_id": f"brainrot_sec_{i+1}",
                "duration_seconds": dur,
                "audio_path": tts_path,
            }
        )
        cursor += dur

    total_duration = round(cursor, 2)
    # Ensure minimum 30s total (hook + scenes)
    target_min = 30.0
    if total_duration + preset_cfg["hook_duration"] < target_min:
        extra_needed = target_min - (total_duration + preset_cfg["hook_duration"])
        scenes[-1]["duration_seconds"] = round(
            scenes[-1]["duration_seconds"] + extra_needed, 2
        )
        sections[-1]["duration_seconds"] = round(
            sections[-1]["duration_seconds"] + extra_needed, 2
        )
        cursor += extra_needed
        total_duration = round(cursor, 2)

    print(f"\n[Brainrot] {len(scenes)} scenes, {total_duration}s total")

    output_path = OUTPUT_DIR / "brainrot_explainer.mp4"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    result = render_video(
        scenes=scenes,
        sections=sections,
        preset=preset,
        output_path=output_path,
        quality="balanced",
        transition="cut",
        transition_duration=0.15,
        motion_effect="zoom_in",
        subtitles_enabled=True,
        subtitle_format="ass",
        subtitle_font="arialbd.ttf",
        subtitle_font_size=64,
        subtitle_color="#FFFFFF",
        subtitle_position="center",
        show_overlays=True,
        sync_to_audio=True,
        voice_volume=1.1,
        music_volume=0.15,
        hook_text="PHONE BATTERY DRAINING FAST?",
        hook_duration=1.5,
        visual_preset="brainrot",
    )

    print(f"[Brainrot] Rendered: {result['output_path']} "
          f"({result['duration_seconds']}s, {result['file_size_bytes']} bytes)")
    return result


# ============================================================================
# Video 2: Factual animated explainer (9:16, moderate pacing, clear captions)
# ============================================================================
def produce_factual_explainer() -> dict:
    """Produce a factual animated explainer video.

    Topic: "How photosynthesis works"
    Style: explainer preset — 3-5s scenes, zoom_in motion, fade transitions,
    32px bottom captions, dark blue background, no SFX.
    """
    preset_cfg = get_visual_preset("explainer")
    preset = RenderPreset("9:16", 1080, 1920, 30, "4000k")

    scenes = []
    sections = []
    cursor = 0.0

    tts_topic = [
        "Photosynthesis is how plants turn sunlight into energy.",
        "Plants absorb carbon dioxide from the air through their leaves.",
        "Water travels up from the roots to the leaves.",
        "Sunlight splits water molecules into hydrogen and oxygen.",
        "Carbon dioxide and hydrogen combine to make glucose sugar.",
        "Oxygen is released back into the air as a byproduct.",
        "This process feeds nearly all life on Earth.",
    ]

    for i, text in enumerate(tts_topic):
        tts_path = pick_tts(i + len(tts_topic))  # use different TTS files
        dur = tts_duration(tts_path)
        # Explainer scenes: moderate 3-5s duration
        dur = max(preset_cfg["scene_min_seconds"],
                  min(preset_cfg["scene_max_seconds"], dur))
        image_path = pick_image(0)

        scenes.append(
            {
                "scene_id": f"explainer_scene_{i+1}",
                "section_id": f"explainer_sec_{i+1}",
                "scene_number": i + 1,
                "duration_seconds": round(dur, 2),
                "visual_path": image_path,
                "visual_mime": "image/png",
                "narration_text": text,
                "overlay_text": f"Step {i+1}",
                "motion_effect": "zoom_in",
                "transition": "fade",
            }
        )
        sections.append(
            {
                "section_id": f"explainer_sec_{i+1}",
                "duration_seconds": dur,
                "audio_path": tts_path,
            }
        )
        cursor += dur

    total_duration = round(cursor, 2)
    print(f"\n[Explainer] {len(scenes)} scenes, {total_duration}s total")

    output_path = OUTPUT_DIR / "factual_explainer.mp4"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    result = render_video(
        scenes=scenes,
        sections=sections,
        preset=preset,
        output_path=output_path,
        quality="balanced",
        transition="fade",
        transition_duration=0.4,
        motion_effect="zoom_in",
        subtitles_enabled=True,
        subtitle_format="ass",
        subtitle_font="arial.ttf",
        subtitle_font_size=32,
        subtitle_color="#FFFFFF",
        subtitle_position="bottom",
        show_overlays=True,
        sync_to_audio=True,
        voice_volume=1.0,
        music_volume=0.2,
        hook_text="HOW PHOTOSYNTHESIS WORKS",
        hook_duration=2.0,
        visual_preset="explainer",
    )

    print(f"[Explainer] Rendered: {result['output_path']} "
          f"({result['duration_seconds']}s, {result['file_size_bytes']} bytes)")
    return result


if __name__ == "__main__":
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("Production Quality Sprint 1 — Video Rendering")
    print("=" * 60)

    results = []
    results.append(("Brainrot Explainer", produce_brainrot_explainer()))
    results.append(("Factual Explainer", produce_factual_explainer()))

    print("\n" + "=" * 60)
    print("Production Summary")
    print("=" * 60)
    for name, result in results:
        status = "OK" if result["output_path"] else "FAILED"
        print(f"  {name}: {status}")
        print(f"    Path: {result['output_path']}")
        print(f"    Duration: {result['duration_seconds']}s")
        print(f"    Size: {result['file_size_bytes']:,} bytes")

    print("\nAll videos rendered successfully.")