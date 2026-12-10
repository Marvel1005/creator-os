from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai.schemas.base import ProviderResponse
from app.models.agent_run import AgentRun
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


def monthly_spend(
    db: Session,
    provider: str | None = None,
    workspace_id: str | None = None,
) -> float:
    """Sum current-UTC-month spend per row (preferring actual_cost, falling back to estimated_cost)."""
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    per_row_cost = func.coalesce(ProviderUsage.actual_cost, ProviderUsage.estimated_cost, 0)
    query = db.query(func.coalesce(func.sum(per_row_cost), 0)).filter(
        ProviderUsage.timestamp >= month_start
    )
    if provider is not None:
        query = query.filter(ProviderUsage.provider == provider)
    if workspace_id is not None:
        query = query.join(AgentRun, AgentRun.id == ProviderUsage.agent_run_id).filter(
            AgentRun.workspace_id == workspace_id
        )
    total = query.scalar()
    return float(total or 0)


def daily_run_count(db: Session, workspace_id: str) -> int:
    """Count agent runs created in the current UTC day for a workspace."""
    day_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    count = (
        db.query(func.count(AgentRun.id))
        .filter(AgentRun.workspace_id == workspace_id, AgentRun.created_at >= day_start)
        .scalar()
    )
    return int(count or 0)
