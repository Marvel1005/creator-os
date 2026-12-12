"""Content Studio & Script Intelligence application service."""

import copy
import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.exceptions import (
    AIError,
    InvalidInputError,
    ProviderUnavailableError,
    StructuredOutputError,
)
from app.ai.graphs.idea_graph import _merge_usage, _strip_code_fences
from app.ai.providers.base import sanitize_error
from app.ai.research.services.research_service import _to_claim_read, _to_source_read
from app.ai.schemas.base import ModelConfig
from app.ai.services import llm_service
from app.ai.services.agent_service import _enforce_daily_free_limit, _model_for
from app.ai.studio.grounding import (
    build_research_context_text,
    compute_chapters_from_sections,
    evaluate_script_grounding,
)
from app.ai.studio.platform_rules import FORMAT_LABELS, clamp_duration_for_platform, get_platform_rule
from app.ai.studio.prompts import (
    build_hooks_prompt,
    build_metadata_prompt,
    build_script_prompt,
    build_section_regen_prompt,
    build_single_hook_prompt,
    build_single_scene_prompt,
    build_storyboard_prompt,
    build_strategy_prompt,
    build_studio_correction_prompt,
)
from app.ai.studio.schemas import (
    CreateScriptRequest,
    GenerateHooksRequest,
    GenerateMetadataRequest,
    GenerateStoryboardRequest,
    HookListOutput,
    MetadataEditRequest,
    PlatformMetadataOutput,
    RegenerateHookRequest,
    RegenerateSceneRequest,
    SaveVersionRequest,
    ScriptGenerationOutput,
    ScriptUpdateRequest,
    SectionEditRequest,
    SectionRegenerateRequest,
    SectionRewriteOutput,
    SelectHookRequest,
    SingleHookOutput,
    SingleSceneOutput,
    StoryboardOutput,
    StoryboardReorderRequest,
    StoryboardSceneEditRequest,
    StrategyDraftOutput,
    StudioContentConfig,
)
from app.ai.utils.cost import estimate_cost
from app.config import settings
from app.errors import ConflictError, NotFoundError
from app.models.agent_run import AgentRun
from app.models.discovery import (
    DiscoveredTopic,
    ResearchClaim,
    ResearchReport,
    ResearchSource,
)
from app.models.studio import (
    ContentMetadata,
    ContentStrategy,
    Script,
    ScriptVersion,
    StoryboardScene,
)
from app.models.user import Niche, Workspace
from app.repositories import agent_run_repository as runs
from app.repositories.agent_run_repository import _as_utc

MAX_SCRIPT_ATTEMPTS = 2
_FALLBACK_ERROR_CODES = {"PROVIDER_RATE_LIMITED", "PROVIDER_UNAVAILABLE", "PROVIDER_TIMEOUT"}


# --- Ownership & Scope Helpers ---


def _owned_workspace(db: Session, workspace_id: str, user_id: str) -> Workspace:
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if ws is None:
        raise NotFoundError("WORKSPACE_NOT_FOUND", "Workspace not found")
    return ws


def _load_authorized_research(
    db: Session, report_id: str, user_id: str
) -> tuple[ResearchReport, DiscoveredTopic, list[ResearchSource], list[ResearchClaim]]:
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if report is None:
        raise NotFoundError("RESEARCH_REPORT_NOT_FOUND", "Research report not found")
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == report.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if ws is None:
        raise NotFoundError("RESEARCH_REPORT_NOT_FOUND", "Research report not found")
    topic = db.query(DiscoveredTopic).filter(DiscoveredTopic.id == report.topic_id).first()
    if topic is None:
        raise NotFoundError("TOPIC_NOT_FOUND", "Topic not found")
    sources = (
        db.query(ResearchSource)
        .filter(ResearchSource.research_report_id == report.id)
        .order_by(ResearchSource.retrieved_at.asc())
        .all()
    )
    claims = (
        db.query(ResearchClaim)
        .filter(ResearchClaim.research_report_id == report.id)
        .all()
    )
    return report, topic, sources, claims


def _load_owned_strategy(db: Session, strategy_id: str, user_id: str) -> ContentStrategy:
    strategy = db.query(ContentStrategy).filter(ContentStrategy.id == strategy_id).first()
    if strategy is None:
        raise NotFoundError("STRATEGY_NOT_FOUND", "Content strategy not found")
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == strategy.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if ws is None:
        raise NotFoundError("STRATEGY_NOT_FOUND", "Content strategy not found")
    return strategy


def _load_owned_script(db: Session, script_id: str, user_id: str) -> Script:
    script = db.query(Script).filter(Script.id == script_id).first()
    if script is None:
        raise NotFoundError("SCRIPT_NOT_FOUND", "Script not found")
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == script.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if ws is None:
        raise NotFoundError("SCRIPT_NOT_FOUND", "Script not found")
    return script


def _check_revision(script: Script, expected_revision: int | None) -> None:
    if expected_revision is not None and int(script.revision) != int(expected_revision):
        raise ConflictError(
            "VERSION_CONFLICT",
            f"Script has been modified (expected revision {expected_revision}, current {script.revision})",
        )


