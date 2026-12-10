from fastapi import APIRouter, Depends

from app.ai.providers.factory import get_provider_factory
from app.ai.schemas.agent_output import AgentResult, IdeaGenerationRequest
from app.ai.services import agent_service
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.errors import NotFoundError
from app.models.user import Workspace
from app.repositories import agent_run_repository as runs
from sqlalchemy.orm import Session

router = APIRouter(prefix="/agents")


def _owned_workspace_ids(db: Session, user_id: str) -> list[str]:
    return [
        str(w.id)
        for w in db.query(Workspace).filter(Workspace.owner_id == user_id).all()
    ]


@router.post("/ideas/generate", response_model=AgentResult)
def generate_ideas(
    payload: IdeaGenerationRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> AgentResult:
    return agent_service.generate_ideas(db, payload, str(user.id), provider_factory)


@router.get("/runs", response_model=list[dict])
def list_runs(
    workspace_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    owned = _owned_workspace_ids(db, str(user.id))
    if workspace_id is not None and workspace_id not in owned:
        raise NotFoundError("WORKSPACE_NOT_FOUND", "Workspace not found")
    allowed = [workspace_id] if workspace_id else owned
    result = runs.list_runs(db, allowed, limit=min(max(limit, 1), 100), offset=max(offset, 0))
    return [
        {
            "id": r.id,
            "workspace_id": r.workspace_id,
            "niche_id": r.niche_id,
            "agent_name": r.agent_name,
            "status": r.status,
            "provider": r.provider,
            "model": r.model,
            "error_code": r.error_code,
            "estimated_cost": float(r.estimated_cost or 0),
            "duration_ms": r.duration_ms,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "attempt": r.attempt,
        }
        for r in result
    ]


def _owned_run(db: Session, run_id: str, user_id: str):
    run = runs.get_run(db, run_id)
    if run is None:
        raise NotFoundError("AGENT_RUN_NOT_FOUND", "Agent run not found")
    if run.workspace_id not in _owned_workspace_ids(db, user_id):
        raise NotFoundError("AGENT_RUN_NOT_FOUND", "Agent run not found")
    return run


@router.get("/runs/{run_id}", response_model=dict)
def get_run(
    run_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    run = _owned_run(db, run_id, str(user.id))
    return {
        "id": run.id,
        "workspace_id": run.workspace_id,
        "niche_id": run.niche_id,
        "agent_name": run.agent_name,
        "status": run.status,
        "provider": run.provider,
        "model": run.model,
        "input_payload": run.input_payload,
        "output_payload": run.output_payload,
        "error_code": run.error_code,
        "error_message": run.error_message,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "total_tokens": run.total_tokens,
        "estimated_cost": float(run.estimated_cost or 0),
        "actual_cost": float(run.actual_cost) if run.actual_cost is not None else None,
        "duration_ms": run.duration_ms,
        "started_at": run.started_at.isoformat() if run.started_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None,
        "attempt": run.attempt,
        "retry_of_id": run.retry_of_id,
    }


@router.post("/runs/{run_id}/retry", response_model=AgentResult)
def retry_run(
    run_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> AgentResult:
    return agent_service.retry_run(db, run_id, str(user.id), provider_factory)
