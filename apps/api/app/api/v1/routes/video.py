"""Phase 6 Video Production Engine API routes."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.ai.video import service as video_service
from app.ai.video import approval_service as approval_service
from app.ai.video import animation as animation_service
from app.ai.video.schemas import CreateRenderRequest
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.errors import ConflictError, NotFoundError
from app.models.user import Workspace
from app.models.video import VideoApproval
from app.security.rate_limit import enforce_rate_limit
from app.workers.dispatcher import dispatch_video_render, dispatch_animation_render

router = APIRouter(prefix="/video", tags=["video"])


@router.get("/presets", response_model=list[dict], dependencies=[Depends(enforce_rate_limit)])
def list_presets(user=Depends(get_current_user)) -> list[dict]:
    return video_service.list_render_presets()


@router.get(
    "/scripts/{script_id}/timeline",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def preview_timeline(
    script_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return video_service.get_render_timeline_preview(db, script_id, str(user.id))


@router.post(
    "/scripts/{script_id}/render",
    response_model=dict,
    status_code=202,
    dependencies=[Depends(enforce_rate_limit)],
)
def start_render(
    script_id: str,
    req: CreateRenderRequest | None = None,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    job = video_service.create_render_job(
        db,
        script_id,
        str(user.id),
        req or CreateRenderRequest(),
        dispatcher=dispatch_video_render if background else None,
    )
    if not background and job["status"] == "queued":
        return video_service.execute_render(
            db, job["id"], str(user.id), preset_name=job["preset"]
        )
    return job


@router.post(
    "/scripts/{script_id}/animate",
    response_model=dict,
    status_code=202,
    dependencies=[Depends(enforce_rate_limit)],
)
def start_animation(
    script_id: str,
    req: CreateRenderRequest | None = None,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Start a procedural animation render using Remotion + FFmpeg.

    Reuses existing Edge-TTS audio, image assets, and subtitles.
    No AI video models or paid API calls.
    """
    job = animation_service.create_animation_render_job(
        db,
        script_id,
        str(user.id),
        req or CreateRenderRequest(),
        dispatcher=dispatch_animation_render if background else None,
    )
    if not background and job["status"] == "queued":
        return animation_service.execute_animation_render(
            db, job["id"], str(user.id), preset_name=job["preset"]
        )
    return job


@router.get(
    "/scripts/{script_id}/renders",
    response_model=list[dict],
    dependencies=[Depends(enforce_rate_limit)],
)
def list_script_renders(
    script_id: str,
    limit: int = Query(default=20, ge=1, le=100),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    return video_service.list_renders(db, script_id, str(user.id), limit=limit)


@router.get(
    "/renders/{render_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_render(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return video_service.get_render(db, render_id, str(user.id))


@router.get(
    "/renders/{render_id}/file",
    dependencies=[Depends(enforce_rate_limit)],
)
def download_render_file(
    render_id: str,
    download: bool = Query(default=False),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    path, mime_type, filename = video_service.get_render_file_path(
        db, render_id, str(user.id)
    )
    if download:
        return FileResponse(path=str(path), media_type=mime_type, filename=filename)
    return FileResponse(path=str(path), media_type=mime_type)


@router.post(
    "/renders/{render_id}/cancel",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def cancel_render(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return video_service.cancel_render(db, render_id, str(user.id))


@router.post(
    "/renders/{render_id}/retry",
    response_model=dict,
    status_code=202,
    dependencies=[Depends(enforce_rate_limit)],
)
def retry_render(
    render_id: str,
    background: bool = Query(default=True),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    job = video_service.retry_render(
        db,
        render_id,
        str(user.id),
        dispatcher=dispatch_video_render if background else None,
    )
    if not background and job["status"] == "queued":
        return video_service.execute_render(
            db, job["id"], str(user.id), preset_name=job["preset"]
        )
    return job


@router.delete(
    "/renders/{render_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def delete_render(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return video_service.delete_render(db, render_id, str(user.id))


# --- Quality Assurance ---


@router.get(
    "/renders/{render_id}/qa",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_render_qa(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Get the latest QA report for a render."""
    report = video_service.get_qa_report(db, render_id, str(user.id))
    if report is None:
        raise NotFoundError(
            "QA_REPORT_NOT_FOUND", "No QA report exists for this render yet"
        )
    return report


@router.post(
    "/renders/{render_id}/qa",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def run_render_qa(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Run QA checks on a rendered video and persist the report."""
    return video_service.run_render_qa(db, render_id, str(user.id))


@router.post(
    "/renders/{render_id}/qa/recheck",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def recheck_render_qa(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Re-run QA checks on a rendered video (store a fresh report)."""
    return video_service.recheck_render_qa(db, render_id, str(user.id))


# --- Approval Centre ---


@router.post(
    "/renders/{render_id}/approval",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def create_approval(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Create a pending approval for a render (submits to human review)."""
    return approval_service.create_approval(db, render_id, str(user.id))


@router.get(
    "/renders/{render_id}/approval",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_render_approval(
    render_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Get the latest approval for a render."""
    row = (
        db.query(VideoApproval)
        .filter(VideoApproval.render_id == render_id)
        .order_by(VideoApproval.created_at.desc())
        .first()
    )
    if row is None:
        raise NotFoundError(
            "APPROVAL_NOT_FOUND", "No approval exists for this render yet"
        )
    # Ownership check via render.
    approval_service._owned_render(db, render_id, str(user.id))
    return {
        "id": str(row.id),
        "workspace_id": str(row.workspace_id),
        "render_id": str(row.render_id),
        "script_id": str(row.script_id),
        "decision": row.decision,
        "reviewer_id": str(row.reviewer_id) if row.reviewer_id else None,
        "reviewer_name": row.reviewer_name,
        "comments": row.comments,
        "decision_at": row.decision_at.isoformat() if row.decision_at else None,
        "bound_render_id": str(row.bound_render_id),
        "bound_script_revision": row.bound_script_revision,
        "bound_script_version": row.bound_script_version,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@router.get(
    "/approvals",
    response_model=list[dict],
    dependencies=[Depends(enforce_rate_limit)],
)
def list_approvals(
    decision: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    """List approvals for the current user's workspaces (dashboard)."""
    owned_ids = [
        str(w.id)
        for w in db.query(Workspace).filter(Workspace.owner_id == user.id).all()
    ]
    rows: list[dict] = []
    for wid in owned_ids:
        rows.extend(
            approval_service.list_approvals(db, wid, decision=decision, limit=limit, offset=offset)
        )
    # Sort by created_at desc across workspaces.
    rows.sort(key=lambda r: r["created_at"] or "", reverse=True)
    return rows[:limit]


@router.get(
    "/approvals/{approval_id}",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def get_approval(
    approval_id: str,
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Get approval detail with ownership check."""
    return approval_service.get_approval(db, approval_id, str(user.id))


@router.post(
    "/approvals/{approval_id}/decide",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def decide_approval(
    approval_id: str,
    decision: str = Query(..., description="approved | rejected | changes_requested"),
    comments: str | None = Query(default=None),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Decide on a pending approval: approve, reject, or request changes."""
    return approval_service.decide_approval(
        db, approval_id, str(user.id), decision, comments
    )


@router.post(
    "/approvals/{approval_id}/resubmit",
    response_model=dict,
    dependencies=[Depends(enforce_rate_limit)],
)
def resubmit_approval(
    approval_id: str,
    new_render_id: str | None = Query(default=None),
    user=Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Resubmit a rejected/changes_requested approval for a new render."""
    return approval_service.resubmit_approval(
        db, approval_id, str(user.id), new_render_id
    )
