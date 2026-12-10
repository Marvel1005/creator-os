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


def test_monthly_spend_scopes_to_current_month_workspace_and_mixed_costs(db):
    from datetime import datetime, timedelta, timezone
    import uuid
    from app.ai.services.usage_service import monthly_spend
    from app.models.agent_run import AgentRun
    from app.models.provider_usage import ProviderUsage
    from app.schemas.auth import UserCreate
    from app.schemas.workspace import WorkspaceCreate
    from app.services.auth_service import create_user
    from app.services.workspace_service import create_workspace

    user = create_user(db, UserCreate(email=f"cost-{uuid.uuid4()}@example.com", password="password123"))
    ws1 = create_workspace(db, user.id, WorkspaceCreate(name="WS1"))
    ws2 = create_workspace(db, user.id, WorkspaceCreate(name="WS2"))

    run1 = AgentRun(workspace_id=ws1.id, agent_name="idea_generation", provider="gemini", model="m", status="succeeded", input_payload={})
    run2 = AgentRun(workspace_id=ws2.id, agent_name="idea_generation", provider="gemini", model="m", status="succeeded", input_payload={})
    db.add_all([run1, run2])
    db.commit()

    now = datetime.now(timezone.utc)
    last_month = now.replace(day=1) - timedelta(days=2)

    db.add_all([
        # Current month ws1: one actual_cost, one estimated_cost-only -> must sum BOTH (0.25 + 0.50 = 0.75)
        ProviderUsage(provider="gemini", model="m", agent_run_id=run1.id, actual_cost=0.25, estimated_cost=0.10, timestamp=now),
        ProviderUsage(provider="gemini", model="m", agent_run_id=run1.id, actual_cost=None, estimated_cost=0.50, timestamp=now),
        # Last month ws1: must be excluded
        ProviderUsage(provider="gemini", model="m", agent_run_id=run1.id, actual_cost=9.00, estimated_cost=9.00, timestamp=last_month),
        # Current month ws2: must be excluded when filtering by ws1
        ProviderUsage(provider="gemini", model="m", agent_run_id=run2.id, actual_cost=2.00, estimated_cost=2.00, timestamp=now),
    ])
    db.commit()

    assert round(monthly_spend(db, "gemini", workspace_id=ws1.id), 4) == 0.75
    assert round(monthly_spend(db, "gemini", workspace_id=ws2.id), 4) == 2.00
