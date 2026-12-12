"""Research service — run lifecycle, execution, and persistence."""

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.ai.exceptions import AIError, InvalidInputError
from app.ai.providers.base import sanitize_error
from app.ai.research.graphs.research_graph import build_research_graph
from app.ai.research.providers.factory import get_provider_factory as get_research_provider_factory
from app.ai.research.schemas.agent_output import ResearchRequest
from app.ai.services import llm_service
from app.ai.services.agent_service import _model_for
from app.ai.utils.cost import estimate_cost
from app.config import settings
from app.errors import NotFoundError
from app.models.discovery import (
    DiscoveredTopic,
    ResearchClaim,
    ResearchReport,
    ResearchSource,
)
from app.models.user import Niche, Workspace
from app.repositories.agent_run_repository import _as_utc

MAX_ATTEMPTS = 2
_SEARCH_PROVIDERS = {"wikipedia", "external", "mock"}


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except Exception:
        return None


def _to_source_read(source: ResearchSource) -> dict:
    return {
        "id": source.id,
        "workspace_id": source.workspace_id,
        "research_report_id": source.research_report_id,
        "url": source.url,
        "title": source.title,
        "publisher": source.publisher,
        "published_at": source.published_at.isoformat() if source.published_at else None,
        "retrieved_at": source.retrieved_at.isoformat() if source.retrieved_at else None,
        "retrieved_from": source.retrieved_from,
        "access_status": source.access_status,
        "content_excerpt": source.content_excerpt,
    }


def _to_claim_read(claim: ResearchClaim) -> dict:
    return {
        "id": claim.id,
        "workspace_id": claim.workspace_id,
        "research_report_id": claim.research_report_id,
        "claim_text": claim.claim_text,
        "claim_type": claim.claim_type,
        "confidence": claim.confidence,
        "source_summary": claim.source_summary,
        "evidence_excerpt": claim.evidence_excerpt,
        "verification_note": claim.verification_note,
    }


def _to_report_read(report: ResearchReport) -> dict:
    return {
        "id": report.id,
        "workspace_id": report.workspace_id,
        "niche_id": report.niche_id,
        "topic_id": report.topic_id,
        "research_question": report.research_question,
        "topic_overview": report.topic_overview,
        "key_findings": report.key_findings,
        "knowledge_gaps": report.knowledge_gaps,
        "conflicting_information": report.conflicting_information,
        "research_confidence": report.research_confidence,
        "coverage_limitation": report.coverage_limitation,
        "status": report.status,
        "error_code": report.error_code,
        "error_message": report.error_message,
        "input_tokens": report.input_tokens,
        "output_tokens": report.output_tokens,
        "total_tokens": report.total_tokens,
        "estimated_cost": float(report.estimated_cost or 0),
        "actual_cost": float(report.actual_cost) if report.actual_cost is not None else None,
        "duration_ms": report.duration_ms,
        "started_at": report.started_at.isoformat() if report.started_at else None,
        "completed_at": report.completed_at.isoformat() if report.completed_at else None,
        "attempt": report.attempt,
        "sources": [_to_source_read(s) for s in report.sources],
        "claims": [_to_claim_read(c) for c in report.claims],
    }


def _validate_scope(db: Session, request: ResearchRequest, user_id: str) -> None:
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == request.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if workspace is None:
        raise InvalidInputError("Workspace not found or not authorized")
    niche = (
        db.query(Niche)
        .filter(Niche.id == request.niche_id, Niche.workspace_id == workspace.id)
        .first()
    )
    if niche is None:
        raise InvalidInputError("Niche not found in the authorized workspace")
    topic = (
        db.query(DiscoveredTopic)
        .filter(DiscoveredTopic.id == request.topic_id, DiscoveredTopic.workspace_id == workspace.id)
        .first()
    )
    if topic is None:
        raise InvalidInputError("Topic not found in the authorized workspace")


