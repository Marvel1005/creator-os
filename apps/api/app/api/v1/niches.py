from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.schemas.niche import NicheCreate, NicheRead, NicheUpdate
from app.services.niche_service import (
    create_niche,
    delete_niche,
    get_niche,
    list_niches,
    update_niche,
)

router = APIRouter(prefix="/workspaces/{workspace_id}/niches")


@router.post("", response_model=NicheRead, status_code=status.HTTP_201_CREATED)
def create_niche_endpoint(
    workspace_id: str,
    payload: NicheCreate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NicheRead:
    niche = create_niche(db, workspace_id, payload, owner_id=user.id)
    return niche


@router.get("", response_model=list[NicheRead])
def list_niches_endpoint(
    workspace_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NicheRead]:
    niches = list_niches(db, workspace_id, owner_id=user.id)
    return niches


@router.get("/{niche_id}", response_model=NicheRead)
def get_niche_endpoint(
    workspace_id: str,
    niche_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NicheRead:
    niche = get_niche(db, niche_id, workspace_id, owner_id=user.id)
    return niche


@router.patch("/{niche_id}", response_model=NicheRead)
def update_niche_endpoint(
    workspace_id: str,
    niche_id: str,
    payload: NicheUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NicheRead:
    niche = update_niche(db, niche_id, workspace_id, payload, owner_id=user.id)
    return niche


@router.delete("/{niche_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_niche_endpoint(
    workspace_id: str,
    niche_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_niche(db, niche_id, workspace_id, owner_id=user.id)
