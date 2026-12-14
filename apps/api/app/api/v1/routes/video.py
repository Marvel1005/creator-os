"""Phase 6 Video Production Engine API routes."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.ai.video import service as video_service
from app.ai.video.schemas import CreateRenderRequest
from app.auth.dependencies import get_current_user
from app.database import get_db
from app.errors import ConflictError, NotFoundError
from app.security.rate_limit import enforce_rate_limit
from app.workers.dispatcher import dispatch_video_render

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
