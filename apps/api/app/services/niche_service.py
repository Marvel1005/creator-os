from app.errors import NotFoundError
from app.models.user import Niche, Workspace
from app.schemas.niche import NicheCreate, NicheRead, NicheUpdate
from sqlalchemy.orm import Session


def _verify_workspace(db: Session, workspace_id, owner_id=None) -> Workspace:
    workspace = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if workspace is None or (owner_id is not None and str(workspace.owner_id) != str(owner_id)):
        raise NotFoundError("WORKSPACE_NOT_FOUND", "Workspace not found")
    return workspace


def create_niche(db: Session, workspace_id, data: NicheCreate, owner_id=None) -> Niche:
    _verify_workspace(db, workspace_id, owner_id)
    niche = Niche(
        workspace_id=workspace_id,
        name=data.name,
        description=data.description,
        config=data.config or {},
    )
    db.add(niche)
    db.commit()
    db.refresh(niche)
    return niche


def list_niches(db: Session, workspace_id, owner_id=None) -> list[Niche]:
    _verify_workspace(db, workspace_id, owner_id)
    return db.query(Niche).filter(Niche.workspace_id == workspace_id).all()


def get_niche(db: Session, niche_id, workspace_id, owner_id=None) -> Niche:
    _verify_workspace(db, workspace_id, owner_id)
    niche = db.query(Niche).filter(Niche.id == niche_id, Niche.workspace_id == workspace_id).first()
    if niche is None:
        raise NotFoundError("NICHE_NOT_FOUND", "Niche not found")
    return niche


def update_niche(db: Session, niche_id, workspace_id, data: NicheUpdate, owner_id=None) -> Niche:
    niche = get_niche(db, niche_id, workspace_id, owner_id)
    if data.name is not None:
        niche.name = data.name
    if data.description is not None:
        niche.description = data.description
    if data.config is not None:
        niche.config = data.config
    if data.is_active is not None:
        niche.is_active = data.is_active
    db.commit()
    db.refresh(niche)
    return niche


def delete_niche(db: Session, niche_id, workspace_id, owner_id=None) -> None:
    niche = get_niche(db, niche_id, workspace_id, owner_id)
    db.delete(niche)
    db.commit()
