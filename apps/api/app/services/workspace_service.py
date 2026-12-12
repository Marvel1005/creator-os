from app.errors import NotFoundError
from app.models.agent_run import AgentRun
from app.models.discovery import (
    DiscoveredTopic,
    ResearchClaim,
    ResearchReport,
    ResearchSource,
)
from app.models.provider_usage import ProviderUsage
from app.models.studio import (
    ContentMetadata,
    ContentStrategy,
    Script,
    ScriptVersion,
    StoryboardScene,
)
from app.models.user import Niche, Workspace
from app.schemas.niche import NicheCreate, NicheRead, NicheUpdate
from app.schemas.workspace import WorkspaceCreate, WorkspaceRead, WorkspaceUpdate
from sqlalchemy.orm import Session


def create_workspace(db: Session, owner_id, data: WorkspaceCreate) -> Workspace:
    workspace = Workspace(
        name=data.name,
        description=data.description,
        owner_id=owner_id,
    )
    db.add(workspace)
    db.commit()
    db.refresh(workspace)
    return workspace


def list_workspaces(db: Session, owner_id) -> list[Workspace]:
    return db.query(Workspace).filter(Workspace.owner_id == owner_id).all()


def get_workspace(db: Session, workspace_id, owner_id) -> Workspace:
    workspace = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if workspace is None or workspace.owner_id != owner_id:
        raise NotFoundError("WORKSPACE_NOT_FOUND", "Workspace not found")
    return workspace


def update_workspace(db: Session, workspace_id, owner_id, data: WorkspaceUpdate) -> Workspace:
    workspace = get_workspace(db, workspace_id, owner_id)
    if data.name is not None:
        workspace.name = data.name
    if data.description is not None:
        workspace.description = data.description
    db.commit()
    db.refresh(workspace)
    return workspace


def delete_workspace(db: Session, workspace_id, owner_id) -> None:
    workspace = get_workspace(db, workspace_id, owner_id)
    script_ids = [
        row[0]
        for row in db.query(Script.id).filter(Script.workspace_id == workspace_id).all()
    ]
    if script_ids:
        db.query(ContentMetadata).filter(ContentMetadata.script_id.in_(script_ids)).delete(
            synchronize_session=False
        )
        db.query(StoryboardScene).filter(StoryboardScene.script_id.in_(script_ids)).delete(
            synchronize_session=False
        )
        db.query(ScriptVersion).filter(ScriptVersion.script_id.in_(script_ids)).delete(
            synchronize_session=False
        )
        db.query(Script).filter(Script.workspace_id == workspace_id).delete(
            synchronize_session=False
        )
    db.query(ContentStrategy).filter(ContentStrategy.workspace_id == workspace_id).delete(
        synchronize_session=False
    )
    report_ids = [
        row[0]
        for row in db.query(ResearchReport.id).filter(ResearchReport.workspace_id == workspace_id).all()
    ]
    if report_ids:
        db.query(ResearchClaim).filter(ResearchClaim.research_report_id.in_(report_ids)).delete(
            synchronize_session=False
        )
        db.query(ResearchSource).filter(ResearchSource.research_report_id.in_(report_ids)).delete(
            synchronize_session=False
        )
        db.query(ResearchReport).filter(ResearchReport.workspace_id == workspace_id).delete(
            synchronize_session=False
        )
    db.query(DiscoveredTopic).filter(DiscoveredTopic.workspace_id == workspace_id).delete(
        synchronize_session=False
    )
    run_ids = [
        row[0]
        for row in db.query(AgentRun.id).filter(AgentRun.workspace_id == workspace_id).all()
    ]
    if run_ids:
        db.query(ProviderUsage).filter(ProviderUsage.agent_run_id.in_(run_ids)).delete(
            synchronize_session=False
        )
        db.query(AgentRun).filter(AgentRun.workspace_id == workspace_id).delete(
            synchronize_session=False
        )
    db.query(Niche).filter(Niche.workspace_id == workspace_id).delete(synchronize_session=False)
    db.delete(workspace)
    db.commit()
