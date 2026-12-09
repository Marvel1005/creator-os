from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database import get_db
from app.schemas.workspace import WorkspaceCreate, WorkspaceRead, WorkspaceUpdate
from app.services.workspace_service import (
    create_workspace,
    delete_workspace,
    get_workspace,
    list_workspaces,
    update_workspace,
)

router = APIRouter(prefix="/workspaces")


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace_endpoint(
    payload: WorkspaceCreate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceRead:
    workspace = create_workspace(db, user.id, payload)
    return workspace


@router.get("", response_model=list[WorkspaceRead])
def list_workspaces_endpoint(
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[WorkspaceRead]:
    workspaces = list_workspaces(db, user.id)
    return workspaces


@router.get("/{workspace_id}", response_model=WorkspaceRead)
def get_workspace_endpoint(
    workspace_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceRead:
    workspace = get_workspace(db, workspace_id, user.id)
    return workspace


@router.patch("/{workspace_id}", response_model=WorkspaceRead)
def update_workspace_endpoint(
    workspace_id: str,
    payload: WorkspaceUpdate,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WorkspaceRead:
    workspace = update_workspace(db, workspace_id, user.id, payload)
    return workspace


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace_endpoint(
    workspace_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    delete_workspace(db, workspace_id, user.id)
