"""Discovery & research API routes (Phase 3)."""

from typing import Literal

from fastapi import APIRouter, Body, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.providers.factory import get_provider_factory
from app.ai.research.providers.factory import (
    get_provider_factory as get_research_provider_factory,
)
from app.ai.research.schemas.agent_output import ResearchRequest, TopicDiscoveryRequest
from app.ai.research.services import discovery_service, research_service
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.errors import APIError, NotFoundError
from app.models.discovery import ResearchReport
from app.models.user import Workspace
from app.security.rate_limit import enforce_rate_limit
from app.workers.dispatcher import dispatch_research_report

router = APIRouter(prefix="/discovery")

TopicStatusValue = Literal["saved", "researched", "approved", "rejected"]


class TopicStatusUpdateBody(BaseModel):
    topic_status: TopicStatusValue


def _owned_workspace_ids(db: Session, user_id: str) -> list[str]:
    return [
        str(w.id)
        for w in db.query(Workspace).filter(Workspace.owner_id == user_id).all()
    ]


@router.post(
    "/topics",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def discover_topics(
    payload: TopicDiscoveryRequest,
    background: bool = Query(default=False),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return discovery_service.discover_topics(
        db, payload, str(user.id), provider_factory
    )


@router.get(
    "/topics",
    response_model=list[dict],
    dependencies=[Depends(enforce_rate_limit)],
)
def list_topics(
    niche_id: str | None = None,
    research_status: str | None = None,
    topic_status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    owned = _owned_workspace_ids(db, str(user.id))
    return discovery_service.list_topics(
        db, owned, niche_id=niche_id, research_status=research_status,
        topic_status=topic_status, limit=limit, offset=offset,
    )


@router.get(
    "/topics/{topic_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_topic(
    topic_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    topic = discovery_service.get_topic(db, topic_id, str(user.id))
    if topic is None:
        raise NotFoundError("TOPIC_NOT_FOUND", "Topic not found")
    return topic


@router.patch(
    "/topics/{topic_id}/status",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def update_topic_status(
    topic_id: str,
    topic_status: TopicStatusValue | None = Query(
        default=None, description="saved|researched|approved|rejected"
    ),
    body: TopicStatusUpdateBody | None = Body(default=None),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    resolved_status = topic_status or (body.topic_status if body else None)
    if resolved_status is None:
        raise APIError(
            422,
            "VALIDATION_ERROR",
            "topic_status is required as a query parameter or JSON body",
        )
    result = discovery_service.update_topic_status(
        db, topic_id, str(user.id), resolved_status
    )
    if result is None:
        raise NotFoundError("TOPIC_NOT_FOUND", "Topic not found")
    return result


@router.post(
    "/research",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def start_research(
    payload: ResearchRequest,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
    research_provider_factory=Depends(get_research_provider_factory),
) -> dict:
    queued = research_service.create_queued_report(db, payload, str(user.id))
    if not background:
        return research_service.execute_report(
            db,
            queued["id"],
            str(user.id),
            provider_factory,
            research_provider_factory=research_provider_factory,
        )
    if queued["status"] == "succeeded":
        return queued
    task_id = dispatch_research_report(queued["id"], str(user.id))
    report = db.query(ResearchReport).filter(ResearchReport.id == queued["id"]).first()
    if report is not None:
        report.celery_task_id = task_id
        db.commit()
    return research_service.get_report(db, queued["id"], str(user.id))


@router.get(
    "/research",
    response_model=list[dict],
    dependencies=[Depends(enforce_rate_limit)],
)
def list_research(
    niche_id: str | None = None,
    topic_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    owned = _owned_workspace_ids(db, str(user.id))
    return research_service.list_reports(
        db, owned, niche_id=niche_id, topic_id=topic_id, status=status,
        limit=limit, offset=offset,
    )


@router.get(
    "/research/{report_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_research(
    report_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    report = research_service.get_report(db, report_id, str(user.id))
    if report is None:
        raise NotFoundError("RESEARCH_REPORT_NOT_FOUND", "Research report not found")
    return report


@router.post(
    "/research/{report_id}/retry",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def retry_research(
    report_id: str,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
    research_provider_factory=Depends(get_research_provider_factory),
) -> dict:
    prepared = research_service.prepare_retry(db, report_id, str(user.id))
    if not background:
        return research_service.execute_report(
            db,
            prepared["id"],
            str(user.id),
            provider_factory,
            research_provider_factory=research_provider_factory,
        )
    task_id = dispatch_research_report(prepared["id"], str(user.id))
    report = db.query(ResearchReport).filter(ResearchReport.id == prepared["id"]).first()
    if report is not None:
        report.celery_task_id = task_id
        db.commit()
    return research_service.get_report(db, prepared["id"], str(user.id))
