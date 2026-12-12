"""Research service tests."""

import uuid
from datetime import datetime, timezone

import pytest

from app.ai.exceptions import InvalidInputError
from app.ai.providers.mock import MockLLMProvider
from app.ai.research.providers.mock import MockResearchProvider
from app.ai.research.schemas.agent_output import ResearchRequest
from app.ai.research.services import research_service
from app.models.discovery import (
    DiscoveredTopic,
    ResearchClaim,
    ResearchReport,
    ResearchSource,
)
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
    workspace = create_workspace(db, user.id, WorkspaceCreate(name="Research WS"))
    niche = create_niche(db, workspace.id, NicheCreate(name="Science"))
    topic = DiscoveredTopic(
        workspace_id=str(workspace.id),
        niche_id=str(niche.id),
        title="Test Topic",
        description="A test topic",
        content_angle="Science education",
        suggested_format="explainer",
        target_audience="Students",
        why_relevant="Educational value",
        research_status="pending",
        topic_status="saved",
        input_payload={"topic": "test"},
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return user, workspace, niche, topic


def _request(workspace, niche, topic, **overrides) -> ResearchRequest:
    data = {
        "workspace_id": str(workspace.id),
        "niche_id": str(niche.id),
        "topic_id": str(topic.id),
        "research_question": "What is the test topic about?",
        "max_sources": 5,
    }
    data.update(overrides)
    return ResearchRequest(**data)


def test_research_success_persists_report_and_sources(db):
    user, workspace, niche, topic = _setup(db)
    result = research_service.create_queued_report(
        db, _request(workspace, niche, topic), str(user.id)
    )
    assert result["status"] == "queued"
    executed = research_service.execute_report(
        db, result["id"], str(user.id),
        lambda name, model: MockLLMProvider(),
        research_provider_factory=lambda name=None: MockResearchProvider(),
    )
    assert executed["status"] == "succeeded"
    report = db.query(ResearchReport).filter(ResearchReport.id == result["id"]).one()
    assert report.status == "succeeded"
    assert report.output_payload is not None
    sources = db.query(ResearchSource).filter(
        ResearchSource.research_report_id == report.id
    ).all()
    assert len(sources) >= 1
    claims = db.query(ResearchClaim).filter(
        ResearchClaim.research_report_id == report.id
    ).all()
    assert len(claims) >= 0


def test_research_missing_topic_and_workspace(db):
    user, workspace, niche, topic = _setup(db)
    with pytest.raises(InvalidInputError):
        research_service.create_queued_report(
            db,
            _request(workspace, niche, topic, topic_id=str(uuid.uuid4())),
            str(user.id),
        )
    with pytest.raises(InvalidInputError):
        research_service.create_queued_report(
            db,
            _request(workspace, niche, topic, workspace_id=str(uuid.uuid4())),
            str(user.id),
        )


def test_research_idempotency(db):
    user, workspace, niche, topic = _setup(db)
    req = _request(workspace, niche, topic)
    first = research_service.create_queued_report(
        db, req, str(user.id)
    )
    second = research_service.create_queued_report(
        db, req, str(user.id)
    )
    assert first["id"] == second["id"]
    count = db.query(ResearchReport).filter(
        ResearchReport.workspace_id == str(workspace.id)
    ).count()
    assert count == 1


def test_research_retry_prepares_new_report(db):
    user, workspace, niche, topic = _setup(db)
    # Create a failed report manually
    report = ResearchReport(
        workspace_id=str(workspace.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        research_question="Test",
        provider="mock",
        model="mock-model",
        status="failed",
        error_code="PROVIDER_ERROR",
        error_message="Provider down",
        input_payload=_request(workspace, niche, topic).model_dump(),
        attempt=1,
        started_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    prepared = research_service.prepare_retry(
        db, report.id, str(user.id)
    )
    assert prepared["status"] == "queued"
    assert prepared["attempt"] == 2
    retry_row = db.query(ResearchReport).filter(ResearchReport.id == prepared["id"]).one()
    assert retry_row.retry_of_id == report.id


def test_research_retry_not_eligible_for_succeeded(db):
    user, workspace, niche, topic = _setup(db)
    result = research_service.create_queued_report(
        db, _request(workspace, niche, topic), str(user.id)
    )
    executed = research_service.execute_report(
        db, result["id"], str(user.id),
        lambda name, model: MockLLMProvider(),
        research_provider_factory=lambda name=None: MockResearchProvider(),
    )
    assert executed["status"] == "succeeded"
    with pytest.raises(InvalidInputError):
        research_service.prepare_retry(
            db, result["id"], str(user.id)
        )


def test_list_reports_ownership_isolation(db):
    user, workspace, niche, topic = _setup(db)
    other_user = create_user(
        db, UserCreate(email=f"other-{uuid.uuid4()}@example.com", password="password123")
    )
    other_workspace = create_workspace(
        db, other_user.id, WorkspaceCreate(name="Other WS")
    )
    research_service.create_queued_report(
        db, _request(workspace, niche, topic), str(user.id)
    )
    other_niche = create_niche(
        db, other_workspace.id, NicheCreate(name="Other Niche")
    )
    other_topic = DiscoveredTopic(
        workspace_id=str(other_workspace.id),
        niche_id=str(other_niche.id),
        title="Other Topic",
        description="Other topic",
        content_angle="Other angle",
        suggested_format="explainer",
        target_audience="Students",
        why_relevant="Other reason",
        research_status="pending",
        topic_status="saved",
        input_payload={"topic": "other"},
    )
    db.add(other_topic)
    db.commit()
    db.refresh(other_topic)
    research_service.create_queued_report(
        db,
        _request(other_workspace, other_niche, other_topic),
        str(other_user.id),
    )
    user_reports = research_service.list_reports(db, [str(workspace.id)])
    other_reports = research_service.list_reports(db, [str(other_workspace.id)])
    assert all(r["workspace_id"] == str(workspace.id) for r in user_reports)
    assert all(r["workspace_id"] == str(other_workspace.id) for r in other_reports)


def test_get_report_unauthorized(db):
    user, workspace, niche, topic = _setup(db)
    result = research_service.create_queued_report(
        db, _request(workspace, niche, topic), str(user.id)
    )
    executed = research_service.execute_report(
        db, result["id"], str(user.id),
        lambda name, model: MockLLMProvider(),
        research_provider_factory=lambda name=None: MockResearchProvider(),
    )
    report_id = executed["id"]
    other_user = create_user(
        db, UserCreate(email=f"other2-{uuid.uuid4()}@example.com", password="password123")
    )
    report = research_service.get_report(db, report_id, str(other_user.id))
    assert report is None


def test_research_mark_failed_and_provider_separation(db):
    user, workspace, niche, topic = _setup(db)
    req = _request(
        workspace, niche, topic, research_provider="mock", provider="groq"
    )
    queued = research_service.create_queued_report(db, req, str(user.id))
    assert queued["status"] == "queued"

    # Paid LLM provider must be blocked by budget gate inside research_service
    paid_llm = MockLLMProvider()
    paid_llm.capabilities.paid = True
    blocked = research_service.execute_report(
        db,
        queued["id"],
        str(user.id),
        lambda name, model: paid_llm,
        research_provider_factory=lambda name=None: MockResearchProvider(),
    )
    assert blocked["status"] == "failed"
    assert blocked["error_code"] == "BUDGET_EXCEEDED"

    # mark_failed_run must work cleanly without NameError
    research_service.mark_failed_run(db, queued["id"], "WORKER_FAILURE", "boom")
    updated = db.query(ResearchReport).filter(ResearchReport.id == queued["id"]).one()
    assert updated.error_code == "WORKER_FAILURE"
