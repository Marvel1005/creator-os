from fastapi import APIRouter, Depends

from app.ai.providers.factory import _build_openai_compat
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.schemas.base import OllamaStatus, ProviderCapabilities, ProviderStatus
from app.ai.services.usage_service import daily_run_count, monthly_spend
from app.auth.dependencies import get_current_user
from app.config import settings
from app.database import get_db
from app.models.user import Workspace
from app.security.rate_limit import enforce_rate_limit
from app.workers.celery_app import celery_app
from sqlalchemy.orm import Session

router = APIRouter(prefix="/ai")

_CLOUD_UNVERIFIED = {"gemini", "groq", "openrouter", "cerebras", "openai_compat"}


def _status_for(name: str, configured: bool, enabled: bool, connected: bool) -> str:
    if name in _CLOUD_UNVERIFIED:
        if not configured:
            return "unconfigured"
        if not enabled:
            return "disabled"
        return "configured_unverified"
    if name == "mock" and not enabled:
        return "disabled"
    return "operational" if connected else "disconnected"


@router.get("/providers", response_model=list[ProviderStatus], dependencies=[Depends(enforce_rate_limit)])
def list_providers(user=Depends(get_current_user)) -> list[ProviderStatus]:
    cfg = settings
    ollama = OllamaProvider(cfg.ollama_model, cfg)
    gemini = GeminiProvider(
        cfg.gemini_api_key,
        cfg.gemini_model,
        cfg,
        free_tier=bool(cfg.gemini_free_tier and not cfg.allow_paid_providers),
    )
    groq = _build_openai_compat("groq", None, cfg)
    openrouter = _build_openai_compat("openrouter", None, cfg)
    cerebras = _build_openai_compat("cerebras", None, cfg)
    mock = MockLLMProvider(cfg=cfg)
    providers = [ollama, gemini, groq, openrouter, cerebras, mock]
    if cfg.openai_compat_base_url:
        providers.append(_build_openai_compat("openai_compat", None, cfg))
    statuses: list[ProviderStatus] = []
    for provider in providers:
        availability = provider.check_availability()
        configured = availability.configured
        enabled = provider.is_enabled()
        statuses.append(
            ProviderStatus(
                name=provider.name,
                configured=configured,
                enabled=enabled,
                status=_status_for(provider.name, configured, enabled, availability.connected),
                capabilities=ProviderCapabilities(**provider.capabilities.model_dump()),
                models=availability.models,
                detail=availability.detail,
            )
        )
    return statuses


@router.get("/ollama/status", response_model=OllamaStatus, dependencies=[Depends(enforce_rate_limit)])
def ollama_status(user=Depends(get_current_user)) -> OllamaStatus:
    availability = OllamaProvider(settings.ollama_model, settings).check_availability()
    return OllamaStatus(
        connected=availability.connected,
        models=availability.models,
        detail=availability.detail,
    )


@router.get("/usage/summary", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def usage_summary(
    workspace_id: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    owned_ids = [
        str(w.id) for w in db.query(Workspace).filter(Workspace.owner_id == user.id).all()
    ]
    if workspace_id is not None and workspace_id not in owned_ids:
        workspace_id = None
    target_ids = [workspace_id] if workspace_id else owned_ids
    runs_today = sum(daily_run_count(db, wid) for wid in target_ids)
    month_cost = sum(monthly_spend(db, workspace_id=wid) for wid in target_ids)
    return {
        "month_spend": round(month_cost, 6),
        "monthly_budget": settings.monthly_budget,
        "allow_paid_providers": settings.allow_paid_providers,
        "runs_today": runs_today,
        "free_tier_daily_run_limit": settings.free_tier_daily_run_limit,
        "task_backend": settings.task_backend,
    }


@router.get("/workers/health", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def workers_health(user=Depends(get_current_user)) -> dict:
    if (settings.task_backend or "local").lower() == "local":
        return {
            "healthy": True,
            "mode": "local",
            "workers": ["local-in-process"],
            "detail": "In-process background runner active (zero-Redis lite mode)",
        }
    try:
        inspector = celery_app.control.inspect(timeout=2)
        pings = inspector.ping() or {}
        return {
            "healthy": bool(pings),
            "mode": "celery",
            "workers": sorted(pings.keys()),
            "detail": "Celery worker responding" if pings else "No worker responded",
        }
    except Exception as exc:
        return {
            "healthy": False,
            "mode": "celery",
            "workers": [],
            "detail": f"Celery inspect unavailable: {exc.__class__.__name__}",
        }
