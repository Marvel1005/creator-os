import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.ai.exceptions import (
    AIError,
    InvalidInputError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)
from app.ai.graphs.idea_graph import build_idea_graph
from app.ai.providers.base import sanitize_error
from app.ai.schemas.agent_output import AgentResult, IdeaGenerationRequest
from app.ai.services import llm_service
from app.ai.services.usage_service import daily_run_count
from app.ai.utils.cost import estimate_cost
from app.config import settings
from app.errors import NotFoundError
from app.models.user import Niche, Workspace
from app.repositories import agent_run_repository as runs

MAX_ATTEMPTS = 2
_FALLBACK_ERROR_CODES = {"PROVIDER_RATE_LIMITED", "PROVIDER_UNAVAILABLE", "PROVIDER_TIMEOUT"}


def _to_result(run) -> AgentResult:
    return AgentResult(
        run_id=run.id,
        agent_name=run.agent_name,
        status=run.status,
        task_id=run.celery_task_id,
        output=run.output_payload,
        error_code=run.error_code,
        error_message=run.error_message,
        provider=run.provider,
        model=run.model,
        input_tokens=run.input_tokens,
        output_tokens=run.output_tokens,
        total_tokens=run.total_tokens,
        estimated_cost=float(run.estimated_cost or 0),
        actual_cost=float(run.actual_cost) if run.actual_cost is not None else None,
        duration_ms=run.duration_ms,
    )


def _validate_scope(db: Session, request: IdeaGenerationRequest, user_id: str) -> None:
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


