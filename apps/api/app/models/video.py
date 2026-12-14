"""Phase 6 Video Production Engine models."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON

from app.database import Base

_JSON_COL = JSON().with_variant(JSONB(), "postgresql")


def _uuid_str() -> str:
    return str(uuid.uuid4())


class VideoRender(Base):
    """A persisted render job turning a script + storyboard + media assets into
    a downloadable video file. Files live on the filesystem (never DB BLOBs)."""

    __tablename__ = "video_renders"

    id = Column("id", String(36), primary_key=True, nullable=False, index=True, default=_uuid_str)
    workspace_id = Column("workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True)
    script_id = Column(
        "script_id", String(36), ForeignKey("scripts.id", ondelete="CASCADE"), nullable=False, index=True
    )

    status = Column(String(20), nullable=False, default="queued", index=True)  # queued|running|succeeded|failed|cancelled
    progress = Column(Integer, nullable=False, default=0)  # 0..100

    preset = Column(String(16), nullable=False)  # "9:16" | "16:9" | "1:1"
    width = Column(Integer, nullable=False)
    height = Column(Integer, nullable=False)
    fps = Column(Integer, nullable=False)
    bitrate = Column(String(20), nullable=False)

    output_path = Column(String(500), nullable=True)   # filesystem path
    output_url = Column(String(500), nullable=True)    # public/proxy URL
    mime_type = Column(String(20), nullable=True)
    file_size_bytes = Column(Integer, nullable=True)
    duration_seconds = Column(Integer, nullable=True)

    settings = Column(_JSON_COL, nullable=True)  # full render config snapshot
    error_code = Column(String(100), nullable=True)
    error_message = Column(String(1000), nullable=True)

    idempotency_key = Column(String(64), nullable=True, index=True)
    celery_task_id = Column(String(36), nullable=True)
    attempt = Column(Integer, nullable=False, default=1)
    retry_of_id = Column(String(36), nullable=True)
    lease_expires_at = Column(DateTime(timezone=True), nullable=True, index=True)
    render_duration_ms = Column(Integer, nullable=False, default=0)
    agent_run_id = Column("agent_run_id", String(36), ForeignKey("agent_runs.id"), nullable=True)

    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class VideoQAReport(Base):
    """A persisted QA report for a rendered video.

    Tracks overall PASS/WARNING/FAIL plus per-check evidence, severity, and
    suggested fixes so a video is never silently approved when it fails QA.
    """

    __tablename__ = "video_qa_reports"

    id = Column(
        "id", String(36), primary_key=True, nullable=False, default=_uuid_str
    )
    workspace_id = Column(
        "workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True
    )
    render_id = Column(
        "render_id",
        String(36),
        ForeignKey("video_renders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    script_id = Column(
        "script_id",
        String(36),
        ForeignKey("scripts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    overall_status = Column(
        "overall_status", String(16), nullable=False, index=True
    )  # pass | warning | fail
    checks = Column(_JSON_COL, nullable=False)   # list of per-check result dicts
    report = Column(_JSON_COL, nullable=False)   # full aggregated report dict
    checked_by = Column("checked_by", String(36), nullable=True)
    created_at = Column(
        "created_at", DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class VideoApproval(Base):
    """A persisted human approval decision for a rendered video.

    Tracks the approval state machine (pending -> approved|rejected|changes_requested),
    reviewer, timestamp, comments, and the exact script/render version bound to the
    decision so that any new render or content change invalidates prior approvals.
    """

    __tablename__ = "video_approvals"

    id = Column(
        "id", String(36), primary_key=True, nullable=False, default=_uuid_str
    )
    workspace_id = Column(
        "workspace_id", String(36), ForeignKey("workspaces.id"), nullable=False, index=True
    )
    render_id = Column(
        "render_id",
        String(36),
        ForeignKey("video_renders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    script_id = Column(
        "script_id",
        String(36),
        ForeignKey("scripts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    decision = Column(
        "decision", String(16), nullable=False, index=True
    )  # pending | approved | rejected | changes_requested
    reviewer_id = Column("reviewer_id", String(36), nullable=True, index=True)
    reviewer_name = Column("reviewer_name", String(200), nullable=True)
    comments = Column("comments", String(2000), nullable=True)
    decision_at = Column("decision_at", DateTime(timezone=True), nullable=True)
    bound_render_id = Column(
        "bound_render_id", String(36), nullable=False
    )  # render this approval is for
    bound_script_revision = Column(
        "bound_script_revision", Integer, nullable=True
    )  # script revision at approval time
    bound_script_version = Column(
        "bound_script_version", Integer, nullable=True
    )  # script version number at approval time
    created_at = Column(
        "created_at", DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at = Column(
        "updated_at", DateTime(timezone=True), nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


def to_video_render_read(r: VideoRender) -> dict:
    return {
        "id": r.id,
        "workspace_id": r.workspace_id,
        "script_id": r.script_id,
        "status": r.status,
        "progress": r.progress,
        "preset": r.preset,
        "width": r.width,
        "height": r.height,
        "fps": r.fps,
        "bitrate": r.bitrate,
        "output_path": r.output_path,
        "output_url": r.output_url,
        "mime_type": r.mime_type,
        "file_size_bytes": r.file_size_bytes,
        "duration_seconds": r.duration_seconds,
        "settings": r.settings or {},
        "error_code": r.error_code,
        "error_message": r.error_message,
        "idempotency_key": r.idempotency_key,
        "celery_task_id": r.celery_task_id,
        "attempt": r.attempt,
        "retry_of_id": r.retry_of_id,
        "render_duration_ms": r.render_duration_ms,
        "agent_run_id": r.agent_run_id,
        "started_at": r.started_at.isoformat() if r.started_at else None,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }
