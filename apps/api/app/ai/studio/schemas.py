"""Pydantic schemas for Content Studio requests, structured outputs, and responses."""

from typing import Any, Literal

from pydantic import BaseModel, Field

PlatformType = Literal["youtube_long", "youtube_shorts", "instagram_reels"]
HookCategory = Literal[
    "curiosity",
    "contrarian",
    "problem_focused",
    "story_driven",
    "surprising_fact",
    "question",
    "direct_benefit",
]
SectionType = Literal[
    "hook",
    "introduction",
    "main_content",
    "supporting_explanation",
    "examples_or_stories",
    "conclusion",
    "cta",
]
RegenAction = Literal[
    "regenerate",
    "change_tone",
    "shorten",
    "expand",
    "improve_transition",
    "rewrite_cta",
]
EditSource = Literal["ai", "manual", "mixed", "restored"]


class StudioContentConfig(BaseModel):
    research_report_id: str = Field(min_length=1, max_length=36)
    platform: PlatformType
    content_format: str = Field(min_length=2, max_length=60)
    target_audience: str = Field(min_length=2, max_length=300)
    target_duration_seconds: int = Field(ge=15, le=3600)
    tone: str = Field(min_length=2, max_length=100)
    language: str = Field(min_length=2, max_length=50, default="English")
    content_objective: str = Field(min_length=2, max_length=300)
    cta_preference: str | None = Field(default=None, max_length=300)
    custom_instructions: str | None = Field(default=None, max_length=2000)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


# --- LLM Structured Outputs ---


class StrategyDraftOutput(BaseModel):
    primary_angle: str = Field(min_length=5, max_length=1000)
    target_audience: str = Field(min_length=2, max_length=300)
    audience_problem: str = Field(min_length=5, max_length=1000)
    core_message: str = Field(min_length=5, max_length=1000)
    narrative_direction: str = Field(min_length=10, max_length=2000)
    differentiation: str = Field(min_length=5, max_length=1500)
    proposed_hook: str = Field(min_length=5, max_length=500)
    intended_outcome: str = Field(min_length=5, max_length=1000)
    suggested_cta: str = Field(min_length=3, max_length=500)


class HookOption(BaseModel):
    hook_id: str = Field(min_length=2, max_length=64)
    hook_text: str = Field(min_length=5, max_length=500)
    hook_type: HookCategory
    intended_audience_reaction: str = Field(min_length=3, max_length=400)
    topic_fit_reason: str = Field(min_length=5, max_length=600)
    platform_suitability: str = Field(min_length=3, max_length=400)


class HookListOutput(BaseModel):
    hooks: list[HookOption] = Field(min_length=1, max_length=8)


class SingleHookOutput(BaseModel):
    hook: HookOption


class ScriptSectionOutput(BaseModel):
    section_id: str = Field(min_length=2, max_length=64)
    section_type: SectionType
    heading: str = Field(min_length=2, max_length=200)
    narration_text: str = Field(min_length=5, max_length=8000)
    estimated_duration_seconds: int = Field(ge=3, le=1800)
    visual_direction: str = Field(min_length=3, max_length=1000)
    on_screen_text: str | None = Field(default=None, max_length=500)
    transition_instructions: str | None = Field(default=None, max_length=400)
    claim_ids: list[str] = Field(default_factory=list, max_length=20)
    source_ids: list[str] = Field(default_factory=list, max_length=20)
    editing_notes: str | None = Field(default=None, max_length=1000)


class ScriptQualityAssessment(BaseModel):
    hook_strength_explanation: str = Field(min_length=5, max_length=1000)
    narrative_clarity_assessment: str = Field(min_length=5, max_length=1000)
    research_coverage_summary: str = Field(min_length=5, max_length=1500)
    unsupported_claim_warnings: list[str] = Field(default_factory=list, max_length=20)
    missing_evidence_warnings: list[str] = Field(default_factory=list, max_length=20)


