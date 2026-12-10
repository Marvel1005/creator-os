import pytest

from app.ai.exceptions import BudgetExceededError
from app.ai.providers.mock import MockLLMProvider
from app.ai.services import llm_service
from app.ai.utils.cost import actual_cost, estimate_cost, get_pricing
from app.config import settings


def test_local_provider_cost_is_zero():
    assert estimate_cost("ollama", "llama3.2", 1000, cfg=settings) == 0.0
    provider = MockLLMProvider()
    assert provider.cost_for_tokens(100, 50) == 0.0
    assert actual_cost("ollama", "llama3.2", 100, 50, cfg=settings) == 0.0


def test_gemini_estimated_cost_uses_configurable_pricing():
    cfg = settings.model_copy(
        update={
            "gemini_model": "test-model",
            "gemini_input_price_per_mtok": 1.0,
            "gemini_output_price_per_mtok": 2.0,
            "pricing_verified_at": "2026-12-10",
        }
    )
    entry = get_pricing("gemini", "test-model", cfg)
    assert entry is not None and entry.input_per_mtok == 1.0
    # 1e6 input chars ~= 250k tokens -> $0.25; 1e6 output tokens -> $2.0
    value = estimate_cost("gemini", "test-model", 1_000_000, 1_000_000, cfg=cfg)
    assert value is not None and round(value, 4) == 2.25
    assert actual_cost("gemini", "test-model", 1_000_000, 1_000_000, cfg=cfg) == 3.0


def test_missing_pricing_is_unknown_not_free():
    assert get_pricing("gemini", "unlisted-model-xyz", settings) is None
    assert estimate_cost("gemini", "unlisted-model-xyz", 100, cfg=settings) is None


def test_zero_budget_blocks_paid_provider(db):
    provider = MockLLMProvider()
    provider.capabilities.paid = True
    with pytest.raises(BudgetExceededError):
        llm_service.check_budget(db, provider, 0.01, settings)


def test_paid_provider_requires_explicit_enablement(db):
    provider = MockLLMProvider()
    provider.capabilities.paid = True
    cfg = settings.model_copy(update={"allow_paid_providers": True, "monthly_budget": 10.0})
    with pytest.raises(BudgetExceededError):
        llm_service.check_budget(db, provider, None, cfg)


def test_budget_limit_exceeded(db):
    provider = MockLLMProvider()
    provider.capabilities.paid = True
    cfg = settings.model_copy(update={"allow_paid_providers": True, "monthly_budget": 0.01})
    with pytest.raises(BudgetExceededError):
        llm_service.check_budget(db, provider, 1.0, cfg)


def test_local_provider_bypasses_budget_gate(db):
    provider = MockLLMProvider()
    llm_service.check_budget(db, provider, 0.0, settings)