def _idempotency_key(request: IdeaGenerationRequest, user_id: str, attempt: int) -> str:
    canonical = json.dumps(
        {
            "user_id": user_id,
            "workspace_id": request.workspace_id,
            "niche_id": request.niche_id,
            "payload": request.model_dump(),
            "attempt": attempt,
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _model_for(provider_name: str, request_model: str | None, cfg) -> str:
    name = (provider_name or "").lower()
    if request_model:
        return request_model
    if name == "gemini":
        return cfg.gemini_model
    if name == "ollama":
        return cfg.ollama_model
    if name == "groq":
        return cfg.groq_model
    if name == "openrouter":
        return cfg.openrouter_model
    if name == "cerebras":
        return cfg.cerebras_model
    if name == "openai_compat":
        return cfg.openai_compat_model or "openai-compat"
    return "mock-model"


def _enforce_daily_free_limit(db: Session, workspace_id: str, provider_name: str, cfg) -> None:
    if (provider_name or "").lower() == "mock":
        return
    limit = int(getattr(cfg, "free_tier_daily_run_limit", 0) or 0)
    if limit > 0 and daily_run_count(db, workspace_id) >= limit:
        raise ProviderRateLimitError(
            f"Daily run limit ({limit}) reached for this workspace"
        )


def _candidate_providers(request, provider_factory, cfg) -> list:
    primary = provider_factory(request.provider, request.model)
    candidates = [primary]
    for name in cfg.fallback_provider_list():
        if name == primary.name:
            continue
        try:
            fb = provider_factory(name, None)
        except ProviderUnavailableError:
            continue
        if not fb.capabilities.paid and fb.is_enabled():
            candidates.append(fb)
    return candidates


def _run_graph(db: Session, run, request, provider_factory, cfg) -> AgentResult:
    try:
        candidates = _candidate_providers(request, provider_factory, cfg)
        last_state: dict = {}

        for index, provider in enumerate(candidates):
            last_state = {}

            def generate(messages, model_config, _provider=provider):
                input_chars = sum(len(m.content) for m in messages)
                estimated = estimate_cost(_provider.name, _provider.model, input_chars, cfg=cfg)
                return llm_service.generate(
                    db,
                    _provider,
                    messages,
                    model_config,
                    run_id=run.id,
                    estimated_cost=estimated,
                    cfg=cfg,
                    workspace_id=run.workspace_id,
                )

            def persist_cb(state: dict) -> None:
                last_state.update(state)

            graph = build_idea_graph(
                generate=generate,
                persist_cb=persist_cb,
                max_corrections=cfg.llm_max_correction_attempts,
                max_prompt_chars=cfg.llm_max_prompt_chars,
            )
            graph.invoke({"request": request.model_dump(), "correction_attempts": 0, "status": "running"})

            error_code = last_state.get("error_code")
            has_more = index < len(candidates) - 1
            if error_code in _FALLBACK_ERROR_CODES and has_more:
                continue

            run.provider = provider.name
            run.model = provider.model
            break

        usage = last_state.get("usage") or {}
        duration = int(last_state.get("duration_ms") or 0)
        if last_state.get("error_code") or last_state.get("needs_correction"):
            runs.finish_failure(
                db,
                run,
                error_code=str(last_state.get("error_code") or "STRUCTURED_OUTPUT_ERROR"),
                error_message=str(last_state.get("error_message") or "Invalid output"),
                usage=usage,
                duration_ms=duration,
            )
        else:
            runs.finish_success(
                db,
                run,
                output=last_state.get("output") or {},
                usage=usage,
                duration_ms=duration,
            )
        db.refresh(run)
        return _to_result(run)
    except AIError as exc:
        runs.finish_failure(db, run, error_code=exc.code, error_message=exc.message)
        return _to_result(run)
    except Exception as exc:
        runs.finish_failure(
            db, run, error_code="INTERNAL_ERROR", error_message=sanitize_error(exc)
        )
        return _to_result(run)


def _create_run(db, request, user_id, provider_name, model_name, attempt, retry_of_id, status, key):
    return runs.create_run(
        db,
        workspace_id=request.workspace_id,
        niche_id=request.niche_id,
        agent_name="idea_generation",
        provider=provider_name,
        model=model_name,
        input_payload=request.model_dump(),
        attempt=attempt,
        retry_of_id=retry_of_id,
        status=status,
        idempotency_key=key,
    )


def create_queued_run(
    db: Session, request: IdeaGenerationRequest, user_id: str, cfg=settings
) -> AgentResult:
    """Create a persisted queued run; reuse an equivalent recent run if present."""
    _validate_scope(db, request, user_id)
    key = _idempotency_key(request, user_id, attempt=1)
    since = datetime.now(timezone.utc) - timedelta(seconds=cfg.idempotency_window_seconds)
    existing = runs.get_recent_by_idempotency_key(db, request.workspace_id, key, since)
    if existing is not None:
        return _to_result(existing)
    provider_name = request.provider or cfg.llm_provider
    _enforce_daily_free_limit(db, request.workspace_id, provider_name, cfg)
    run = _create_run(
        db, request, user_id, provider_name, _model_for(provider_name, request.model, cfg),
        attempt=1, retry_of_id=None, status="queued", key=key,
    )
    return _to_result(run)


def attach_task_id(db: Session, run_id: str, task_id: str) -> None:
    run = runs.get_run(db, run_id)
    if run is not None:
        run.celery_task_id = task_id
        db.commit()
        db.refresh(run)


def recover_stale_runs(db: Session) -> int:
    return runs.recover_stale_runs(db)


def execute_run(db: Session, run_id: str, provider_factory, cfg=settings) -> AgentResult:
    """Execute one persisted run. Already-succeeded runs are never regenerated."""
    run = runs.get_run(db, run_id)
    if run is None:
        raise NotFoundError("AGENT_RUN_NOT_FOUND", "Agent run not found")
    # A succeeded OR active-lease running run must never trigger another provider
    # call: broker redelivery and Celery retries must not duplicate generation.
    if run.status == "succeeded":
        return _to_result(run)
    if run.status == "running":
        if runs.is_lease_expired(run):
            runs.finish_failure(
                db,
                run,
                error_code="WORKER_INTERRUPTED",
                error_message="Execution lease expired before completion",
            )
        return _to_result(run)
    request = IdeaGenerationRequest.model_validate(run.input_payload)
    if run.status == "queued":
        runs.mark_running(db, run, lease_seconds=cfg.worker_task_time_limit)
    return _run_graph(db, run, request, provider_factory, cfg)


def mark_failed_run(db: Session, run_id: str, code: str, message: str) -> None:
    run = runs.get_run(db, run_id)
    if run is not None and run.status != "succeeded":
        runs.finish_failure(db, run, error_code=code, error_message=sanitize_error(Exception(message)))


def prepare_retry(db: Session, run_id: str, user_id: str, cfg=settings) -> AgentResult:
    """Create a new queued run for a failed run; never re-enqueue a succeeded one."""
    run = runs.get_run(db, run_id)
    if run is None:
        raise NotFoundError("AGENT_RUN_NOT_FOUND", "Agent run not found")
    workspace = (
        db.query(Workspace)
        .filter(Workspace.id == run.workspace_id, Workspace.owner_id == user_id)
        .first()
    )
    if workspace is None:
        raise NotFoundError("AGENT_RUN_NOT_FOUND", "Agent run not found")
    if run.status != "failed" or run.attempt >= MAX_ATTEMPTS:
        raise InvalidInputError("Run is not eligible for retry")
    try:
        request = IdeaGenerationRequest.model_validate(run.input_payload)
    except Exception as exc:
        raise InvalidInputError(f"Stored request is invalid: {sanitize_error(exc, 200)}") from exc
    key = _idempotency_key(request, user_id, attempt=run.attempt + 1)
    return _to_result(
        _create_run(
            db, request, user_id, run.provider, run.model,
            attempt=run.attempt + 1, retry_of_id=run.id, status="queued", key=key,
        )
    )


def generate_ideas(
    db: Session, request: IdeaGenerationRequest, user_id: str, provider_factory, cfg=settings
) -> AgentResult:
    """Legacy synchronous path, retained for compatibility and explicit use."""
    _validate_scope(db, request, user_id)
    provider_name = request.provider or cfg.llm_provider
    _enforce_daily_free_limit(db, request.workspace_id, provider_name, cfg)
    run = _create_run(
        db, request, user_id, provider_name, _model_for(provider_name, request.model, cfg),
        attempt=1, retry_of_id=None, status="running",
        key=_idempotency_key(request, user_id, attempt=1),
    )
    return _run_graph(db, run, request, provider_factory, cfg)


def retry_run(
    db: Session, run_id: str, user_id: str, provider_factory, cfg=settings
) -> AgentResult:
    prepared = prepare_retry(db, run_id, user_id, cfg)
    return execute_run(db, prepared.run_id, provider_factory, cfg)
