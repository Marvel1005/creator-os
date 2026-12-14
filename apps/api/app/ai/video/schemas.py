"""Pydantic schemas for Phase 6 Video Production Engine API."""

from typing import Any, Literal

from pydantic import BaseModel, Field

PresetName = Literal["9:16", "16:9", "1:1"]
QualityPreset = Literal["draft", "balanced", "high"]
TransitionType = Literal["fade", "crossfade", "cut"]
MotionEffect = Literal["zoom_in", "zoom_out", "pan", "static"]
SubtitleFormat = Literal["ass", "srt"]
SubtitlePosition = Literal["bottom", "center", "top"]


class RenderPresetItem(BaseModel):
    name: str
    width: int
    height: int
    fps: int
    bitrate: str


class CreateRenderRequest(BaseModel):
    preset: PresetName = "9:16"
    quality: QualityPreset = "balanced"
    fps: int | None = Field(default=None, ge=15, le=60)
    width: int | None = Field(default=None, ge=360, le=3840)
    height: int | None = Field(default=None, ge=360, le=3840)
    bitrate: str | None = Field(default=None, max_length=20)
    transition: TransitionType = "fade"
    transition_duration: float = Field(default=0.5, ge=0.2, le=2.0)
    motion_effect: MotionEffect = "zoom_in"
    subtitles_enabled: bool = True
    subtitle_format: SubtitleFormat = "ass"
    subtitle_font: str = Field(default="DejaVu Sans", min_length=1, max_length=80)
    subtitle_font_size: int = Field(default=28, ge=12, le=72)
    subtitle_color: str = Field(default="#FFFFFF", pattern=r"^#[0-9A-Fa-f]{6}$")
    subtitle_position: SubtitlePosition = "bottom"
    show_overlays: bool = True
    sync_to_audio: bool = True
    voice_volume: float = Field(default=1.0, ge=0.0, le=2.0)
    music_volume: float = Field(default=0.2, ge=0.0, le=1.0)
    background_music_asset_id: str | None = Field(default=None, max_length=36)
    intro_text: str | None = Field(default=None, max_length=160)
    outro_text: str | None = Field(default=None, max_length=160)
    intro_duration_seconds: float = Field(default=2.5, ge=1.0, le=6.0)
    outro_duration_seconds: float = Field(default=2.5, ge=1.0, le=6.0)
    force_regenerate: bool = False


class VideoRenderItem(BaseModel):
    id: str
    workspace_id: str
    script_id: str
    status: str
    progress: int
    preset: str
    width: int
    height: int
    fps: int
    bitrate: str
    output_path: str | None = None
    output_url: str | None = None
    mime_type: str | None = None
    file_size_bytes: int | None = None
    duration_seconds: int | None = None
    settings: dict[str, Any] = Field(default_factory=dict)
    error_code: str | None = None
    error_message: str | None = None
    idempotency_key: str | None = None
    celery_task_id: str | None = None
    attempt: int = 1
    retry_of_id: str | None = None
    render_duration_ms: int = 0
    agent_run_id: str | None = None
    started_at: str | None = None
    completed_at: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
