from fastapi import APIRouter, Depends

from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.ollama import OllamaProvider
from app.ai.schemas.base import OllamaStatus, ProviderCapabilities, ProviderStatus
from app.auth.dependencies import get_current_user
from app.config import settings
from app.security.rate_limit import enforce_rate_limit
from app.workers.celery_app import celery_app

router = APIRouter(prefix="/ai")


def _status_for(name: str, configured: bool, enabled: bool, connected: bool) -> str:
    if name == "gemini":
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
    gemini = GeminiProvider(cfg.gemini_api_key, cfg.gemini_model, cfg)
    mock = MockLLMProvider(cfg=cfg)
    providers = [ollama, gemini, mock]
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


@router.get("/workers/health", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def workers_health(user=Depends(get_current_user)) -> dict:
    try:
        inspector = celery_app.control.inspect(timeout=2)
        pings = inspector.ping() or {}
        return {
            "healthy": bool(pings),
            "workers": sorted(pings.keys()),
            "detail": " Celery worker responding" if pings else "No worker responded",
        }
    except Exception as exc:
        return {
            "healthy": False,
            "workers": [],
            "detail": f"Celery inspect unavailable: {exc.__class__.__name__}",
        }
