"""Platform-specific content format rules and duration presets."""

from dataclasses import dataclass
from typing import Literal

PlatformKey = Literal["youtube_long", "youtube_shorts", "instagram_reels"]


FORMAT_LABELS: dict[str, str] = {
    "deep_dive_explainer": "Deep-dive explainer",
    "tutorial": "Step-by-step tutorial",
    "case_study": "Case study",
    "commentary": "Analytical commentary",
    "vertical_short": "Vertical short",
    "quick_fact": "Quick fact",
    "mini_breakdown": "Mini breakdown",
    "reel_story": "Reel story",
    "carousel_narration": "Carousel narration",
    "quick_breakdown": "Quick breakdown",
}


@dataclass(frozen=True)
class PlatformFormatRule:
    platform: PlatformKey
    label: str
    default_format: str
    supported_formats: tuple[str, ...]
    duration_presets_seconds: tuple[int, ...]
    min_duration_seconds: int
    max_duration_seconds: int
    min_sections: int
    expected_section_flow: tuple[str, ...]
    supports_chapters: bool
    pacing_guidance: str


PLATFORM_RULES: dict[str, PlatformFormatRule] = {
    "youtube_long": PlatformFormatRule(
        platform="youtube_long",
        label="YouTube Long-form",
        default_format="deep_dive_explainer",
        supported_formats=("deep_dive_explainer", "tutorial", "case_study", "commentary"),
        duration_presets_seconds=(300, 480, 720, 1200),
        min_duration_seconds=120,
        max_duration_seconds=3600,
        min_sections=3,
        expected_section_flow=(
            "hook",
            "introduction",
            "main_content",
            "supporting_explanation",
            "examples_or_stories",
            "conclusion",
            "cta",
        ),
        supports_chapters=True,
        pacing_guidance=(
            "Open with a clear hook in the first 15-30 seconds, frame the stakes in the "
            "introduction, develop structured chapters with evidence and concrete examples, "
            "and close with a grounded takeaway and CTA."
        ),
    ),
    "youtube_shorts": PlatformFormatRule(
        platform="youtube_shorts",
        label="YouTube Shorts",
        default_format="vertical_short",
        supported_formats=("vertical_short", "quick_fact", "mini_breakdown"),
        duration_presets_seconds=(30, 45, 60),
        min_duration_seconds=15,
        max_duration_seconds=60,
        min_sections=3,
        expected_section_flow=(
            "hook",
            "main_content",
            "cta",
        ),
        supports_chapters=False,
        pacing_guidance=(
            "Deliver the hook in the first 2-3 seconds, keep one tight core insight with "
            "fast visual cuts and concise on-screen text, and finish with a brief CTA."
        ),
    ),
    "instagram_reels": PlatformFormatRule(
        platform="instagram_reels",
        label="Instagram Reels",
        default_format="reel_story",
        supported_formats=("reel_story", "carousel_narration", "quick_breakdown"),
        duration_presets_seconds=(30, 45, 60, 90),
        min_duration_seconds=15,
        max_duration_seconds=90,
        min_sections=3,
        expected_section_flow=(
            "hook",
            "main_content",
            "examples_or_stories",
            "cta",
        ),
        supports_chapters=False,
        pacing_guidance=(
            "Lead with an immediate visual and spoken hook, pair tight conversational lines "
            "with save-worthy visual cues, and end with an engaging question or save/follow CTA."
        ),
    ),
}


def get_platform_rule(platform: str) -> PlatformFormatRule:
    rule = PLATFORM_RULES.get(platform)
    if rule is None:
        raise ValueError(f"Unsupported platform: {platform}")
    return rule


def clamp_duration_for_platform(platform: str, duration_seconds: int) -> int:
    rule = get_platform_rule(platform)
    return max(rule.min_duration_seconds, min(rule.max_duration_seconds, int(duration_seconds)))
