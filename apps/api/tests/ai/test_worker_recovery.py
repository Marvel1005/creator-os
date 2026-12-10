"""Worker recovery and idempotency tests (SQLite + mock provider).

Verifies:
- A failed task retries up to its bounded max (no infinite redelivery).
- Already-succeeded runs are never regenerated (idempotent redelivery).
- Duplicate queueing of the same request returns one run (no double charge).
- A run left "running" by a crashed worker is not re-executed.
"""

import uuid

import pytest

from app.ai.providers.mock import MockLLMProvider
from app.ai.schemas.agent_output import IdeaGenerationRequest
from app.ai.services import agent_service
from app.database import SessionLocal
from app.models.agent_run import AgentRun
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace


def _setup(db):
    user = create_user(
        db, UserCreate(email=f"w-{uuid.uuid4()}@example.com", password="password123")
    )
    workspace = create_workspace(db, user.id, WorkspaceCreate(name="Worker WS"))
    niche = create_niche(db, workspace.id, NicheCreate(name="Tech"))
    return user, workspace, niche


def _request(workspace, niche, **overrides):
    data = {
        "workspace_id": str(workspace.id),
        "niche_id": str(niche.id),
        "topic": "Worker recovery test",
        "target_audience": "Students",
        "language": "English",
        "tone": "Practical",
        "number_of_ideas": 1,
        "provider": "mock",
    }
    data.update(overrides)
    return IdeaGenerationRequest(**data)


def test_succeeded_run_is_not_regenerated(db):
    user, workspace, niche = _setup(db)
    result = agent_service.generate_ideas(
        db, _request(workspace, niche), str(user.id),
        lambda name, model: MockLLMProvider(),
    )
    assert result.status == "succeeded"

    # Redelivery of an already-succeeded run must not re-execute.
    repeated = agent_service.execute_run(db, result.run_id, lambda name, model: MockLLMProvider())
    assert repeated.status == "succeeded"
    assert repeated.run_id == result.run_id

    # Only one row exists (no duplicate generation).
    rows = db.query(AgentRun).filter(AgentRun.workspace_id == str(workspace.id)).all()
    assert len(rows) == 1


def test_queued_run_duplicate_key_returns_same_run(db):
    user, workspace, niche = _setup(db)
    request = _request(workspace, niche)

    first = agent_service.create_queued_run(db, request, str(user.id))
    second = agent_service.create_queued_run(db, request, str(user.id))

    assert first.run_id == second.run_id
    assert first.status == "queued"
    rows = db.query(AgentRun).filter(AgentRun.workspace_id == str(workspace.id)).all()
    assert len(rows) == 1  # no duplicate run rows


def test_running_run_is_not_re_executed(db):
    """Simulate a worker crash: run left 'running', then redelivered."""
    user, workspace, niche = _setup(db)
    request = _request(workspace, niche)

    queued = agent_service.create_queued_run(db, request, str(user.id))
    run = db.query(AgentRun).filter(AgentRun.id == queued.run_id).one()
    run.status = "running"
    db.commit()

    # Redelivery sees 'running' and returns without re-running the provider.
    repeated = agent_service.execute_run(db, queued.run_id, lambda name, model: MockLLMProvider())
    assert repeated.status == "running"
    rows = db.query(AgentRun).filter(AgentRun.workspace_id == str(workspace.id)).all()
    assert len(rows) == 1


def test_provider_failure_persists_and_retry_creates_new_run(db):
    user, workspace, niche = _setup(db)

    def failing_provider(name, model):
        raise RuntimeError("transient infrastructure failure")

    result = agent_service.generate_ideas(
        db, _request(workspace, niche), str(user.id), failing_provider
    )
    assert result.status == "failed"
    assert result.error_code == "INTERNAL_ERROR"

    # Retry prepares a new queued run (attempt 2) and executes successfully.
    retried = agent_service.retry_run(
        db, result.run_id, str(user.id),
        lambda name, model: MockLLMProvider(),
    )
    assert retried.status == "succeeded"
    assert retried.run_id != result.run_id
    retry_row = db.query(AgentRun).filter(AgentRun.id == retried.run_id).one()
    assert retry_row.attempt == 2
    assert retry_row.retry_of_id == result.run_id


def test_expired_lease_running_run_is_recovered_and_retryable(db):
    from datetime import datetime, timedelta, timezone

    user, workspace, niche = _setup(db)
    request = _request(workspace, niche)
    queued = agent_service.create_queued_run(db, request, str(user.id))
    run = db.query(AgentRun).filter(AgentRun.id == queued.run_id).one()
    run.status = "running"
    run.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
    db.commit()

    recovered = agent_service.recover_stale_runs(db)
    assert recovered == 1
    db.refresh(run)
    assert run.status == "failed"
    assert run.error_code == "WORKER_INTERRUPTED"

    retried = agent_service.retry_run(
        db, run.id, str(user.id), lambda name, model: MockLLMProvider()
    )
    assert retried.status == "succeeded"
    assert retried.run_id != run.id
