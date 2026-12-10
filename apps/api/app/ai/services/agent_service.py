from sqlalchemy.orm import Session

from app.ai.exceptions import AIError, InvalidInputError
from app.ai.graphs.idea_graph import build_idea_graph
from app.ai.providers.base import sanitize_error
from app.ai.schemas.agent_output import AgentResult, IdeaGenerationRequest
from app.ai.services import llm_service
from app.ai.utils.cost import estimate_cost
from app.config import settings
from app.errors import NotFoundError
from app.models.user import Niche, Workspace
from app.repositories import agent_run_repository as runs

MAX_ATTEMPTS = 2


def _to_result(run) -> AgentResult:
    return AgentResult(
        run_id=run.id,
        agent_name=run.agent_name,
        status=run.status,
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


def _execute(
    db: Session,
    request: IdeaGenerationRequest,
    user_id: str,
    provider_factory,
    cfg=settings,
    *,
    attempt: int = 1,
    retry_of_id: str | None = None,
) -> AgentResult:
    _validate_scope(db, request, user_id)
    provider_name = request.provider or cfg.llm_provider
    if provider_name == "gemini":
        model_name = request.model or cfg.gemini_model
    elif provider_name == "ollama":
        model_name = request.model or cfg.ollama_model
    else:
        model_name = request.model or "mock-model"

    run = runs.create_run(
        db,
        workspace_id=request.workspace_id,
        niche_id=request.niche_id,
        agent_name="idea_generation",
        provider=provider_name,
        model=model_name,
        input_payload=request.model_dump(),
        attempt=attempt,
        retry_of_id=retry_of_id,
    )

    try:
        provider = provider_factory(request.provider, request.model)

        def generate(messages, model_config):
            input_chars = sum(len(m.content) for m in messages)
            estimated = estimate_cost(provider.name, provider.model, input_chars, cfg=cfg)
            return llm_service.generate(
                db,
                provider,
                messages,
                model_config,
                run_id=run.id,
                estimated_cost=estimated,
                cfg=cfg,
            )

        def persist(state: dict) -> None:
            usage = state.get("usage") or {}
            duration = int(state.get("duration_ms") or 0)
            if state.get("error_code") or state.get("needs_correction"):
                runs.finish_failure(
                    db,
                    run,
                    error_code=str(state.get("error_code") or "STRUCTURED_OUTPUT_ERROR"),
                    error_message=str(state.get("error_message") or "Invalid output"),
                    usage=usage,
                    duration_ms=duration,
                )
            else:
                runs.finish_success(
                    db,
                    run,
                    output=state.get("output") or {},
                    usage=usage,
                    duration_ms=duration,
                )

        graph = build_idea_graph(
            generate=generate,
            persist_cb=persist,
            max_corrections=cfg.llm_max_correction_attempts,
            max_prompt_chars=cfg.llm_max_prompt_chars,
        )
        graph.invoke({"request": request.model_dump(), "correction_attempts": 0, "status": "running"})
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


def generate_ideas(
    db: Session, request: IdeaGenerationRequest, user_id: str, provider_factory, cfg=settings
) -> AgentResult:
    return _execute(db, request, user_id, provider_factory, cfg)


def retry_run(
    db: Session, run_id: str, user_id: str, provider_factory, cfg=settings
) -> AgentResult:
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
    return _execute(
        db,
        request,
        user_id,
        provider_factory,
        cfg,
        attempt=run.attempt + 1,
        retry_of_id=run.id,
    )
