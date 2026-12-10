import uuid

import pytest

from app.ai.exceptions import InvalidInputError, ProviderUnavailableError
from app.ai.providers.mock import MockLLMProvider
from app.ai.schemas.agent_output import IdeaGenerationRequest
from app.ai.schemas.content_idea import IdeaGenerationResult
from app.ai.services import agent_service
from app.models.agent_run import AgentRun
from app.models.provider_usage import ProviderUsage
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace


def _setup(db):
    user = create_user(
        db, UserCreate(email=f"user-{uuid.uuid4()}@example.com", password="password123")
    )
    workspace = create_workspace(db, user.id, WorkspaceCreate(name="Workspace"))
    niche = create_niche(db, workspace.id, NicheCreate(name="Technology"))
    return user, workspace, niche


def _request(workspace, niche, **overrides) -> IdeaGenerationRequest:
    data = {
        "workspace_id": str(workspace.id),
        "niche_id": str(niche.id),
        "topic": "AI tools for educators",
        "target_audience": "Teachers",
        "language": "English",
        "tone": "Practical",
        "number_of_ideas": 2,
    }
    data.update(overrides)
    return IdeaGenerationRequest(**data)


def test_successful_idea_generation_persists_run_and_usage(db):
    user, workspace, niche = _setup(db)
    result = agent_service.generate_ideas(
        db, _request(workspace, niche), str(user.id), lambda name, model: MockLLMProvider()
    )
    assert result.status == "succeeded"
    parsed = IdeaGenerationResult.model_validate(result.output)
    assert len(parsed.ideas) >= 1
    run = db.query(AgentRun).filter(AgentRun.id == result.run_id).one()
    assert run.status == "succeeded"
    assert run.input_tokens == 100 and run.output_tokens == 50
    usage = db.query(ProviderUsage).filter(ProviderUsage.agent_run_id == run.id).all()
    assert len(usage) == 1 and usage[0].provider == "mock"


def test_invalid_structured_output_is_bounded_and_persisted(db):
    user, workspace, niche = _setup(db)
    result = agent_service.generate_ideas(
        db,
        _request(workspace, niche),
        str(user.id),
        lambda name, model: MockLLMProvider(malformed=True),
    )
    assert result.status == "failed"
    assert result.error_code == "STRUCTURED_OUTPUT_ERROR"
    run = db.query(AgentRun).filter(AgentRun.id == result.run_id).one()
    assert run.status == "failed" and run.output_payload is None


def test_missing_niche_and_invalid_workspace(db):
    user, workspace, niche = _setup(db)
    with pytest.raises(InvalidInputError):
        agent_service.generate_ideas(
            db,
            _request(workspace, niche, niche_id=str(uuid.uuid4())),
            str(user.id),
            lambda name, model: MockLLMProvider(),
        )
    with pytest.raises(InvalidInputError):
        agent_service.generate_ideas(
            db,
            _request(workspace, niche, workspace_id=str(uuid.uuid4())),
            str(user.id),
            lambda name, model: MockLLMProvider(),
        )


def test_provider_failure_is_persisted(db):
    user, workspace, niche = _setup(db)

    def unavailable(name, model):
        raise ProviderUnavailableError("Provider is offline")

    result = agent_service.generate_ideas(db, _request(workspace, niche), str(user.id), unavailable)
    assert result.status == "failed" and result.error_code == "PROVIDER_UNAVAILABLE"
    assert db.query(AgentRun).filter(AgentRun.id == result.run_id).one().status == "failed"


def test_retry_of_failed_run_is_bounded_and_successful(db):
    user, workspace, niche = _setup(db)
    failed = agent_service.generate_ideas(
        db,
        _request(workspace, niche),
        str(user.id),
        lambda name, model: MockLLMProvider(malformed=True),
    )
    assert failed.status == "failed"
    retried = agent_service.retry_run(
        db, failed.run_id, str(user.id), lambda name, model: MockLLMProvider()
    )
    assert retried.status == "succeeded"
    retry_row = db.query(AgentRun).filter(AgentRun.id == retried.run_id).one()
    assert retry_row.attempt == 2 and retry_row.retry_of_id == failed.run_id
    with pytest.raises(InvalidInputError):
        agent_service.retry_run(
            db, retried.run_id, str(user.id), lambda name, model: MockLLMProvider()
        )
