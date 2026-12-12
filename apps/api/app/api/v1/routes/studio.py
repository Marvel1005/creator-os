"""Content Studio & Script Intelligence API routes (Phase 4)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai.providers.factory import get_provider_factory
from app.ai.studio import studio_service
from app.ai.studio.platform_rules import FORMAT_LABELS, PLATFORM_RULES
from app.ai.studio.schemas import (
    CreateScriptRequest,
    GenerateHooksRequest,
    GenerateMetadataRequest,
    GenerateStoryboardRequest,
    MetadataEditRequest,
    RegenerateHookRequest,
    RegenerateSceneRequest,
    SaveVersionRequest,
    ScriptUpdateRequest,
    SectionEditRequest,
    SectionRegenerateRequest,
    SelectHookRequest,
    StoryboardReorderRequest,
    StoryboardSceneEditRequest,
    StudioContentConfig,
)
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.models.user import Workspace
from app.security.rate_limit import enforce_rate_limit
from app.workers.dispatcher import dispatch_studio_script

router = APIRouter(prefix="/studio")


def _owned_workspace_ids(db: Session, user_id: str) -> list[str]:
    return [
        str(w.id)
        for w in db.query(Workspace).filter(Workspace.owner_id == user_id).all()
    ]


@router.get("/platforms", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def list_platform_rules(user=Depends(get_current_user)) -> list[dict]:
    return [
        {
            "platform": rule.platform,
            "label": rule.label,
            "default_format": rule.default_format,
            "supported_formats": list(rule.supported_formats),
            "format_labels": {
                fmt: FORMAT_LABELS.get(fmt, fmt.replace("_", " ").capitalize())
                for fmt in rule.supported_formats
            },
            "duration_presets_seconds": list(rule.duration_presets_seconds),
            "min_duration_seconds": rule.min_duration_seconds,
            "max_duration_seconds": rule.max_duration_seconds,
            "min_sections": rule.min_sections,
            "expected_section_flow": list(rule.expected_section_flow),
            "supports_chapters": rule.supports_chapters,
        }
        for rule in PLATFORM_RULES.values()
    ]


@router.get("/researched-topics", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def list_researched_topics(
    workspace_id: str | None = None,
    niche_id: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    owned = _owned_workspace_ids(db, str(user.id))
    if workspace_id is not None:
        if workspace_id not in owned:
            return []
        owned = [workspace_id]
    return studio_service.list_researched_topics(db, owned, niche_id=niche_id)


@router.get("/research/{report_id}", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def get_research_for_studio(
    report_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.get_research_bundle(db, report_id, str(user.id))


# --- Strategies & Hooks ---


@router.post("/strategies", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def create_strategy(
    payload: StudioContentConfig,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return studio_service.generate_strategy(db, payload, str(user.id), provider_factory)


@router.get("/strategies/{strategy_id}", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def get_strategy(
    strategy_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.get_strategy(db, strategy_id, str(user.id))


@router.post("/strategies/{strategy_id}/regenerate", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def regenerate_strategy(
    strategy_id: str,
    provider: str | None = None,
    model: str | None = None,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return studio_service.regenerate_strategy(
        db, strategy_id, str(user.id), provider_factory, provider=provider, model=model
    )


@router.post("/strategies/{strategy_id}/hooks", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def generate_hooks(
    strategy_id: str,
    payload: GenerateHooksRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return studio_service.generate_hooks(db, strategy_id, payload, str(user.id), provider_factory)


@router.post("/strategies/{strategy_id}/hooks/regenerate", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def regenerate_hook(
    strategy_id: str,
    payload: RegenerateHookRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return studio_service.regenerate_single_hook(
        db, strategy_id, payload, str(user.id), provider_factory
    )


@router.post("/strategies/{strategy_id}/hooks/select", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def select_hook(
    strategy_id: str,
    payload: SelectHookRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.select_hook(db, strategy_id, payload, str(user.id))


# --- Scripts ---


@router.post("/scripts", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def create_script(
    payload: CreateScriptRequest,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    queued = studio_service.create_queued_script(db, payload, str(user.id))
    if not background:
        return studio_service.execute_script(db, queued["id"], str(user.id), provider_factory)
    if queued["status"] == "ready":
        return studio_service.get_script_detail(db, queued["id"], str(user.id))
    task_id = dispatch_studio_script(queued["id"], str(user.id))
    studio_service.attach_script_task_id(db, queued["id"], task_id)
    return studio_service.get_script_detail(db, queued["id"], str(user.id))


@router.get("/scripts", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def list_scripts(
    workspace_id: str | None = None,
    niche_id: str | None = None,
    topic_id: str | None = None,
    limit: int = 50,
    offset: int = 0,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    owned = _owned_workspace_ids(db, str(user.id))
    if workspace_id is not None:
        if workspace_id not in owned:
            return []
        owned = [workspace_id]
    return studio_service.list_scripts(
        db, owned, niche_id=niche_id, topic_id=topic_id, limit=limit, offset=offset
    )


@router.get("/scripts/{script_id}", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def get_script(
    script_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.get_script_detail(db, script_id, str(user.id))


@router.post("/scripts/{script_id}/retry", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def retry_script(
    script_id: str,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    prepared = studio_service.prepare_script_retry(db, script_id, str(user.id))
    if not background:
        return studio_service.execute_script(db, prepared["id"], str(user.id), provider_factory)
    task_id = dispatch_studio_script(prepared["id"], str(user.id))
    studio_service.attach_script_task_id(db, prepared["id"], task_id)
    return studio_service.get_script_detail(db, prepared["id"], str(user.id))


@router.patch("/scripts/{script_id}", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def update_script(
    script_id: str,
    payload: ScriptUpdateRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.update_script(db, script_id, payload, str(user.id))


@router.patch(
    "/scripts/{script_id}/sections/{section_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def edit_section(
    script_id: str,
    section_id: str,
    payload: SectionEditRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.edit_section(db, script_id, section_id, payload, str(user.id))


@router.post(
    "/scripts/{script_id}/sections/{section_id}/regenerate",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def regenerate_section(
    script_id: str,
    section_id: str,
    payload: SectionRegenerateRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return studio_service.regenerate_section(
        db, script_id, section_id, payload, str(user.id), provider_factory
    )


# --- Storyboard ---


@router.post("/scripts/{script_id}/storyboard", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def generate_storyboard(
    script_id: str,
    payload: GenerateStoryboardRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> list[dict]:
    return studio_service.generate_storyboard(
        db, script_id, payload, str(user.id), provider_factory
    )


@router.put("/scripts/{script_id}/storyboard/reorder", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def reorder_storyboard(
    script_id: str,
    payload: StoryboardReorderRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return studio_service.reorder_storyboard_scenes(db, script_id, payload, str(user.id))


@router.patch(
    "/scripts/{script_id}/storyboard/{scene_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def edit_storyboard_scene(
    script_id: str,
    scene_id: str,
    payload: StoryboardSceneEditRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.edit_storyboard_scene(db, script_id, scene_id, payload, str(user.id))


@router.post(
    "/scripts/{script_id}/storyboard/{scene_id}/regenerate",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def regenerate_storyboard_scene(
    script_id: str,
    scene_id: str,
    payload: RegenerateSceneRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return studio_service.regenerate_storyboard_scene(
        db, script_id, scene_id, payload, str(user.id), provider_factory
    )


# --- Platform Metadata ---


@router.post("/scripts/{script_id}/metadata", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def generate_metadata(
    script_id: str,
    payload: GenerateMetadataRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
    provider_factory=Depends(get_provider_factory),
) -> dict:
    return studio_service.generate_metadata(
        db, script_id, payload, str(user.id), provider_factory
    )


@router.patch("/scripts/{script_id}/metadata", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def edit_metadata(
    script_id: str,
    payload: MetadataEditRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.edit_metadata(db, script_id, payload, str(user.id))


# --- Versioning ---


@router.post("/scripts/{script_id}/versions", response_model=dict, dependencies=[Depends(enforce_rate_limit)])
def save_version(
    script_id: str,
    payload: SaveVersionRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.save_version(db, script_id, payload, str(user.id))


@router.get("/scripts/{script_id}/versions", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def list_versions(
    script_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return studio_service.list_versions(db, script_id, str(user.id))


@router.get(
    "/scripts/{script_id}/versions/compare",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def compare_versions(
    script_id: str,
    from_version: int = Query(..., ge=1),
    to_version: int = Query(..., ge=1),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.compare_versions(
        db, script_id, from_version, to_version, str(user.id)
    )


@router.get(
    "/scripts/{script_id}/versions/{version_number}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_version(
    script_id: str,
    version_number: int,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.get_version(db, script_id, version_number, str(user.id))


@router.post(
    "/scripts/{script_id}/versions/{version_number}/restore",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def restore_version(
    script_id: str,
    version_number: int,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return studio_service.restore_version(db, script_id, version_number, str(user.id))