def _idempotency_key(request: ResearchRequest, user_id: str, attempt: int) -> str:
    canonical = json.dumps(
        {
            "user_id": user_id,
            "workspace_id": request.workspace_id,
            "niche_id": request.niche_id,
            "topic_id": request.topic_id,
            "payload": request.model_dump(),
            "attempt": attempt,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def create_queued_report(
    db: Session, request: ResearchRequest, user_id: str, cfg=settings
) -> dict:
    """Create a persisted queued research report; reuse equivalent recent run."""
    _validate_scope(db, request, user_id)
    key = _idempotency_key(request, user_id, attempt=1)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    existing = (
        db.query(ResearchReport)
        .filter(
            ResearchReport.workspace_id == request.workspace_id,
            ResearchReport.idempotency_key == key,
            ResearchReport.created_at >= since,
            ResearchReport.status.in_(["queued", "running", "succeeded"]),
        )
        .order_by(ResearchReport.created_at.desc())
        .first()
    )
    if existing is not None:
        return _to_report_read(existing)

    llm_provider_name = request.provider or cfg.llm_provider
    model_name = _model_for(llm_provider_name, request.model, cfg)
    report = ResearchReport(
        workspace_id=request.workspace_id,
        niche_id=request.niche_id,
        topic_id=request.topic_id,
        research_question=request.research_question,
        provider=llm_provider_name,
        model=model_name,
        status="queued",
        input_payload=request.model_dump(),
        attempt=1,
        idempotency_key=key,
        started_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return _to_report_read(report)


def _run_graph(
    db: Session,
    report,
    request,
    provider_factory,
    cfg,
    research_provider_factory=None,
) -> dict:
    """Execute the research LangGraph for one persisted report."""
    try:
        search_factory = research_provider_factory or get_research_provider_factory()
        search_provider_name = request.research_provider or cfg.research_provider
        search_provider = search_factory(search_provider_name)
        llm_provider = provider_factory(request.provider, request.model)

        def search(query):
            return search_provider.search(query)

        def generate(messages, model_config):
            input_chars = sum(len(m.content) for m in messages)
            estimated = estimate_cost(llm_provider.name, llm_provider.model, input_chars, cfg=cfg)
            llm_service.check_budget(
                db, llm_provider, estimated, cfg, workspace_id=report.workspace_id
            )
            return llm_provider.generate(messages, model_config)

        def persist_cb(state: dict) -> None:
            report_payload = state.get("report") or {}
            usage = state.get("usage") or {}
            duration = int(state.get("duration_ms") or 0)
            sources_payload = state.get("normalized_sources", [])
            claims_payload = state.get("claims", [])

            if state.get("error_code"):
                report.status = "failed"
                report.error_code = str(state.get("error_code") or "RESEARCH_ERROR")[:100]
                report.error_message = str(state.get("error_message") or "Research failed")[:1000]
                report.output_payload = None
                report.duration_ms = duration
                report.lease_expires_at = None
                report.completed_at = datetime.now(timezone.utc)
                db.commit()
                db.refresh(report)
                return

            report.status = "succeeded"
            report.provider = llm_provider.name
            report.model = llm_provider.model
            report.research_question = report_payload.get("research_question")
            report.topic_overview = report_payload.get("topic_overview")
            report.key_findings = report_payload.get("key_findings")
            report.knowledge_gaps = report_payload.get("knowledge_gaps")
            report.conflicting_information = report_payload.get("conflicting_information")
            report.research_confidence = report_payload.get("research_confidence")
            report.coverage_limitation = report_payload.get("coverage_limitation")
            report.output_payload = report_payload
            report.input_tokens = usage.get("input_tokens")
            report.output_tokens = usage.get("output_tokens")
            report.total_tokens = usage.get("total_tokens")
            report.estimated_cost = usage.get("estimated_cost") if usage.get("estimated_cost") is not None else 0
            report.actual_cost = usage.get("actual_cost")
            report.duration_ms = duration
            report.lease_expires_at = None
            report.completed_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(report)

            # Persist sources.
            for s in sources_payload:
                source = ResearchSource(
                    workspace_id=report.workspace_id,
                    research_report_id=report.id,
                    url=s.get("url", ""),
                    title=s.get("title"),
                    publisher=s.get("publisher"),
                    published_at=_parse_dt(s.get("published_at")),
                    retrieved_at=datetime.now(timezone.utc),
                    retrieved_from=s.get("retrieved_from"),
                    access_status=s.get("access_status"),
                    content_excerpt=s.get("content_excerpt"),
                    source_metadata=s.get("source_metadata"),
                )
                db.add(source)

            # Persist claims.
            for c in claims_payload:
                claim = ResearchClaim(
                    workspace_id=report.workspace_id,
                    research_report_id=report.id,
                    claim_text=c.get("claim_text", ""),
                    claim_type=c.get("claim_type", "opinion"),
                    confidence=c.get("confidence"),
                    source_summary=c.get("verification_note"),
                    evidence_excerpt=c.get("evidence_excerpt"),
                    verification_note=c.get("verification_note"),
                    claim_metadata=c,
                )
                db.add(claim)

            # Update topic research status.
            topic = (
                db.query(DiscoveredTopic)
                .filter(DiscoveredTopic.id == report.topic_id)
                .first()
            )
            if topic is not None:
                topic.research_status = "researched"
                topic.updated_at = datetime.now(timezone.utc)

            db.commit()

        graph = build_research_graph(
            search=search,
            generate=generate,
            persist_cb=persist_cb,
            max_sources=request.max_sources,
            max_prompt_chars=cfg.llm_max_prompt_chars,
        )
        graph.invoke(
            {
                "request": request.model_dump(),
                "status": "running",
            }
        )
        db.refresh(report)
        return _to_report_read(report)
    except AIError as exc:
        report.status = "failed"
        report.error_code = exc.code[:100]
        report.error_message = exc.message[:1000]
        report.lease_expires_at = None
        report.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(report)
        return _to_report_read(report)
    except Exception as exc:
        report.status = "failed"
        report.error_code = "INTERNAL_ERROR"
        report.error_message = sanitize_error(exc)[:1000]
        report.lease_expires_at = None
        report.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(report)
        return _to_report_read(report)


def execute_report(
    db: Session,
    report_id: str,
    user_id: str,
    provider_factory,
    cfg=settings,
    research_provider_factory=None,
) -> dict:
    """Execute one persisted research report. Already-succeeded runs are not regenerated."""
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if report is None:
        raise NotFoundError("RESEARCH_REPORT_NOT_FOUND", "Research report not found")
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == report.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if workspace is None:
        raise NotFoundError("RESEARCH_REPORT_NOT_FOUND", "Research report not found")
    if report.status == "succeeded":
        return _to_report_read(report)
    if report.status == "running":
        lease = _as_utc(report.lease_expires_at)
        if lease is not None and lease <= datetime.now(timezone.utc):
            report.status = "failed"
            report.error_code = "WORKER_INTERRUPTED"
            report.error_message = "Execution lease expired before completion"
            report.lease_expires_at = None
            report.completed_at = datetime.now(timezone.utc)
            db.commit()
            db.refresh(report)
        return _to_report_read(report)
    request = ResearchRequest.model_validate(report.input_payload)
    if report.status == "queued":
        now = datetime.now(timezone.utc)
        report.status = "running"
        report.started_at = now
        report.lease_expires_at = now + timedelta(seconds=max(1, cfg.worker_task_time_limit))
        db.commit()
        db.refresh(report)
    return _run_graph(
        db,
        report,
        request,
        provider_factory,
        cfg,
        research_provider_factory=research_provider_factory,
    )


def prepare_retry(
    db: Session, report_id: str, user_id: str, cfg=settings
) -> dict:
    """Create a new queued report for a failed research run."""
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if report is None:
        raise NotFoundError("RESEARCH_REPORT_NOT_FOUND", "Research report not found")
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == report.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if workspace is None:
        raise NotFoundError("RESEARCH_REPORT_NOT_FOUND", "Research report not found")
    if report.status != "failed" or report.attempt >= MAX_ATTEMPTS:
        raise InvalidInputError("Research report is not eligible for retry")
    try:
        request = ResearchRequest.model_validate(report.input_payload)
    except Exception as exc:
        raise InvalidInputError(f"Stored request is invalid: {sanitize_error(exc, 200)}") from exc
    key = _idempotency_key(request, user_id, attempt=report.attempt + 1)
    new_report = ResearchReport(
        workspace_id=report.workspace_id,
        niche_id=report.niche_id,
        topic_id=report.topic_id,
        research_question=request.research_question,
        provider=report.provider,
        model=report.model,
        status="queued",
        input_payload=request.model_dump(),
        attempt=report.attempt + 1,
        retry_of_id=report.id,
        idempotency_key=key,
        started_at=datetime.now(timezone.utc),
    )
    db.add(new_report)
    db.commit()
    db.refresh(new_report)
    return _to_report_read(new_report)


def mark_failed_run(db: Session, report_id: str, code: str, message: str) -> None:
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if report is not None and report.status != "succeeded":
        report.status = "failed"
        report.error_code = str(code)[:100]
        report.error_message = sanitize_error(Exception(message))[:1000]
        report.output_payload = None
        report.lease_expires_at = None
        report.completed_at = datetime.now(timezone.utc)
        db.commit()


def list_reports(
    db: Session,
    workspace_ids: list[str],
    niche_id: str | None = None,
    topic_id: str | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    if not workspace_ids:
        return []
    query = db.query(ResearchReport).filter(ResearchReport.workspace_id.in_(workspace_ids))
    if niche_id:
        query = query.filter(ResearchReport.niche_id == niche_id)
    if topic_id:
        query = query.filter(ResearchReport.topic_id == topic_id)
    if status:
        query = query.filter(ResearchReport.status == status)
    rows = (
        query.order_by(ResearchReport.created_at.desc())
        .limit(min(max(limit, 1), 100))
        .offset(max(offset, 0))
        .all()
    )
    return [_to_report_read(r) for r in rows]


def get_report(db: Session, report_id: str, user_id: str) -> dict | None:
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if report is None:
        return None
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == report.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if workspace is None:
        return None
    return _to_report_read(report)
