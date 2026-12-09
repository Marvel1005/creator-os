from app.errors import NotFoundError
from app.models.user import Niche, Workspace
from app.schemas.niche import NicheCreate, NicheRead, NicheUpdate
from sqlalchemy.orm import Session


def create_niche(db: Session, workspace_id, data: NicheCreate) -> Niche:
    workspace = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if workspace is None:
        raise NotFoundError("WORKSPACE_NOT_FOUND", "Workspace not found")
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


def list_niches(db: Session, workspace_id) -> list[Niche]:
    return db.query(Niche).filter(Niche.workspace_id == workspace_id).all()


def get_niche(db: Session, niche_id, workspace_id) -> Niche:
    niche = db.query(Niche).filter(Niche.id == niche_id, Niche.workspace_id == workspace_id).first()
    if niche is None:
        raise NotFoundError("NICHE_NOT_FOUND", "Niche not found")
    return niche


def update_niche(db: Session, niche_id, workspace_id, data: NicheUpdate) -> Niche:
    niche = get_niche(db, niche_id, workspace_id)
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


def delete_niche(db: Session, niche_id, workspace_id) -> None:
    niche = get_niche(db, niche_id, workspace_id)
    db.delete(niche)
    db.commit()