def _idempotency_key(namespace: str, payload: dict[str, Any], user_id: str, attempt: int = 1) -> str:
    canonical = json.dumps(
        {"ns": namespace, "user_id": user_id, "payload": payload, "attempt": attempt},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


# --- LLM Execution Helper (reusing AgentRun, llm_service, fallback & correction) ---


def _candidate_providers(provider_name: str | None, model_name: str | None, provider_factory, cfg) -> list:
    primary = provider_factory(provider_name, model_name)
    candidates = [primary]
    for fb_name in cfg.fallback_provider_list():
        if fb_name == primary.name:
            continue
        try:
            fb = provider_factory(fb_name, None)
        except ProviderUnavailableError:
            continue
        if not fb.capabilities.paid and fb.is_enabled():
            candidates.append(fb)
    return candidates


def _parse_and_validate_output(
    raw_content: str,
    output_schema: type[BaseModel],
    validator_cb: Callable[[BaseModel], None] | None = None,
) -> BaseModel:
    parsed = output_schema.model_validate_json(_strip_code_fences(raw_content))
    if validator_cb is not None:
        validator_cb(parsed)
    return parsed


_TRUNCATION_MARKERS = ("length", "max_tokens", "max_output_tokens")


def _truncation_error(response) -> ValueError | None:
    """Turn provider truncation into a clear, correctable validation failure."""
    reason = (response.finish_reason or "").lower()
    if any(marker in reason for marker in _TRUNCATION_MARKERS):
        return ValueError(
            f"Provider output was truncated (finish_reason={response.finish_reason}); "
            "raise the output token limit or request a smaller result"
        )
    return None


def _execute_structured_llm(
    db: Session,
    *,
    workspace_id: str,
    niche_id: str | None,
    agent_name: str,
    messages: list,
    output_schema: type[BaseModel],
    provider_name: str | None,
    model_name: str | None,
    input_payload: dict[str, Any],
    provider_factory,
    cfg=settings,
    schema_override: dict[str, Any] | None = None,
    validator_cb: Callable[[BaseModel], None] | None = None,
) -> tuple[BaseModel, AgentRun]:
    selected_name = provider_name or cfg.llm_provider
    _enforce_daily_free_limit(db, workspace_id, selected_name, cfg)

    candidates = _candidate_providers(provider_name, model_name, provider_factory, cfg)
    primary = candidates[0]
    run = runs.create_run(
        db,
        workspace_id=workspace_id,
        niche_id=niche_id,
        agent_name=agent_name,
        provider=primary.name,
        model=primary.model,
        input_payload=input_payload,
        status="running",
    )

    schema_dict = schema_override if schema_override is not None else output_schema.model_json_schema()
    last_error: Exception | None = None
    max_corrections = max(0, int(cfg.llm_max_correction_attempts))

    for idx, provider in enumerate(candidates):
        has_more = idx < len(candidates) - 1
        usage: dict[str, Any] | None = None
        total_duration = 0
        try:
            input_chars = sum(len(m.content) for m in messages)
            estimated = estimate_cost(provider.name, provider.model, input_chars, cfg=cfg)
            response = llm_service.generate(
                db,
                provider,
                messages,
                ModelConfig(response_schema=schema_dict),
                run_id=run.id,
                estimated_cost=estimated,
                cfg=cfg,
                workspace_id=workspace_id,
            )
            usage = {
                "input_tokens": response.input_tokens,
                "output_tokens": response.output_tokens,
                "total_tokens": response.total_tokens,
                "estimated_cost": response.estimated_cost,
                "actual_cost": response.actual_cost,
            }
            total_duration = response.duration_ms
            current_content = response.content
            parsed: BaseModel | None = None
            try:
                truncation = _truncation_error(response)
                if truncation is not None:
                    raise truncation
                parsed = _parse_and_validate_output(current_content, output_schema, validator_cb)
            except (ValidationError, ValueError) as exc:
                last_val_err: Exception = exc
                for _attempt in range(max_corrections):
                    corr_messages = build_studio_correction_prompt(
                        sanitize_error(last_val_err, 300), messages, current_content
                    )
                    corr_chars = sum(len(m.content) for m in corr_messages)
                    corr_est = estimate_cost(provider.name, provider.model, corr_chars, cfg=cfg)
                    corr_resp = llm_service.generate(
                        db,
                        provider,
                        corr_messages,
                        ModelConfig(response_schema=schema_dict),
                        run_id=run.id,
                        estimated_cost=corr_est,
                        cfg=cfg,
                        workspace_id=workspace_id,
                    )
                    usage = _merge_usage(usage, corr_resp)
                    total_duration += corr_resp.duration_ms
                    current_content = corr_resp.content
                    try:
                        truncation = _truncation_error(corr_resp)
                        if truncation is not None:
                            raise truncation
                        parsed = _parse_and_validate_output(current_content, output_schema, validator_cb)
                        break
                    except (ValidationError, ValueError) as exc2:
                        last_val_err = exc2
                if parsed is None:
                    raise StructuredOutputError(sanitize_error(last_val_err, 300)) from last_val_err

            run.provider = provider.name
            run.model = provider.model
            runs.finish_success(
                db,
                run,
                output=parsed.model_dump(),
                usage=usage,
                duration_ms=total_duration,
            )
            return parsed, run
        except AIError as exc:
            last_error = exc
            if exc.code in _FALLBACK_ERROR_CODES and has_more:
                continue
            runs.finish_failure(
                db,
                run,
                error_code=exc.code,
                error_message=exc.message,
                usage=usage,
                duration_ms=total_duration,
            )
            raise
        except Exception as exc:
            last_error = exc
            runs.finish_failure(
                db,
                run,
                error_code="PROVIDER_ERROR",
                error_message=sanitize_error(exc),
                usage=usage,
                duration_ms=total_duration,
            )
            raise AIError(message=sanitize_error(exc)) from exc

    assert last_error is not None
    raise last_error


# --- Serializers ---


def _to_strategy_read(s: ContentStrategy) -> dict:
    return {
        "id": s.id,
        "workspace_id": s.workspace_id,
        "niche_id": s.niche_id,
        "topic_id": s.topic_id,
        "research_report_id": s.research_report_id,
        "platform": s.platform,
        "content_format": s.content_format,
        "target_audience": s.target_audience,
        "target_duration_seconds": s.target_duration_seconds,
        "tone": s.tone,
        "language": s.language,
        "content_objective": s.content_objective,
        "cta_preference": s.cta_preference,
        "custom_instructions": s.custom_instructions,
        "primary_angle": s.primary_angle,
        "audience_problem": s.audience_problem,
        "core_message": s.core_message,
        "narrative_direction": s.narrative_direction,
        "differentiation": s.differentiation,
        "proposed_hook": s.proposed_hook,
        "intended_outcome": s.intended_outcome,
        "suggested_cta": s.suggested_cta,
        "hooks": s.hooks_payload or [],
        "selected_hook": s.selected_hook,
        "provider": s.provider,
        "model": s.model,
        "status": s.status,
        "agent_run_id": s.agent_run_id,
        "error_code": s.error_code,
        "error_message": s.error_message,
        "created_at": s.created_at.isoformat() if s.created_at else None,
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }


def _to_scene_read(sc: StoryboardScene) -> dict:
    return {
        "id": sc.id,
        "workspace_id": sc.workspace_id,
        "script_id": sc.script_id,
        "script_version_number": sc.script_version_number,
        "scene_number": sc.scene_number,
        "section_id": sc.section_id,
        "scene_purpose": sc.scene_purpose,
        "narration_excerpt": sc.narration_excerpt,
        "visual_concept": sc.visual_concept,
        "shot_type": sc.shot_type,
        "camera_movement": sc.camera_movement,
        "on_screen_text": sc.on_screen_text,
        "transition": sc.transition,
        "estimated_duration_seconds": sc.estimated_duration_seconds,
        "stock_keywords": sc.stock_keywords or [],
        "image_prompt": sc.image_prompt,
        "edit_source": sc.edit_source,
        "created_at": sc.created_at.isoformat() if sc.created_at else None,
        "updated_at": sc.updated_at.isoformat() if sc.updated_at else None,
    }


def _to_metadata_read(m: ContentMetadata | None) -> dict | None:
    if m is None:
        return None
    return {
        "id": m.id,
        "workspace_id": m.workspace_id,
        "script_id": m.script_id,
        "platform": m.platform,
        "title_options": m.title_options or [],
        "description": m.description,
        "opening_summary": m.opening_summary,
        "captions": m.captions or [],
        "chapters": m.chapters or [],
        "hashtags": m.hashtags or [],
        "keywords": m.keywords or [],
        "cta_text": m.cta_text,
        "pinned_comment": m.pinned_comment,
        "edit_source": m.edit_source,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "updated_at": m.updated_at.isoformat() if m.updated_at else None,
    }


def _to_version_read(v: ScriptVersion) -> dict:
    return {
        "id": v.id,
        "workspace_id": v.workspace_id,
        "script_id": v.script_id,
        "version_number": v.version_number,
        "title": v.title,
        "sections": v.sections or [],
        "quality_metadata": v.quality_metadata,
        "source_warnings": v.source_warnings or [],
        "change_summary": v.change_summary,
        "edit_source": v.edit_source,
        "restored_from_version": v.restored_from_version,
        "changed_section_ids": v.changed_section_ids or [],
        "agent_run_id": v.agent_run_id,
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }


def _to_script_read(db: Session, script: Script, *, include_children: bool = False) -> dict:
    run = (
        db.query(AgentRun).filter(AgentRun.id == script.agent_run_id).first()
        if script.agent_run_id
        else None
    )
    data = {
        "id": script.id,
        "workspace_id": script.workspace_id,
        "niche_id": script.niche_id,
        "topic_id": script.topic_id,
        "research_report_id": script.research_report_id,
        "strategy_id": script.strategy_id,
        "title": script.title,
        "platform": script.platform,
        "content_format": script.content_format,
        "language": script.language,
        "target_audience": script.target_audience,
        "tone": script.tone,
        "target_duration_seconds": script.target_duration_seconds,
        "content_objective": script.content_objective,
        "current_version_number": script.current_version_number,
        "revision": script.revision,
        "latest_edit_source": script.latest_edit_source,
        "status": script.status,
        "sections": script.active_sections or [],
        "quality_metadata": script.quality_metadata,
        "source_warnings": script.source_warnings or [],
        "chosen_hook": script.chosen_hook,
        "provider": script.provider,
        "model": script.model,
        "agent_run_id": script.agent_run_id,
        "input_tokens": run.input_tokens if run else None,
        "output_tokens": run.output_tokens if run else None,
        "total_tokens": run.total_tokens if run else None,
        "estimated_cost": float(run.estimated_cost or 0) if run else 0.0,
        "actual_cost": float(run.actual_cost) if (run and run.actual_cost is not None) else None,
        "duration_ms": run.duration_ms if run else 0,
        "error_code": script.error_code,
        "error_message": script.error_message,
        "attempt": script.attempt,
        "retry_of_id": script.retry_of_id,
        "celery_task_id": script.celery_task_id,
        "created_at": script.created_at.isoformat() if script.created_at else None,
        "updated_at": script.updated_at.isoformat() if script.updated_at else None,
    }
    if include_children:
        scenes = (
            db.query(StoryboardScene)
            .filter(StoryboardScene.script_id == script.id)
            .order_by(StoryboardScene.scene_number.asc())
            .all()
        )
        meta = (
            db.query(ContentMetadata)
            .filter(ContentMetadata.script_id == script.id)
            .order_by(ContentMetadata.updated_at.desc())
            .first()
        )
        data["storyboard_scenes"] = [_to_scene_read(sc) for sc in scenes]
        data["metadata"] = _to_metadata_read(meta)
    return data


# --- Step 1: Research Selection ---


def list_researched_topics(
    db: Session,
    workspace_ids: list[str],
    niche_id: str | None = None,
) -> list[dict]:
    if not workspace_ids:
        return []
    reports = (
        db.query(ResearchReport)
        .filter(
            ResearchReport.workspace_id.in_(workspace_ids),
            ResearchReport.status == "succeeded",
        )
        .order_by(ResearchReport.completed_at.desc())
        .all()
    )
    if niche_id:
        reports = [r for r in reports if r.niche_id == niche_id]

    seen_topics: set[str] = set()
    items: list[dict] = []
    for rep in reports:
        if rep.topic_id in seen_topics:
            continue
        topic = db.query(DiscoveredTopic).filter(DiscoveredTopic.id == rep.topic_id).first()
        if topic is None:
            continue
        seen_topics.add(rep.topic_id)
        sources_count = (
            db.query(func.count(ResearchSource.id))
            .filter(ResearchSource.research_report_id == rep.id)
            .scalar()
            or 0
        )
        supported_count = (
            db.query(func.count(ResearchClaim.id))
            .filter(
                ResearchClaim.research_report_id == rep.id,
                ResearchClaim.claim_type == "supported",
            )
            .scalar()
            or 0
        )
        items.append(
            {
                "topic_id": topic.id,
                "workspace_id": topic.workspace_id,
                "niche_id": topic.niche_id,
                "topic_title": topic.title,
                "topic_status": topic.topic_status,
                "research_report_id": rep.id,
                "research_question": rep.research_question,
                "research_confidence": rep.research_confidence,
                "topic_overview": rep.topic_overview,
                "sources_count": int(sources_count),
                "supported_claims_count": int(supported_count),
                "completed_at": rep.completed_at.isoformat() if rep.completed_at else None,
            }
        )
    return items


def get_research_bundle(db: Session, report_id: str, user_id: str) -> dict:
    report, topic, sources, claims = _load_authorized_research(db, report_id, user_id)
    supported = [_to_claim_read(c) for c in claims if c.claim_type == "supported"]
    flagged = [
        _to_claim_read(c)
        for c in claims
        if c.claim_type in ("unsupported", "conflicting", "partially_supported", "opinion")
    ]
    return {
        "topic": {
            "id": topic.id,
            "workspace_id": topic.workspace_id,
            "niche_id": topic.niche_id,
            "title": topic.title,
            "description": topic.description,
            "content_angle": topic.content_angle,
            "topic_status": topic.topic_status,
            "research_status": topic.research_status,
        },
        "report": {
            "id": report.id,
            "status": report.status,
            "research_question": report.research_question,
            "topic_overview": report.topic_overview,
            "research_confidence": report.research_confidence,
            "coverage_limitation": report.coverage_limitation,
            "key_findings": report.key_findings or [],
            "knowledge_gaps": report.knowledge_gaps or [],
            "conflicting_information": report.conflicting_information or [],
        },
        "supported_claims": supported,
        "other_claims": flagged,
        "sources": [_to_source_read(s) for s in sources],
    }


# --- Step 3 & 4: Content Strategy & Hooks ---


def generate_strategy(
    db: Session,
    config: StudioContentConfig,
    user_id: str,
    provider_factory,
    cfg=settings,
) -> dict:
    report, topic, sources, claims = _load_authorized_research(
        db, config.research_report_id, user_id
    )
    if report.status != "succeeded":
        raise InvalidInputError("Selected research report has not succeeded yet")
    duration = clamp_duration_for_platform(config.platform, config.target_duration_seconds)
    cfg_payload = config.model_dump()
    cfg_payload["target_duration_seconds"] = duration

    key = _idempotency_key("strategy", cfg_payload, user_id)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    existing = (
        db.query(ContentStrategy)
        .filter(
            ContentStrategy.workspace_id == report.workspace_id,
            ContentStrategy.idempotency_key == key,
            ContentStrategy.created_at >= since,
            ContentStrategy.status == "succeeded",
        )
        .order_by(ContentStrategy.created_at.desc())
        .first()
    )
    if existing is not None:
        return _to_strategy_read(existing)

    research_context = build_research_context_text(report, sources, claims)
    messages = build_strategy_prompt(cfg_payload, topic.title, research_context)
    parsed, run = _execute_structured_llm(
        db,
        workspace_id=report.workspace_id,
        niche_id=report.niche_id,
        agent_name="studio_strategy",
        messages=messages,
        output_schema=StrategyDraftOutput,
        provider_name=config.provider,
        model_name=config.model,
        input_payload=cfg_payload,
        provider_factory=provider_factory,
        cfg=cfg,
    )
    draft: StrategyDraftOutput = parsed  # type: ignore[assignment]
    strategy = ContentStrategy(
        workspace_id=report.workspace_id,
        niche_id=report.niche_id,
        topic_id=topic.id,
        research_report_id=report.id,
        platform=config.platform,
        content_format=config.content_format,
        target_audience=draft.target_audience or config.target_audience,
        target_duration_seconds=duration,
        tone=config.tone,
        language=config.language,
        content_objective=config.content_objective,
        cta_preference=config.cta_preference,
        custom_instructions=config.custom_instructions,
        primary_angle=draft.primary_angle,
        audience_problem=draft.audience_problem,
        core_message=draft.core_message,
        narrative_direction=draft.narrative_direction,
        differentiation=draft.differentiation,
        proposed_hook=draft.proposed_hook,
        intended_outcome=draft.intended_outcome,
        suggested_cta=draft.suggested_cta,
        provider=run.provider,
        model=run.model,
        status="succeeded",
        agent_run_id=run.id,
        idempotency_key=key,
    )
    db.add(strategy)
    db.commit()
    db.refresh(strategy)
    return _to_strategy_read(strategy)


def get_strategy(db: Session, strategy_id: str, user_id: str) -> dict:
    return _to_strategy_read(_load_owned_strategy(db, strategy_id, user_id))


def regenerate_strategy(
    db: Session,
    strategy_id: str,
    user_id: str,
    provider_factory,
    cfg=settings,
    provider: str | None = None,
    model: str | None = None,
) -> dict:
    strategy = _load_owned_strategy(db, strategy_id, user_id)
    report, topic, sources, claims = _load_authorized_research(
        db, strategy.research_report_id, user_id
    )
    cfg_payload = {
        "platform": strategy.platform,
        "content_format": strategy.content_format,
        "target_audience": strategy.target_audience,
        "target_duration_seconds": strategy.target_duration_seconds,
        "tone": strategy.tone,
        "language": strategy.language,
        "content_objective": strategy.content_objective,
        "cta_preference": strategy.cta_preference,
        "custom_instructions": strategy.custom_instructions,
    }
    research_context = build_research_context_text(report, sources, claims)
    messages = build_strategy_prompt(cfg_payload, topic.title, research_context)
    parsed, run = _execute_structured_llm(
        db,
        workspace_id=strategy.workspace_id,
        niche_id=strategy.niche_id,
        agent_name="studio_strategy_regen",
        messages=messages,
        output_schema=StrategyDraftOutput,
        provider_name=provider or strategy.provider,
        model_name=model or strategy.model,
        input_payload=cfg_payload,
        provider_factory=provider_factory,
        cfg=cfg,
    )
    draft: StrategyDraftOutput = parsed  # type: ignore[assignment]
    strategy.primary_angle = draft.primary_angle
    strategy.audience_problem = draft.audience_problem
    strategy.core_message = draft.core_message
    strategy.narrative_direction = draft.narrative_direction
    strategy.differentiation = draft.differentiation
    strategy.proposed_hook = draft.proposed_hook
    strategy.intended_outcome = draft.intended_outcome
    strategy.suggested_cta = draft.suggested_cta
    strategy.provider = run.provider
    strategy.model = run.model
    strategy.agent_run_id = run.id
    strategy.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(strategy)
    return _to_strategy_read(strategy)


def generate_hooks(
    db: Session,
    strategy_id: str,
    req: GenerateHooksRequest,
    user_id: str,
    provider_factory,
    cfg=settings,
) -> dict:
    strategy = _load_owned_strategy(db, strategy_id, user_id)
    report, topic, sources, claims = _load_authorized_research(
        db, strategy.research_report_id, user_id
    )
    research_context = build_research_context_text(report, sources, claims)
    strat_dict = {
        "platform": strategy.platform,
        "primary_angle": strategy.primary_angle,
        "core_message": strategy.core_message,
        "target_audience": strategy.target_audience,
        "tone": strategy.tone,
        "language": strategy.language,
    }
    messages = build_hooks_prompt(strat_dict, topic.title, research_context, count=req.count)
    hook_schema = copy.deepcopy(HookListOutput.model_json_schema())
    if "hooks" in hook_schema.get("properties", {}):
        hook_schema["properties"]["hooks"]["minItems"] = req.count
        hook_schema["properties"]["hooks"]["maxItems"] = req.count

    def _validate_hook_count(parsed_obj: BaseModel) -> None:
        out = parsed_obj  # type: ignore[assignment]
        actual = len(getattr(out, "hooks", []))
        if actual != req.count:
            raise ValueError(f"Expected exactly {req.count} hooks, got {actual}")

    parsed, _run = _execute_structured_llm(
        db,
        workspace_id=strategy.workspace_id,
        niche_id=strategy.niche_id,
        agent_name="studio_hooks",
        messages=messages,
        output_schema=HookListOutput,
        provider_name=req.provider,
        model_name=req.model,
        input_payload={"strategy_id": strategy.id, "count": req.count},
        provider_factory=provider_factory,
        cfg=cfg,
        schema_override=hook_schema,
        validator_cb=_validate_hook_count,
    )
    hooks_out: HookListOutput = parsed  # type: ignore[assignment]
    hooks = []
    seen_hook_ids: set[str] = set()
    for idx, h in enumerate(hooks_out.hooks, start=1):
        item = h.model_dump()
        hid = str(item.get("hook_id") or "").strip()
        if not hid or hid == "xxx" or hid in seen_hook_ids:
            hid = f"hook_{idx}"
        seen_hook_ids.add(hid)
        item["hook_id"] = hid
        hooks.append(item)
    strategy.hooks_payload = hooks
    if not strategy.selected_hook and hooks:
        strategy.selected_hook = hooks[0]
    strategy.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(strategy)
    return _to_strategy_read(strategy)


def regenerate_single_hook(
    db: Session,
    strategy_id: str,
    req: RegenerateHookRequest,
    user_id: str,
    provider_factory,
    cfg=settings,
) -> dict:
    strategy = _load_owned_strategy(db, strategy_id, user_id)
    hooks = list(strategy.hooks_payload or [])
    target_idx = next((i for i, h in enumerate(hooks) if h.get("hook_id") == req.hook_id), None)
    if target_idx is None:
        raise NotFoundError("HOOK_NOT_FOUND", "Hook not found on strategy")

    report, _topic, sources, claims = _load_authorized_research(
        db, strategy.research_report_id, user_id
    )
    research_context = build_research_context_text(report, sources, claims)
    strat_dict = {
        "platform": strategy.platform,
        "primary_angle": strategy.primary_angle,
        "core_message": strategy.core_message,
        "target_audience": strategy.target_audience,
        "tone": strategy.tone,
        "language": strategy.language,
    }
    messages = build_single_hook_prompt(
        strat_dict, hooks[target_idx], req.instruction, research_context
    )
    parsed, _run = _execute_structured_llm(
        db,
        workspace_id=strategy.workspace_id,
        niche_id=strategy.niche_id,
        agent_name="studio_hook_regen",
        messages=messages,
        output_schema=SingleHookOutput,
        provider_name=req.provider,
        model_name=req.model,
        input_payload={"strategy_id": strategy.id, "hook_id": req.hook_id},
        provider_factory=provider_factory,
        cfg=cfg,
    )
    hook_out: SingleHookOutput = parsed  # type: ignore[assignment]
    updated = hook_out.hook.model_dump()
    updated["hook_id"] = req.hook_id
    hooks[target_idx] = updated
    strategy.hooks_payload = hooks
    if (strategy.selected_hook or {}).get("hook_id") == req.hook_id:
        strategy.selected_hook = updated
    strategy.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(strategy)
    return _to_strategy_read(strategy)


def select_hook(db: Session, strategy_id: str, req: SelectHookRequest, user_id: str) -> dict:
    strategy = _load_owned_strategy(db, strategy_id, user_id)
    hooks = list(strategy.hooks_payload or [])
    found = next((h for h in hooks if h.get("hook_id") == req.hook_id), None)
    if found is None:
        raise NotFoundError("HOOK_NOT_FOUND", "Hook not found on strategy")
    strategy.selected_hook = found
    strategy.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(strategy)
    return _to_strategy_read(strategy)


# --- Step 5: Structured Script Generation & Versioning ---


def _next_version_number(db: Session, script_id: str) -> int:
    current_max = (
        db.query(func.max(ScriptVersion.version_number))
        .filter(ScriptVersion.script_id == script_id)
        .scalar()
    )
    return int(current_max or 0) + 1


def _compute_changed_section_ids(
    prev_sections: list[dict[str, Any]],
    next_sections: list[dict[str, Any]],
) -> list[str]:
    prev_map = {str(s.get("section_id")): s for s in prev_sections}
    next_map = {str(s.get("section_id")): s for s in next_sections}
    changed: list[str] = []
    for sid, sec in next_map.items():
        if sid not in prev_map or prev_map[sid] != sec:
            changed.append(sid)
    for sid in prev_map:
        if sid not in next_map and sid not in changed:
            changed.append(sid)
    return changed


def _create_version_snapshot_safe(
    db: Session,
    *,
    script: Script,
    change_summary: str,
    edit_source: str,
    restored_from_version: int | None = None,
    agent_run_id: str | None = None,
) -> ScriptVersion:
    """Create an immutable version snapshot safely under concurrent saves."""
    latest = (
        db.query(ScriptVersion)
        .filter(ScriptVersion.script_id == script.id)
        .order_by(ScriptVersion.version_number.desc())
        .first()
    )
    changed_ids = (
        _compute_changed_section_ids(latest.sections or [], script.active_sections or [])
        if latest is not None
        else [str(s.get("section_id")) for s in (script.active_sections or [])]
    )

    for _attempt in range(5):
        next_num = _next_version_number(db, script.id)
        version = ScriptVersion(
            workspace_id=script.workspace_id,
            script_id=script.id,
            version_number=next_num,
            title=script.title,
            sections=script.active_sections or [],
            quality_metadata=script.quality_metadata,
            source_warnings=script.source_warnings,
            change_summary=change_summary[:500],
            edit_source=edit_source,
            restored_from_version=restored_from_version,
            changed_section_ids=changed_ids,
            agent_run_id=agent_run_id,
        )
        db.add(version)
        try:
            db.flush()
            script.current_version_number = next_num
            db.commit()
            db.refresh(version)
            db.refresh(script)
            return version
        except IntegrityError:
            db.rollback()
            db.refresh(script)
    raise ConflictError("VERSION_CONFLICT", "Concurrent version creation conflict; please retry")


def create_queued_script(
    db: Session, req: CreateScriptRequest, user_id: str, cfg=settings
) -> dict:
    report, topic, _sources, _claims = _load_authorized_research(
        db, req.research_report_id, user_id
    )
    if report.status != "succeeded":
        raise InvalidInputError("Selected research report has not succeeded yet")

    strategy = (
        _load_owned_strategy(db, req.strategy_id, user_id) if req.strategy_id else None
    )
    if strategy is not None and strategy.research_report_id != report.id:
        raise InvalidInputError("Strategy does not match the selected research report")

    platform = req.platform or (strategy.platform if strategy else "youtube_long")
    rule = get_platform_rule(platform)
    content_format = req.content_format or (strategy.content_format if strategy else rule.default_format)
    duration = clamp_duration_for_platform(
        platform,
        req.target_duration_seconds or (strategy.target_duration_seconds if strategy else rule.duration_presets_seconds[0]),
    )
    audience = req.target_audience or (strategy.target_audience if strategy else "General audience")
    tone = req.tone or (strategy.tone if strategy else "Informative")
    language = req.language or (strategy.language if strategy else "English")
    objective = req.content_objective or (strategy.content_objective if strategy else "Educate clearly")

    chosen_hook = None
    if req.chosen_hook_id and strategy is not None:
        chosen_hook = next(
            (h for h in (strategy.hooks_payload or []) if h.get("hook_id") == req.chosen_hook_id),
            None,
        )
    if chosen_hook is None and req.chosen_hook_text:
        chosen_hook = {"hook_id": "custom", "hook_text": req.chosen_hook_text}
    if chosen_hook is None and strategy is not None:
        chosen_hook = strategy.selected_hook or (
            {"hook_id": "proposed", "hook_text": strategy.proposed_hook}
            if strategy.proposed_hook
            else None
        )

    payload = {
        "research_report_id": report.id,
        "strategy_id": strategy.id if strategy else None,
        "platform": platform,
        "content_format": content_format,
        "target_audience": audience,
        "target_duration_seconds": duration,
        "tone": tone,
        "language": language,
        "content_objective": objective,
        "cta_preference": req.cta_preference or (strategy.cta_preference if strategy else None),
        "custom_instructions": req.custom_instructions or (strategy.custom_instructions if strategy else None),
        "chosen_hook": chosen_hook,
        "provider": req.provider,
        "model": req.model,
    }
    key = _idempotency_key("script", payload, user_id, attempt=1)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    existing = (
        db.query(Script)
        .filter(
            Script.workspace_id == report.workspace_id,
            Script.idempotency_key == key,
            Script.created_at >= since,
            Script.status.in_(["queued", "running", "ready"]),
        )
        .order_by(Script.created_at.desc())
        .first()
    )
    if existing is not None:
        return _to_script_read(db, existing)

    provider_name = req.provider or cfg.llm_provider
    _enforce_daily_free_limit(db, report.workspace_id, provider_name, cfg)
    model_name = _model_for(provider_name, req.model, cfg)

    script = Script(
        workspace_id=report.workspace_id,
        niche_id=report.niche_id,
        topic_id=topic.id,
        research_report_id=report.id,
        strategy_id=strategy.id if strategy else None,
        title=f"{topic.title[:260]} ({rule.label})",
        platform=platform,
        content_format=content_format,
        language=language,
        target_audience=audience,
        tone=tone,
        target_duration_seconds=duration,
        content_objective=objective,
        current_version_number=0,
        revision=1,
        latest_edit_source="ai",
        status="queued",
        active_sections=[],
        chosen_hook=chosen_hook,
        input_payload=payload,
        provider=provider_name,
        model=model_name,
        attempt=1,
        idempotency_key=key,
    )
    db.add(script)
    db.commit()
    db.refresh(script)
    return _to_script_read(db, script)


def attach_script_task_id(db: Session, script_id: str, task_id: str) -> None:
    script = db.query(Script).filter(Script.id == script_id).first()
    if script is not None:
        script.celery_task_id = task_id
        db.commit()


def mark_failed_script(db: Session, script_id: str, code: str, message: str) -> None:
    script = db.query(Script).filter(Script.id == script_id).first()
    if script is not None and script.status != "ready":
        script.status = "failed"
        script.error_code = str(code)[:100]
        script.error_message = sanitize_error(Exception(message))[:1000]
        script.lease_expires_at = None
        script.updated_at = datetime.now(timezone.utc)
        db.commit()


def recover_stale_scripts(db: Session) -> int:
    now = datetime.now(timezone.utc)
    running = (
        db.query(Script)
        .filter(Script.status == "running", Script.lease_expires_at.isnot(None))
        .all()
    )
    count = 0
    for sc in running:
        lease = _as_utc(sc.lease_expires_at)
        if lease is not None and lease <= now:
            sc.status = "failed"
            sc.error_code = "WORKER_INTERRUPTED"
            sc.error_message = "Execution lease expired before completion"
            sc.lease_expires_at = None
            sc.updated_at = now
            count += 1
    if count:
        db.commit()
    return count


def _is_placeholder_text(value: str | None) -> bool:
    text = str(value or "").strip()
    lower = text.lower()
    if lower in {"", "str", "string", "...", "placeholder", "tbd"} or lower.startswith("str."):
        return True
    if text.startswith("<") and text.endswith(">") and len(text) < 80:
        return True
    return False


def _validate_storyboard_output(parsed_obj: BaseModel, *, section_count: int) -> None:
    sb_out: StoryboardOutput = parsed_obj  # type: ignore[assignment]
    min_scenes = max(1, min(section_count, 2))
    if len(sb_out.scenes) < min_scenes:
        raise ValueError(
            f"Storyboard must cover script sections with at least {min_scenes} scenes, got {len(sb_out.scenes)}"
        )
    for idx, sc in enumerate(sb_out.scenes, start=1):
        if (
            _is_placeholder_text(sc.scene_purpose)
            or _is_placeholder_text(sc.visual_concept)
            or _is_placeholder_text(sc.narration_excerpt)
        ):
            raise ValueError(
                f"Scene {idx} contains placeholder text; write concrete visual storyboard instructions"
            )


def _validate_metadata_output(parsed_obj: BaseModel) -> None:
    meta_out: PlatformMetadataOutput = parsed_obj  # type: ignore[assignment]
    if _is_placeholder_text(meta_out.description):
        raise ValueError("Metadata description cannot be placeholder text")
    if any(_is_placeholder_text(t) for t in meta_out.title_options):
        raise ValueError("Metadata title_options cannot contain placeholder text")
    if any(_is_placeholder_text(c) for c in meta_out.captions):
        raise ValueError("Metadata captions cannot contain placeholder text")


def _validate_generated_script(
    parsed_obj: BaseModel,
    *,
    rule,
    target_duration_seconds: int,
    supported_claim_ids: set[str],
    valid_source_ids: set[str],
) -> None:
    out: ScriptGenerationOutput = parsed_obj  # type: ignore[assignment]
    if _is_placeholder_text(out.title):
        raise ValueError("Script title cannot be a placeholder token like 'str'")
    if len(out.sections) < rule.min_sections:
        expected_flow = ", ".join(rule.expected_section_flow[: rule.min_sections])
        raise ValueError(
            f"Script for {rule.label} requires at least {rule.min_sections} distinct sections "
            f"(recommended: {expected_flow}), got {len(out.sections)}"
        )

    total_words = 0
    planned_seconds = 0
    matched_supported: set[str] = set()
    matched_sources: set[str] = set()

    for idx, sec in enumerate(out.sections, start=1):
        if (
            _is_placeholder_text(sec.heading)
            or _is_placeholder_text(sec.narration_text)
            or _is_placeholder_text(sec.visual_direction)
        ):
            raise ValueError(
                f"Section {idx} contains placeholder text ('str'/'...'); write real script content"
            )
        sec_words = len(sec.narration_text.split())
        if sec_words < 4:
            raise ValueError(f"Section {idx} narration is too brief ({sec_words} words); write complete sentences")
        total_words += sec_words
        planned_seconds += int(sec.estimated_duration_seconds)
        for cid in sec.claim_ids:
            if str(cid) in supported_claim_ids:
                matched_supported.add(str(cid))
        for sid in sec.source_ids:
            if str(sid) in valid_source_ids:
                matched_sources.add(str(sid))

    min_words = max(25, min(75, int(target_duration_seconds * 0.5)))
    if total_words < min_words:
        raise ValueError(
            f"Script narration is too short ({total_words} words) for a {target_duration_seconds}s target; "
            f"write at least {min_words} words across {rule.min_sections}+ sections"
        )

    min_planned = max(15, int(target_duration_seconds * 0.4))
    max_planned = max(target_duration_seconds + 60, int(target_duration_seconds * 2.2))
    if planned_seconds < min_planned or planned_seconds > max_planned:
        raise ValueError(
            f"Total section durations ({planned_seconds}s) do not fit {target_duration_seconds}s target "
            f"(expected {min_planned}s-{max_planned}s)"
        )

    if supported_claim_ids and not matched_supported:
        sample_claims = ", ".join(sorted(supported_claim_ids)[:5])
        raise ValueError(
            "Factual script sections must cite at least one valid supported claim_id from the research report "
            f"(allowed: {sample_claims})"
        )
    if valid_source_ids and not matched_sources:
        sample_sources = ", ".join(sorted(valid_source_ids)[:5])
        raise ValueError(
            "Factual script sections must cite at least one valid source_id from the research report "
            f"(allowed: {sample_sources})"
        )


def execute_script(
    db: Session, script_id: str, user_id: str, provider_factory, cfg=settings
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    if script.status == "ready":
        return _to_script_read(db, script, include_children=True)
    if script.status == "running":
        lease = _as_utc(script.lease_expires_at)
        if lease is not None and lease <= datetime.now(timezone.utc):
            mark_failed_script(db, script.id, "WORKER_INTERRUPTED", "Execution lease expired")
            db.refresh(script)
        return _to_script_read(db, script)

    now = datetime.now(timezone.utc)
    script.status = "running"
    script.error_code = None
    script.error_message = None
    script.lease_expires_at = now + timedelta(seconds=max(1, cfg.worker_task_time_limit))
    script.updated_at = now
    db.commit()
    db.refresh(script)

    try:
        report, topic, sources, claims = _load_authorized_research(
            db, script.research_report_id, user_id
        )
        strategy = (
            db.query(ContentStrategy).filter(ContentStrategy.id == script.strategy_id).first()
            if script.strategy_id
            else None
        )
        strat_summary = (
            {
                "primary_angle": strategy.primary_angle,
                "core_message": strategy.core_message,
                "narrative_direction": strategy.narrative_direction,
                "differentiation": strategy.differentiation,
                "suggested_cta": strategy.suggested_cta,
            }
            if strategy is not None
            else None
        )
        hook_text = (script.chosen_hook or {}).get("hook_text")
        research_context = build_research_context_text(report, sources, claims)
        supported_claim_ids_list = [str(c.id) for c in claims if c.claim_type == "supported"]
        valid_source_ids_list = [str(s.id) for s in sources]
        supported_claim_set = set(supported_claim_ids_list)
        valid_source_set = set(valid_source_ids_list)
        rule = get_platform_rule(script.platform)

        payload = dict(script.input_payload or {})
        payload.setdefault("platform", script.platform)
        payload.setdefault("target_duration_seconds", script.target_duration_seconds)
        messages = build_script_prompt(
            payload,
            strat_summary,
            hook_text,
            topic.title,
            research_context,
            supported_claim_ids=supported_claim_ids_list,
            valid_source_ids=valid_source_ids_list,
        )
        script_schema = copy.deepcopy(ScriptGenerationOutput.model_json_schema())
        if "sections" in script_schema.get("properties", {}):
            script_schema["properties"]["sections"]["minItems"] = rule.min_sections

        parsed, run = _execute_structured_llm(
            db,
            workspace_id=script.workspace_id,
            niche_id=script.niche_id,
            agent_name="studio_script",
            messages=messages,
            output_schema=ScriptGenerationOutput,
            provider_name=payload.get("provider"),
            model_name=payload.get("model"),
            input_payload=payload,
            provider_factory=provider_factory,
            cfg=cfg,
            schema_override=script_schema,
            validator_cb=lambda obj: _validate_generated_script(
                obj,
                rule=rule,
                target_duration_seconds=int(script.target_duration_seconds),
                supported_claim_ids=supported_claim_set,
                valid_source_ids=valid_source_set,
            ),
        )
        out: ScriptGenerationOutput = parsed  # type: ignore[assignment]
        raw_sections = []
        seen_ids: set[str] = set()
        for idx, sec in enumerate(out.sections, start=1):
            item = sec.model_dump()
            sid = str(item.get("section_id") or f"sec_{idx}")
            if sid in seen_ids:
                sid = f"sec_{idx}"
            seen_ids.add(sid)
            item["section_id"] = sid
            item["edit_source"] = "ai"
            raw_sections.append(item)

        grounded_sections, quality_meta, source_warnings = evaluate_script_grounding(
            raw_sections, report, sources, claims, out.quality_assessment.model_dump()
        )
        script.title = out.title
        script.active_sections = grounded_sections
        script.quality_metadata = quality_meta
        script.source_warnings = source_warnings
        script.provider = run.provider
        script.model = run.model
        script.agent_run_id = run.id
        script.status = "ready"
        script.latest_edit_source = "ai"
        script.lease_expires_at = None
        script.revision = int(script.revision) + 1
        script.updated_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(script)

        _create_version_snapshot_safe(
            db,
            script=script,
            change_summary="Initial AI-generated research-grounded draft",
            edit_source="ai",
            agent_run_id=run.id,
        )
        return _to_script_read(db, script, include_children=True)
    except AIError as exc:
        mark_failed_script(db, script.id, exc.code, exc.message)
        db.refresh(script)
        return _to_script_read(db, script)
    except Exception as exc:
        mark_failed_script(db, script.id, "INTERNAL_ERROR", sanitize_error(exc))
        db.refresh(script)
        return _to_script_read(db, script)


def prepare_script_retry(db: Session, script_id: str, user_id: str, cfg=settings) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    if script.status != "failed" or script.attempt >= MAX_SCRIPT_ATTEMPTS:
        raise InvalidInputError("Script is not eligible for retry")
    payload = dict(script.input_payload or {})
    key = _idempotency_key("script", payload, user_id, attempt=script.attempt + 1)
    new_script = Script(
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        topic_id=script.topic_id,
        research_report_id=script.research_report_id,
        strategy_id=script.strategy_id,
        title=script.title,
        platform=script.platform,
        content_format=script.content_format,
        language=script.language,
        target_audience=script.target_audience,
        tone=script.tone,
        target_duration_seconds=script.target_duration_seconds,
        content_objective=script.content_objective,
        current_version_number=0,
        revision=1,
        latest_edit_source="ai",
        status="queued",
        active_sections=[],
        chosen_hook=script.chosen_hook,
        input_payload=payload,
        provider=script.provider,
        model=script.model,
        attempt=script.attempt + 1,
        retry_of_id=script.id,
        idempotency_key=key,
    )
    db.add(new_script)
    db.commit()
    db.refresh(new_script)
    return _to_script_read(db, new_script)


def list_scripts(
    db: Session,
    workspace_ids: list[str],
    niche_id: str | None = None,
    topic_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict]:
    if not workspace_ids:
        return []
    q = db.query(Script).filter(Script.workspace_id.in_(workspace_ids))
    if niche_id:
        q = q.filter(Script.niche_id == niche_id)
    if topic_id:
        q = q.filter(Script.topic_id == topic_id)
    rows = q.order_by(Script.created_at.desc()).limit(min(max(limit, 1), 100)).offset(max(offset, 0)).all()
    return [_to_script_read(db, r) for r in rows]


def get_script_detail(db: Session, script_id: str, user_id: str) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    return _to_script_read(db, script, include_children=True)


# --- Step 8: Editing & Targeted Section Regeneration ---


def _reground_and_save_script(
    db: Session,
    script: Script,
    user_id: str,
    *,
    sections: list[dict[str, Any]],
    edit_source: str,
) -> dict:
    report, _topic, sources, claims = _load_authorized_research(
        db, script.research_report_id, user_id
    )
    grounded, quality_meta, warnings = evaluate_script_grounding(
        sections, report, sources, claims, script.quality_metadata
    )
    script.active_sections = grounded
    script.quality_metadata = quality_meta
    script.source_warnings = warnings
    script.latest_edit_source = edit_source
    script.revision = int(script.revision) + 1
    script.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(script)
    return _to_script_read(db, script, include_children=True)


def update_script(db: Session, script_id: str, req: ScriptUpdateRequest, user_id: str) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    _check_revision(script, req.expected_revision)

    if req.title is not None:
        script.title = req.title
    if req.target_audience is not None:
        script.target_audience = req.target_audience
    if req.tone is not None:
        script.tone = req.tone
    if req.language is not None:
        script.language = req.language
    if req.content_objective is not None:
        script.content_objective = req.content_objective

    sections = list(script.active_sections or [])
    if req.sections is not None:
        seen: set[str] = set()
        validated_sections: list[dict[str, Any]] = []
        for idx, sec in enumerate(req.sections, start=1):
            sid = str(sec.get("section_id") or "").strip()
            if not sid or sid in seen:
                raise InvalidInputError("Every script section must have a unique section_id")
            seen.add(sid)
            item = dict(sec)
            item["edit_source"] = "manual"
            validated_sections.append(item)
        sections = validated_sections
    elif req.section_order is not None:
        sec_map = {str(s.get("section_id")): s for s in sections}
        if set(req.section_order) != set(sec_map.keys()) or len(req.section_order) != len(sections):
            raise InvalidInputError("section_order must contain exact existing section_ids")
        sections = [sec_map[sid] for sid in req.section_order]

    return _reground_and_save_script(
        db, script, user_id, sections=sections, edit_source="manual"
    )


def edit_section(
    db: Session,
    script_id: str,
    section_id: str,
    req: SectionEditRequest,
    user_id: str,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    _check_revision(script, req.expected_revision)
    sections = [dict(s) for s in (script.active_sections or [])]
    idx = next((i for i, s in enumerate(sections) if str(s.get("section_id")) == section_id), None)
    if idx is None:
        raise NotFoundError("SECTION_NOT_FOUND", "Script section not found")

    target = dict(sections[idx])
    updates = req.model_dump(exclude_unset=True, exclude={"expected_revision"})
    for field, val in updates.items():
        target[field] = val
    target["edit_source"] = "manual"
    sections[idx] = target

    edit_src = "mixed" if script.latest_edit_source == "ai" else "manual"
    return _reground_and_save_script(db, script, user_id, sections=sections, edit_source=edit_src)


def regenerate_section(
    db: Session,
    script_id: str,
    section_id: str,
    req: SectionRegenerateRequest,
    user_id: str,
    provider_factory,
    cfg=settings,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    _check_revision(script, req.expected_revision)
    sections = [dict(s) for s in (script.active_sections or [])]
    idx = next((i for i, s in enumerate(sections) if str(s.get("section_id")) == section_id), None)
    if idx is None:
        raise NotFoundError("SECTION_NOT_FOUND", "Script section not found")

    report, _topic, sources, claims = _load_authorized_research(
        db, script.research_report_id, user_id
    )
    research_context = build_research_context_text(report, sources, claims)
    surrounding = "\n".join(
        f"[{s.get('section_id')}] ({s.get('section_type')}): {str(s.get('narration_text', ''))[:200]}"
        for i, s in enumerate(sections)
        if i != idx
    )
    script_meta = {
        "title": script.title,
        "platform": script.platform,
        "content_format": script.content_format,
        "target_audience": script.target_audience,
        "tone": req.tone or script.tone,
        "language": script.language,
    }
    messages = build_section_regen_prompt(
        script_meta,
        sections[idx],
        surrounding,
        req.action,
        req.tone,
        req.instructions,
        research_context,
    )
    parsed, _run = _execute_structured_llm(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name=f"studio_section_{req.action}",
        messages=messages,
        output_schema=SectionRewriteOutput,
        provider_name=req.provider,
        model_name=req.model,
        input_payload={"script_id": script.id, "section_id": section_id, "action": req.action},
        provider_factory=provider_factory,
        cfg=cfg,
    )
    rewritten: SectionRewriteOutput = parsed  # type: ignore[assignment]
    updated_sec = rewritten.section.model_dump()
    updated_sec["section_id"] = section_id
    updated_sec["edit_source"] = "ai"
    # Replace ONLY the targeted section; keep all other sections intact.
    sections[idx] = updated_sec

    edit_src = "mixed" if script.latest_edit_source in ("manual", "mixed") else "ai"
    return _reground_and_save_script(db, script, user_id, sections=sections, edit_source=edit_src)


# --- Step 6: Storyboard Generation & Editing ---


def generate_storyboard(
    db: Session,
    script_id: str,
    req: GenerateStoryboardRequest,
    user_id: str,
    provider_factory,
    cfg=settings,
) -> list[dict]:
    script = _load_owned_script(db, script_id, user_id)
    sections = list(script.active_sections or [])
    if not sections:
        raise InvalidInputError("Script has no sections to storyboard")

    valid_section_ids = [str(s.get("section_id")) for s in sections]
    messages = build_storyboard_prompt(script.title, script.platform, sections)
    sb_schema = copy.deepcopy(StoryboardOutput.model_json_schema())
    min_scenes = max(1, min(len(sections), 2))
    if "scenes" in sb_schema.get("properties", {}):
        sb_schema["properties"]["scenes"]["minItems"] = max(1, min(len(sections), 3))
    parsed, _run = _execute_structured_llm(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name="studio_storyboard",
        messages=messages,
        output_schema=StoryboardOutput,
        provider_name=req.provider,
        model_name=req.model,
        input_payload={"script_id": script.id, "version": script.current_version_number},
        provider_factory=provider_factory,
        cfg=cfg,
        schema_override=sb_schema,
        validator_cb=lambda obj: _validate_storyboard_output(obj, section_count=len(sections)),
    )
    sb_out: StoryboardOutput = parsed  # type: ignore[assignment]

    # Replace existing scenes cleanly and normalize deterministic ordering + section linkage.
    db.query(StoryboardScene).filter(StoryboardScene.script_id == script.id).delete(
        synchronize_session=False
    )
    created: list[StoryboardScene] = []
    for idx, sc in enumerate(sb_out.scenes, start=1):
        sec_id = sc.section_id if sc.section_id in valid_section_ids else valid_section_ids[min(idx - 1, len(valid_section_ids) - 1)]
        row = StoryboardScene(
            workspace_id=script.workspace_id,
            script_id=script.id,
            script_version_number=script.current_version_number,
            scene_number=idx,
            section_id=sec_id,
            scene_purpose=sc.scene_purpose,
            narration_excerpt=sc.narration_excerpt,
            visual_concept=sc.visual_concept,
            shot_type=sc.shot_type,
            camera_movement=sc.camera_movement,
            on_screen_text=sc.on_screen_text,
            transition=sc.transition,
            estimated_duration_seconds=sc.estimated_duration_seconds,
            stock_keywords=sc.stock_keywords,
            image_prompt=sc.image_prompt,
            edit_source="ai",
        )
        db.add(row)
        created.append(row)
    db.commit()
    for row in created:
        db.refresh(row)
    return [_to_scene_read(r) for r in created]


def edit_storyboard_scene(
    db: Session,
    script_id: str,
    scene_id: str,
    req: StoryboardSceneEditRequest,
    user_id: str,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    scene = (
        db.query(StoryboardScene)
        .filter(StoryboardScene.id == scene_id, StoryboardScene.script_id == script.id)
        .first()
    )
    if scene is None:
        raise NotFoundError("SCENE_NOT_FOUND", "Storyboard scene not found")
    for field, val in req.model_dump(exclude_unset=True).items():
        setattr(scene, field, val)
    scene.edit_source = "manual"
    scene.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(scene)
    return _to_scene_read(scene)


def reorder_storyboard_scenes(
    db: Session,
    script_id: str,
    req: StoryboardReorderRequest,
    user_id: str,
) -> list[dict]:
    script = _load_owned_script(db, script_id, user_id)
    scenes = (
        db.query(StoryboardScene)
        .filter(StoryboardScene.script_id == script.id)
        .all()
    )
    scene_map = {sc.id: sc for sc in scenes}
    if set(req.scene_ids) != set(scene_map.keys()) or len(req.scene_ids) != len(scenes):
        raise InvalidInputError("scene_ids must match all existing storyboard scenes")
    for idx, sid in enumerate(req.scene_ids, start=1):
        scene_map[sid].scene_number = idx
        scene_map[sid].updated_at = datetime.now(timezone.utc)
    db.commit()
    ordered = sorted(scenes, key=lambda s: s.scene_number)
    return [_to_scene_read(s) for s in ordered]


def regenerate_storyboard_scene(
    db: Session,
    script_id: str,
    scene_id: str,
    req: RegenerateSceneRequest,
    user_id: str,
    provider_factory,
    cfg=settings,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    scene = (
        db.query(StoryboardScene)
        .filter(StoryboardScene.id == scene_id, StoryboardScene.script_id == script.id)
        .first()
    )
    if scene is None:
        raise NotFoundError("SCENE_NOT_FOUND", "Storyboard scene not found")

    section = next(
        (s for s in (script.active_sections or []) if str(s.get("section_id")) == scene.section_id),
        None,
    )
    messages = build_single_scene_prompt(
        script.title, script.platform, _to_scene_read(scene), section, req.instructions
    )
    parsed, _run = _execute_structured_llm(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name="studio_scene_regen",
        messages=messages,
        output_schema=SingleSceneOutput,
        provider_name=req.provider,
        model_name=req.model,
        input_payload={"script_id": script.id, "scene_id": scene_id},
        provider_factory=provider_factory,
        cfg=cfg,
    )
    sc_out: SingleSceneOutput = parsed  # type: ignore[assignment]
    sc = sc_out.scene
    scene.scene_purpose = sc.scene_purpose
    scene.narration_excerpt = sc.narration_excerpt
    scene.visual_concept = sc.visual_concept
    scene.shot_type = sc.shot_type
    scene.camera_movement = sc.camera_movement
    scene.on_screen_text = sc.on_screen_text
    scene.transition = sc.transition
    scene.estimated_duration_seconds = sc.estimated_duration_seconds
    scene.stock_keywords = sc.stock_keywords
    scene.image_prompt = sc.image_prompt
    scene.edit_source = "ai"
    scene.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(scene)
    return _to_scene_read(scene)


# --- Step 7: Platform Metadata ---


def generate_metadata(
    db: Session,
    script_id: str,
    req: GenerateMetadataRequest,
    user_id: str,
    provider_factory,
    cfg=settings,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    sections = list(script.active_sections or [])
    if not sections:
        raise InvalidInputError("Script has no sections to derive metadata from")

    messages = build_metadata_prompt(
        script.title, script.platform, script.tone, script.language, sections
    )
    parsed, _run = _execute_structured_llm(
        db,
        workspace_id=script.workspace_id,
        niche_id=script.niche_id,
        agent_name="studio_metadata",
        messages=messages,
        output_schema=PlatformMetadataOutput,
        provider_name=req.provider,
        model_name=req.model,
        input_payload={"script_id": script.id, "platform": script.platform},
        provider_factory=provider_factory,
        cfg=cfg,
        validator_cb=_validate_metadata_output,
    )
    meta_out: PlatformMetadataOutput = parsed  # type: ignore[assignment]
    chapters = compute_chapters_from_sections(script.platform, sections)

    existing = (
        db.query(ContentMetadata).filter(ContentMetadata.script_id == script.id).first()
    )
    if existing is None:
        existing = ContentMetadata(
            workspace_id=script.workspace_id,
            script_id=script.id,
            platform=script.platform,
        )
        db.add(existing)

    existing.platform = script.platform
    existing.title_options = meta_out.title_options
    existing.description = meta_out.description
    existing.opening_summary = meta_out.opening_summary
    existing.captions = meta_out.captions
    existing.chapters = chapters
    existing.hashtags = meta_out.hashtags
    existing.keywords = meta_out.keywords
    existing.cta_text = meta_out.cta_text
    existing.pinned_comment = meta_out.pinned_comment
    existing.edit_source = "ai"
    existing.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(existing)
    return _to_metadata_read(existing)  # type: ignore[return-value]


def edit_metadata(
    db: Session,
    script_id: str,
    req: MetadataEditRequest,
    user_id: str,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    existing = (
        db.query(ContentMetadata).filter(ContentMetadata.script_id == script.id).first()
    )
    if existing is None:
        existing = ContentMetadata(
            workspace_id=script.workspace_id,
            script_id=script.id,
            platform=script.platform,
            title_options=[script.title],
        )
        db.add(existing)
    for field, val in req.model_dump(exclude_unset=True).items():
        setattr(existing, field, val)
    existing.edit_source = "manual"
    existing.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(existing)
    return _to_metadata_read(existing)  # type: ignore[return-value]


# --- Step 9: Script Versioning, Comparison & Restoration ---


def save_version(
    db: Session,
    script_id: str,
    req: SaveVersionRequest,
    user_id: str,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    _check_revision(script, req.expected_revision)
    version = _create_version_snapshot_safe(
        db,
        script=script,
        change_summary=req.change_summary or "Manual save",
        edit_source=script.latest_edit_source or "manual",
    )
    return _to_version_read(version)


def list_versions(db: Session, script_id: str, user_id: str) -> list[dict]:
    script = _load_owned_script(db, script_id, user_id)
    rows = (
        db.query(ScriptVersion)
        .filter(ScriptVersion.script_id == script.id)
        .order_by(ScriptVersion.version_number.desc())
        .all()
    )
    return [_to_version_read(v) for v in rows]


def get_version(db: Session, script_id: str, version_number: int, user_id: str) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    version = (
        db.query(ScriptVersion)
        .filter(
            ScriptVersion.script_id == script.id,
            ScriptVersion.version_number == version_number,
        )
        .first()
    )
    if version is None:
        raise NotFoundError("VERSION_NOT_FOUND", "Script version not found")
    return _to_version_read(version)


def compare_versions(
    db: Session,
    script_id: str,
    from_version: int,
    to_version: int,
    user_id: str,
) -> dict:
    v_from = get_version(db, script_id, from_version, user_id)
    v_to = get_version(db, script_id, to_version, user_id)

    from_map = {str(s.get("section_id")): s for s in v_from["sections"]}
    to_map = {str(s.get("section_id")): s for s in v_to["sections"]}
    section_diffs: list[dict] = []
    for sid, sec in to_map.items():
        if sid not in from_map:
            section_diffs.append({"section_id": sid, "change": "added", "to": sec})
        elif from_map[sid] != sec:
            section_diffs.append(
                {"section_id": sid, "change": "modified", "from": from_map[sid], "to": sec}
            )
    for sid, sec in from_map.items():
        if sid not in to_map:
            section_diffs.append({"section_id": sid, "change": "removed", "from": sec})

    return {
        "script_id": script_id,
        "from_version": from_version,
        "to_version": to_version,
        "title_changed": v_from["title"] != v_to["title"],
        "from_title": v_from["title"],
        "to_title": v_to["title"],
        "section_diffs": section_diffs,
    }


def restore_version(
    db: Session,
    script_id: str,
    version_number: int,
    user_id: str,
) -> dict:
    script = _load_owned_script(db, script_id, user_id)
    target = (
        db.query(ScriptVersion)
        .filter(
            ScriptVersion.script_id == script.id,
            ScriptVersion.version_number == version_number,
        )
        .first()
    )
    if target is None:
        raise NotFoundError("VERSION_NOT_FOUND", "Script version not found")

    script.title = target.title
    script.active_sections = list(target.sections or [])
    script.quality_metadata = target.quality_metadata
    script.source_warnings = target.source_warnings
    script.latest_edit_source = "restored"
    script.status = "ready"
    script.revision = int(script.revision) + 1
    script.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(script)

    _create_version_snapshot_safe(
        db,
        script=script,
        change_summary=f"Restored from version {version_number}",
        edit_source="restored",
        restored_from_version=version_number,
    )
    return _to_script_read(db, script, include_children=True)
