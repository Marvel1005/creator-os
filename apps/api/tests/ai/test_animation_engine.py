"""Tests for the Phase 6.5 Procedural Animation Engine.

Tests the storyboard JSON builder, animation service, and integration
with existing media/storage layers. Remotion rendering is mocked since
it requires a full Node.js + Chromium environment.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.ai.video.animation import (
    _storyboard_to_json,
    _generate_srt_for_scenes,
    AnimationError,
)
from app.ai.video.schemas import CreateRenderRequest


class TestStoryboardJSON:
    """Test the storyboard JSON builder."""

    def test_storyboard_to_json_basic(self):
        """Build a minimal storyboard JSON from a mock script."""
        from types import SimpleNamespace

        script = SimpleNamespace(
            id="script_123",
            title="Test Video",
            generation_settings={
                "character_consistent_id": "char_hero",
                "character_name": "Hero",
                "character_style": "brainrot",
                "character_primary_color": "#FF3B30",
            },
            active_sections=[
                {
                    "section_id": "sec_1",
                    "heading": "Intro",
                    "narration_text": "Welcome to the show",
                    "on_screen_text": "Welcome!",
                    "estimated_duration_seconds": 5,
                },
            ],
            storyboard_scenes=[
                SimpleNamespace(
                    id="scene_1",
                    scene_number=1,
                    section_id="sec_1",
                    scene_purpose="Intro",
                    visual_concept="Hero waving",
                    shot_type="medium",
                    estimated_duration_seconds=5,
                    narration_excerpt="Welcome to the show",
                    on_screen_text="Welcome!",
                    animation_style="brainrot",
                    camera_effect="zoom_in",
                    character_action="wave",
                    character_expression="happy",
                    diagram_text="",
                )
            ],
        )

        sections = [
            {
                "section_id": "sec_1",
                "heading": "Intro",
                "narration_text": "Welcome to the show",
                "on_screen_text": "Welcome!",
                "duration_seconds": 5,
                "audio_path": None,
            }
        ]
        scenes = [
            {
                "scene_id": "scene_1",
                "scene_number": 1,
                "section_id": "sec_1",
                "scene_purpose": "Intro",
                "visual_concept": "Hero waving",
                "shot_type": "medium",
                "duration_seconds": 5,
                "narration_text": "Welcome to the show",
                "overlay_text": "Welcome!",
                "visual_path": None,
                "visual_mime": None,
                "visual_asset_id": None,
                "visual_type": None,
                "animation_style": "brainrot",
                "camera_effect": "zoom_in",
                "character_action": "wave",
                "character_expression": "happy",
                "diagram_text": "",
            }
        ]

        storyboard = _storyboard_to_json(
            script=script,
            sections=sections,
            scenes=scenes,
            audio_path=None,
            subtitle_path=None,
            preset="9:16",
            quality="balanced",
        )

        assert storyboard["video_id"] == "script_123"
        assert storyboard["title"] == "Test Video"
        assert storyboard["preset"] == "9:16"
        assert storyboard["character"]["consistent_id"] == "char_hero"
        assert storyboard["character"]["style"] == "brainrot"
        assert storyboard["character"]["primary_color"] == "#FF3B30"
        assert len(storyboard["scenes"]) == 1
        assert storyboard["scenes"][0]["character_action"] == "wave"
        assert storyboard["scenes"][0]["character_expression"] == "happy"
        assert storyboard["scenes"][0]["style"] == "brainrot"
        assert storyboard["duration_seconds"] == 5
        assert len(storyboard["subtitles"]) == 1
        assert storyboard["subtitles"][0]["text"] == "Welcome to the show"

    def test_storyboard_to_json_with_audio(self):
        """Include audio path in sections when provided."""
        from types import SimpleNamespace

        script = SimpleNamespace(
            id="script_456",
            title="Audio Test",
            generation_settings={},
            active_sections=[
                {
                    "section_id": "sec_1",
                    "heading": "Section 1",
                    "narration_text": "Hello world",
                    "on_screen_text": "Hello",
                    "estimated_duration_seconds": 4,
                }
            ],
            storyboard_scenes=[],
        )

        sections = [
            {
                "section_id": "sec_1",
                "heading": "Section 1",
                "narration_text": "Hello world",
                "on_screen_text": "Hello",
                "duration_seconds": 4,
                "audio_path": "/storage/media/tts/sec_1.mp3",
            }
        ]
        scenes = [
            {
                "scene_id": "scene_1",
                "scene_number": 1,
                "section_id": "sec_1",
                "scene_purpose": "Section 1",
                "visual_concept": "Talking head",
                "shot_type": "medium",
                "duration_seconds": 4,
                "narration_text": "Hello world",
                "overlay_text": "Hello",
                "visual_path": "/storage/media/image/sec_1.png",
                "visual_mime": "image/png",
                "visual_asset_id": None,
                "visual_type": "image",
                "animation_style": "story",
                "camera_effect": "none",
                "character_action": "idle",
                "character_expression": "neutral",
                "diagram_text": "",
            }
        ]

        storyboard = _storyboard_to_json(
            script=script,
            sections=sections,
            scenes=scenes,
            audio_path="/storage/media/tts/sec_1.mp3",
            subtitle_path=None,
            preset="16:9",
            quality="high",
        )

        assert storyboard["preset"] == "16:9"
        assert storyboard["duration_seconds"] == 4
        assert storyboard["scenes"][0]["image_path"] == "/storage/media/image/sec_1.png"
        assert storyboard["scenes"][0]["camera_effect"] == "none"

    def test_storyboard_to_json_defaults_when_no_scenes(self):
        """No scenes are added by _storyboard_to_json itself; fallback
        happens in _scene_media_assets_for_animation."""
        from types import SimpleNamespace

        script = SimpleNamespace(
            id="script_789",
            title="Fallback",
            generation_settings={},
            active_sections=[
                {
                    "section_id": "sec_1",
                    "heading": "Solo section",
                    "narration_text": "Just one section",
                    "on_screen_text": "",
                    "estimated_duration_seconds": 6,
                }
            ],
            storyboard_scenes=[],
        )

        sections = [
            {
                "section_id": "sec_1",
                "heading": "Solo section",
                "narration_text": "Just one section",
                "on_screen_text": "",
                "duration_seconds": 6,
                "audio_path": None,
            }
        ]
        scenes = []  # _storyboard_to_json passes scenes through as-is

        storyboard = _storyboard_to_json(
            script=script,
            sections=sections,
            scenes=scenes,
            audio_path=None,
            subtitle_path=None,
            preset="1:1",
            quality="draft",
        )

        assert storyboard["preset"] == "1:1"
        assert len(storyboard["scenes"]) == 0
        assert storyboard["duration_seconds"] == 0


class TestSRTGeneration:
    """Test SRT subtitle generation."""

    def test_generate_srt_from_scenes(self):
        scenes = [
            {
                "narration_text": "Hello world",
                "overlay_text": "",
                "duration_seconds": 3,
            },
            {
                "narration_text": "Welcome to CreatorOS",
                "overlay_text": "",
                "duration_seconds": 4,
            },
        ]

        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            tmp_path = Path(f.name)

        try:
            srt_path = _generate_srt_for_scenes(scenes, tmp_path)
            assert srt_path is not None
            content = Path(srt_path).read_text()
            assert "1\n" in content
            assert "Hello world" in content
            assert "Welcome to CreatorOS" in content
            assert "-->" in content
        finally:
            tmp_path.unlink(missing_ok=True)
            Path(srt_path).unlink(missing_ok=True)

    def test_generate_srt_empty_scenes(self):
        """No subtitles when no narration text."""
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            tmp_path = Path(f.name)

        try:
            srt_path = _generate_srt_for_scenes([], tmp_path)
            assert srt_path is None
        finally:
            tmp_path.unlink(missing_ok=True)


class TestAnimationError:
    """Test AnimationError exception."""

    def test_animation_error_has_code(self):
        err = AnimationError("Something failed")
        assert err.code == "ANIMATION_ERROR"
        assert err.status_code == 500


class TestCreateRenderRequest:
    """Test that CreateRenderRequest works for animation."""

    def test_create_render_request_defaults(self):
        req = CreateRenderRequest()
        assert req.preset == "9:16"
        assert req.quality == "balanced"
        assert req.subtitles_enabled is True

    def test_create_render_request_all_presets(self):
        for preset in ["9:16", "16:9", "1:1"]:
            req = CreateRenderRequest(preset=preset)
            assert req.preset == preset

    def test_create_render_request_custom_dimensions(self):
        req = CreateRenderRequest(
            preset="16:9",
            width=1920,
            height=1080,
            fps=30,
            bitrate="4000k",
            subtitles_enabled=True,
            subtitle_format="ass",
        )
        assert req.width == 1920
        assert req.height == 1080
        assert req.fps == 30
        assert req.bitrate == "4000k"
