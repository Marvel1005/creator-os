from app.ai.exceptions import (
    AIError,
    BudgetExceededError,
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.providers.base import BaseLLMProvider
from app.ai.schemas.base import Message, ModelConfig, ProviderResponse
from app.ai.services.usage_service import monthly_spend, record_usage
from app.ai.utils.retry import run_with_retry
from app.config import settings
from app.models.provider_usage import ProviderUsage
from sqlalchemy.orm import Session


def check_budget(
    db: Session,
    provider: BaseLLMProvider,
    estimated_cost: float | None,
    cfg=settings,
    workspace_id: str | None = None,
) -> None:
    """Block paid requests without explicit authorization or known cost."""
    if not provider.capabilities.paid:
        return
    if not cfg.allow_paid_providers:
        raise BudgetExceededError("Paid providers are disabled; no budget authorization configured")
    if cfg.monthly_budget <= 0:
        raise BudgetExceededError("Monthly budget is zero; paid requests are blocked")
    if estimated_cost is None:
        raise BudgetExceededError("Pricing unknown; cannot authorize a paid request")
    if cfg.max_cost_per_run > 0 and estimated_cost > cfg.max_cost_per_run:
        raise BudgetExceededError("Estimated cost exceeds the per-run limit")
    remaining = cfg.monthly_budget - monthly_spend(db, provider.name, workspace_id=workspace_id)
    if estimated_cost > remaining:
        raise BudgetExceededError("Estimated cost exceeds remaining monthly budget")


def generate(
    db: Session,
    provider: BaseLLMProvider,
    messages: list[Message],
    config: ModelConfig,
    *,
    run_id: str,
    estimated_cost: float | None,
    cfg=settings,
    workspace_id: str | None = None,
) -> ProviderResponse:
    check_budget(db, provider, estimated_cost, cfg, workspace_id=workspace_id)
    retryable = (ProviderError, ProviderTimeoutError, ProviderUnavailableError)
    try:
        response = run_with_retry(
            lambda: provider.generate(messages, config),
            attempts=max(1, cfg.llm_provider_retries + 1),
            retryable=retryable,
        )
    except AIError as exc:
        failed_usage = ProviderUsage(
            provider=provider.name,
            model=provider.model,
            agent_run_id=run_id,
            estimated_cost=0,
            duration_ms=0,
            status="failed",
        )
        db.add(failed_usage)
        db.commit()
        raise
    record_usage(db, agent_run_id=run_id, response=response)
    return response
