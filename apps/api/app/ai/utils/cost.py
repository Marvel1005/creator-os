import math
from dataclasses import dataclass

from app.config import settings


@dataclass(frozen=True)
class PricingEntry:
    input_per_mtok: float
    output_per_mtok: float
    source_url: str
    verified_at: str


# Prices below are configurable defaults verified against official documentation
# on 2026-12-10: https://ai.google.dev/gemini-api/docs/pricing
# They are estimates, never a guarantee of actual provider billing.
_REGISTRY: dict[tuple[str, str], PricingEntry] = {
    ("ollama", "*"): PricingEntry(0.0, 0.0, "local inference (no external API charge)", "2026-12-10"),
    ("mock", "*"): PricingEntry(0.0, 0.0, "test-only provider", "2026-12-10"),
    ("groq", "*"): PricingEntry(0.0, 0.0, "Groq free developer tier", "2026-12-10"),
    ("cerebras", "*"): PricingEntry(0.0, 0.0, "Cerebras free developer tier", "2026-12-10"),
    ("openai_compat", "*"): PricingEntry(0.0, 0.0, "configured free/local OpenAI-compatible endpoint", "2026-12-10"),
    ("gemini", "gemini-4-hydrogen"): PricingEntry(
        1.5, 7.5, "https://ai.google.dev/gemini-api/docs/pricing", "2026-12-10"
    ),
    ("gemini", "gemini-3.8-flash"): PricingEntry(
        0.75, 3.75, "https://ai.google.dev/gemini-api/docs/pricing", "2026-12-10"
    ),
    ("gemini", "gemini-3.5-flash-lite"): PricingEntry(
        0.3, 2.5, "https://ai.google.dev/gemini-api/docs/pricing", "2026-12-10"
    ),
    ("gemini", "gemini-2.5-flash"): PricingEntry(
        0.3, 2.5, "https://ai.google.dev/gemini-api/docs/pricing", "2026-12-10"
    ),
    ("gemini", "gemini-2.5-flash-lite"): PricingEntry(
        0.1, 0.4, "https://ai.google.dev/gemini-api/docs/pricing", "2026-12-10"
    ),
}


def get_pricing(provider: str, model: str, cfg=settings) -> PricingEntry | None:
    """Return configured pricing, or None when pricing is unknown (never free)."""
    if provider == "openrouter" and model.endswith(":free"):
        return PricingEntry(0.0, 0.0, "OpenRouter :free model tier", "2026-12-10")
    if provider == "gemini" and model == cfg.gemini_model:
        return PricingEntry(
            cfg.gemini_input_price_per_mtok,
            cfg.gemini_output_price_per_mtok,
            cfg.pricing_source_url,
            cfg.pricing_verified_at,
        )
    return _REGISTRY.get((provider, model)) or _REGISTRY.get((provider, "*"))


def estimate_cost(
    provider: str,
    model: str,
    input_chars: int,
    estimated_output_tokens: int = 500,
    cfg=settings,
) -> float | None:
    entry = get_pricing(provider, model, cfg)
    if entry is None:
        return None
    estimated_input_tokens = math.ceil(max(input_chars, 0) / 4)
    return (
        estimated_input_tokens / 1_000_000 * entry.input_per_mtok
        + estimated_output_tokens / 1_000_000 * entry.output_per_mtok
    )


def actual_cost(
    provider: str,
    model: str,
    input_tokens: int | None,
    output_tokens: int | None,
    cfg=settings,
) -> float | None:
    entry = get_pricing(provider, model, cfg)
    if entry is None or input_tokens is None or output_tokens is None:
        return None
    return (
        input_tokens / 1_000_000 * entry.input_per_mtok
        + output_tokens / 1_000_000 * entry.output_per_mtok
    )