class ScriptGenerationOutput(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    sections: list[ScriptSectionOutput] = Field(min_length=1, max_length=20)
    quality_assessment: ScriptQualityAssessment


class SectionRewriteOutput(BaseModel):
    section: ScriptSectionOutput


class StoryboardSceneOutput(BaseModel):
    scene_number: int = Field(ge=1, le=100)
    section_id: str = Field(min_length=2, max_length=64)
    scene_purpose: str = Field(min_length=3, max_length=500)
    narration_excerpt: str = Field(min_length=3, max_length=2000)
    visual_concept: str = Field(min_length=5, max_length=1500)
    shot_type: str = Field(min_length=2, max_length=100)
    camera_movement: str = Field(min_length=2, max_length=100)
    on_screen_text: str | None = Field(default=None, max_length=500)
    transition: str | None = Field(default=None, max_length=200)
    estimated_duration_seconds: int = Field(ge=2, le=600)
    stock_keywords: list[str] = Field(default_factory=list, max_length=10)
    image_prompt: str | None = Field(default=None, max_length=1000)


class StoryboardOutput(BaseModel):
    scenes: list[StoryboardSceneOutput] = Field(min_length=1, max_length=40)


class SingleSceneOutput(BaseModel):
    scene: StoryboardSceneOutput


class PlatformMetadataOutput(BaseModel):
    title_options: list[str] = Field(min_length=1, max_length=6)
    description: str = Field(min_length=5, max_length=5000)
    opening_summary: str | None = Field(default=None, max_length=1000)
    captions: list[str] = Field(default_factory=list, max_length=5)
    hashtags: list[str] = Field(default_factory=list, max_length=15)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    cta_text: str | None = Field(default=None, max_length=500)
    pinned_comment: str | None = Field(default=None, max_length=1000)


# --- API Request Models ---


class GenerateHooksRequest(BaseModel):
    count: int = Field(default=5, ge=3, le=7)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class RegenerateHookRequest(BaseModel):
    hook_id: str = Field(min_length=1, max_length=64)
    instruction: str | None = Field(default=None, max_length=500)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class SelectHookRequest(BaseModel):
    hook_id: str = Field(min_length=1, max_length=64)


class CreateScriptRequest(BaseModel):
    research_report_id: str = Field(min_length=1, max_length=36)
    strategy_id: str | None = Field(default=None, max_length=36)
    platform: PlatformType | None = None
    content_format: str | None = Field(default=None, max_length=60)
    target_audience: str | None = Field(default=None, max_length=300)
    target_duration_seconds: int | None = Field(default=None, ge=15, le=3600)
    tone: str | None = Field(default=None, max_length=100)
    language: str | None = Field(default=None, max_length=50)
    content_objective: str | None = Field(default=None, max_length=300)
    cta_preference: str | None = Field(default=None, max_length=300)
    custom_instructions: str | None = Field(default=None, max_length=2000)
    chosen_hook_id: str | None = Field(default=None, max_length=64)
    chosen_hook_text: str | None = Field(default=None, max_length=500)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class ScriptUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=300)
    target_audience: str | None = Field(default=None, min_length=2, max_length=300)
    tone: str | None = Field(default=None, min_length=2, max_length=100)
    language: str | None = Field(default=None, min_length=2, max_length=50)
    content_objective: str | None = Field(default=None, min_length=2, max_length=300)
    sections: list[dict[str, Any]] | None = None
    section_order: list[str] | None = None
    expected_revision: int | None = Field(default=None, ge=1)


class SectionEditRequest(BaseModel):
    heading: str | None = Field(default=None, min_length=2, max_length=200)
    narration_text: str | None = Field(default=None, min_length=3, max_length=8000)
    estimated_duration_seconds: int | None = Field(default=None, ge=3, le=1800)
    visual_direction: str | None = Field(default=None, min_length=3, max_length=1000)
    on_screen_text: str | None = Field(default=None, max_length=500)
    transition_instructions: str | None = Field(default=None, max_length=400)
    claim_ids: list[str] | None = None
    source_ids: list[str] | None = None
    editing_notes: str | None = Field(default=None, max_length=1000)
    expected_revision: int | None = Field(default=None, ge=1)


class SectionRegenerateRequest(BaseModel):
    action: RegenAction = "regenerate"
    tone: str | None = Field(default=None, max_length=100)
    instructions: str | None = Field(default=None, max_length=1000)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)
    expected_revision: int | None = Field(default=None, ge=1)


class GenerateStoryboardRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class StoryboardSceneEditRequest(BaseModel):
    scene_purpose: str | None = Field(default=None, min_length=3, max_length=500)
    narration_excerpt: str | None = Field(default=None, min_length=3, max_length=2000)
    visual_concept: str | None = Field(default=None, min_length=3, max_length=1500)
    shot_type: str | None = Field(default=None, min_length=2, max_length=100)
    camera_movement: str | None = Field(default=None, min_length=2, max_length=100)
    on_screen_text: str | None = Field(default=None, max_length=500)
    transition: str | None = Field(default=None, max_length=200)
    estimated_duration_seconds: int | None = Field(default=None, ge=2, le=600)
    stock_keywords: list[str] | None = None
    image_prompt: str | None = Field(default=None, max_length=1000)


class StoryboardReorderRequest(BaseModel):
    scene_ids: list[str] = Field(min_length=1, max_length=100)


class RegenerateSceneRequest(BaseModel):
    instructions: str | None = Field(default=None, max_length=1000)
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class GenerateMetadataRequest(BaseModel):
    provider: str | None = Field(default=None, max_length=30)
    model: str | None = Field(default=None, max_length=120)


class MetadataEditRequest(BaseModel):
    title_options: list[str] | None = None
    description: str | None = Field(default=None, max_length=5000)
    opening_summary: str | None = Field(default=None, max_length=1000)
    captions: list[str] | None = None
    chapters: list[dict[str, Any]] | None = None
    hashtags: list[str] | None = None
    keywords: list[str] | None = None
    cta_text: str | None = Field(default=None, max_length=500)
    pinned_comment: str | None = Field(default=None, max_length=1000)


class SaveVersionRequest(BaseModel):
    change_summary: str | None = Field(default=None, max_length=500)
    expected_revision: int | None = Field(default=None, ge=1)
