from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models.agent_run import AgentRun


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def create_run(
    db: Session,
    *,
    workspace_id: str,
    niche_id: str | None,
    agent_name: str,
    provider: str,
    model: str,
    input_payload: dict,
    attempt: int = 1,
    retry_of_id: str | None = None,
    status: str = "running",
    idempotency_key: str | None = None,
    celery_task_id: str | None = None,
) -> AgentRun:
    run = AgentRun(
        workspace_id=workspace_id,
        niche_id=niche_id,
        agent_name=agent_name,
        provider=provider,
        model=model,
        status=status,
        input_payload=input_payload,
        attempt=attempt,
        retry_of_id=retry_of_id,
        idempotency_key=idempotency_key,
        celery_task_id=celery_task_id,
        started_at=datetime.now(timezone.utc),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def get_run(db: Session, run_id: str) -> AgentRun | None:
    return db.query(AgentRun).filter(AgentRun.id == run_id).first()


def get_recent_by_idempotency_key(
    db: Session, workspace_id: str, key: str, since
) -> AgentRun | None:
    return (
        db.query(AgentRun)
        .filter(
            AgentRun.workspace_id == workspace_id,
            AgentRun.idempotency_key == key,
            AgentRun.created_at >= since,
            AgentRun.status.in_(["queued", "running", "succeeded"]),
        )
        .order_by(AgentRun.created_at.desc())
        .first()
    )


def list_runs(
    db: Session, workspace_ids: list[str], limit: int = 50, offset: int = 0
) -> list[AgentRun]:
    if not workspace_ids:
        return []
    return (
        db.query(AgentRun)
        .filter(AgentRun.workspace_id.in_(workspace_ids))
        .order_by(AgentRun.created_at.desc())
        .limit(limit)
        .offset(offset)
        .all()
    )


def mark_running(db: Session, run: AgentRun, lease_seconds: int = 180) -> None:
    now = datetime.now(timezone.utc)
    run.status = "running"
    run.error_code = None
    run.error_message = None
    run.started_at = now
    run.completed_at = None
    run.lease_expires_at = now + timedelta(seconds=max(1, lease_seconds))
    db.commit()
    db.refresh(run)


def is_lease_expired(run: AgentRun, now: datetime | None = None) -> bool:
    lease = _as_utc(run.lease_expires_at)
    if lease is None:
        return False
    return lease <= (now or datetime.now(timezone.utc))


def recover_stale_runs(db: Session, now: datetime | None = None) -> int:
    """Mark crashed runs whose execution lease expired as failed so they can be retried."""
    current = now or datetime.now(timezone.utc)
    stale = (
        db.query(AgentRun)
        .filter(
            AgentRun.status == "running",
            AgentRun.lease_expires_at.isnot(None),
            AgentRun.lease_expires_at <= current,
        )
        .all()
    )
    for run in stale:
        run.status = "failed"
        run.error_code = "WORKER_INTERRUPTED"
        run.error_message = "Execution lease expired before completion"
        run.lease_expires_at = None
        run.completed_at = current
    if stale:
        db.commit()
    return len(stale)


def finish_success(
    db: Session,
    run: AgentRun,
    *,
    output: dict,
    usage: dict,
    duration_ms: int,
) -> AgentRun:
    run.status = "succeeded"
    run.output_payload = output
    run.input_tokens = usage.get("input_tokens")
    run.output_tokens = usage.get("output_tokens")
    run.total_tokens = usage.get("total_tokens")
    run.estimated_cost = usage.get("estimated_cost") if usage.get("estimated_cost") is not None else 0
    run.actual_cost = usage.get("actual_cost")
    run.duration_ms = duration_ms
    run.lease_expires_at = None
    run.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(run)
    return run


def finish_failure(
    db: Session,
    run: AgentRun,
    *,
    error_code: str,
    error_message: str,
    usage: dict | None = None,
    duration_ms: int = 0,
) -> AgentRun:
    run.status = "failed"
    run.error_code = error_code[:100]
    run.error_message = error_message[:1000]
    run.output_payload = None
    run.duration_ms = duration_ms
    run.lease_expires_at = None
    run.completed_at = datetime.now(timezone.utc)
    if usage:
        run.input_tokens = usage.get("input_tokens")
        run.output_tokens = usage.get("output_tokens")
        run.total_tokens = usage.get("total_tokens")
        run.estimated_cost = usage.get("estimated_cost") or 0
        run.actual_cost = usage.get("actual_cost")
    db.commit()
    db.refresh(run)
    return run
