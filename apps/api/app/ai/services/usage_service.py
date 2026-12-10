from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.schemas.base import ProviderResponse
from app.models.provider_usage import ProviderUsage


def record_usage(
    db: Session,
    *,
    agent_run_id: str,
    response: ProviderResponse,
    status: str = "succeeded",
) -> ProviderUsage:
    usage = ProviderUsage(
        provider=response.provider,
        model=response.model,
        request_id=response.request_id,
        agent_run_id=agent_run_id,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        total_tokens=response.total_tokens,
        estimated_cost=response.estimated_cost if response.estimated_cost is not None else 0,
        actual_cost=response.actual_cost,
        duration_ms=response.duration_ms,
        status=status,
    )
    db.add(usage)
    db.commit()
    db.refresh(usage)
    return usage


def monthly_spend(db: Session, provider: str | None = None) -> float:
    query = db.query(
        func.coalesce(func.sum(ProviderUsage.actual_cost), 0),
        func.coalesce(func.sum(ProviderUsage.estimated_cost), 0),
    )
    if provider is not None:
        query = query.filter(ProviderUsage.provider == provider)
    actual, estimated = query.one()
    return float(actual or 0) if (actual or 0) else float(estimated or 0)
