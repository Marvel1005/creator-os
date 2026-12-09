from app.errors import NotFoundError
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
    db.query(Niche).filter(Niche.workspace_id == workspace_id).delete()
    db.delete(workspace)
    db.commit()
