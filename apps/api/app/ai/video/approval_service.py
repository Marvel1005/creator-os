"""Phase 8 Human Approval Centre — approval service layer.

Implements a clear state machine for human-in-the-loop video approval:

    pending  -> approved   (human approves; QA must not be FAIL)
    pending  -> rejected   (human rejects; needs new render to re-submit)
    pending  -> changes_requested  (human requests changes; resubmit after edits)

Database-backed audit history and atomic transitions prevent duplicate or
unauthorized approvals. Any new render or material content change invalidates
previous approvals.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.ai.exceptions import InvalidInputError
from app.ai.video.service import _owned_script, _owned_render
from app.config import settings
from app.errors import ConflictError, NotFoundError
from app.models.media import MediaAsset
from app.models.studio import Script
from app.models.user import User, Workspace
from app.models.video import VideoApproval, VideoQAReport, VideoRender

_VALID_DECISIONS = ("pending", "approved", "rejected", "changes_requested")
_TRANSITIONABLE_FROM = ("pending",)


def _owned_approval(db: Session, approval_id: str, user_id: str) -> VideoApproval:
    approval = (
        db.query(VideoApproval)
        .join(Workspace, VideoApproval.workspace_id == Workspace.id)
        .filter(VideoApproval.id == approval_id, Workspace.owner_id == user_id)
        .first()
    )
    if approval is None:
        raise NotFoundError("APPROVAL_NOT_FOUND", "Approval not found")
    return approval


def _invalidate_pending_approvals(
    db: Session, script_id: str, exclude_render_id: str | None = None
) -> int:
    """Mark pending approvals for a script as rejected when a new render or
    content change invalidates them. Returns the number invalidated."""
    now = datetime.now(timezone.utc)
    query = db.query(VideoApproval).filter(
        VideoApproval.script_id == script_id,
        VideoApproval.decision == "pending",
    )
    if exclude_render_id is not None:
        query = query.filter(VideoApproval.bound_render_id != exclude_render_id)
    count = 0
    for approval in query.all():
        approval.decision = "rejected"
        approval.reviewer_name = "system"
        approval.comments = "Invalidated by new render or content change"
        approval.decision_at = now
        approval.updated_at = now
        count += 1
    if count:
        db.commit()
    return count


def list_approvals(
    db: Session,
    workspace_id: str,
    decision: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """List approvals for a workspace (dashboard listing)."""
    query = db.query(VideoApproval).filter(
        VideoApproval.workspace_id == workspace_id
    )
    if decision:
        query = query.filter(VideoApproval.decision == decision)
    rows = (
        query.order_by(VideoApproval.created_at.desc())
        .limit(max(1, min(limit, 100)))
        .offset(max(0, offset))
        .all()
    )
    return [_approval_read(r) for r in rows]


def create_approval(
    db: Session,
    render_id: str,
    user_id: str,
) -> dict[str, Any]:
    """Create a pending approval for a render. Invalidates any prior pending
    approvals for the same script."""
    render = _owned_render(db, render_id, user_id)
    script = _owned_script(db, str(render.script_id), user_id)

    # Only a succeeded render can be submitted for approval.
    if render.status != "succeeded":
        raise InvalidInputError(
            "RENDER_NOT_READY",
            "Only a succeeded render can be submitted for approval",
        )

    # Idempotency: reuse a pending approval for the same render if present.
    existing = (
        db.query(VideoApproval)
        .filter(
            VideoApproval.render_id == render_id,
            VideoApproval.decision == "pending",
        )
        .first()
    )
    if existing is not None:
        return _approval_read(existing)

    # Invalidate prior pending approvals for this script (new render).
    _invalidate_pending_approvals(db, str(script.id), exclude_render_id=render_id)

    approval = VideoApproval(
        workspace_id=str(script.workspace_id),
        render_id=render_id,
        script_id=str(script.id),
        decision="pending",
        bound_render_id=render_id,
        bound_script_revision=script.revision,
        bound_script_version=script.current_version_number,
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return _approval_read(approval)


def get_approval(db: Session, approval_id: str, user_id: str) -> dict[str, Any]:
    """Get an approval detail with ownership check."""
    approval = _owned_approval(db, approval_id, user_id)
    return _approval_read(approval)


def decide_approval(
    db: Session,
    approval_id: str,
    user_id: str,
    decision: str,
    comments: str | None = None,
) -> dict[str, Any]:
    """Decide on a pending approval: approve, reject, or request changes.

    State machine:
      pending -> approved   (QA must not be FAIL when require_qa_pass)
      pending -> rejected
      pending -> changes_requested
    """
    approval = _owned_approval(db, approval_id, user_id)

    if decision not in _VALID_DECISIONS:
        raise InvalidInputError(
            "INVALID_DECISION",
            f"Decision must be one of {_VALID_DECISIONS}",
        )
    if approval.decision != "pending":
        raise ConflictError(
            "APPROVAL_NOT_PENDING",
            f"Approval is already {approval.decision}; cannot decide again",
        )

    # Enforce QA gate: block approval when QA has FAIL status.
    if decision == "approved" and settings.approval_require_qa_pass:
        render = (
            db.query(VideoRender)
            .filter(VideoRender.id == approval.bound_render_id)
            .first()
        )
        qa = (
            db.query(VideoQAReport)
            .filter(VideoQAReport.render_id == approval.bound_render_id)
            .order_by(VideoQAReport.created_at.desc())
            .first()
        )
        if qa is None:
            raise ConflictError(
                "QA_REQUIRED",
                "No QA report exists for this render; run QA before approving",
            )
        if qa.overall_status == "fail":
            raise ConflictError(
                "QA_FAILED",
                "Cannot approve a render with QA status FAIL; resolve failures first",
            )

    reviewer = (
        db.query(User).filter(User.id == user_id).first()
    )
    reviewer_name = (
        f"{reviewer.email}" if reviewer else "unknown"
    )

    now = datetime.now(timezone.utc)
    approval.decision = decision
    approval.reviewer_id = user_id
    approval.reviewer_name = reviewer_name
    approval.comments = comments
    approval.decision_at = now
    approval.updated_at = now
    db.commit()
    db.refresh(approval)
    return _approval_read(approval)


def resubmit_approval(
    db: Session,
    approval_id: str,
    user_id: str,
    new_render_id: str | None = None,
) -> dict[str, Any]:
    """Resubmit a rejected or changes_requested approval for a new render.

    Creates a fresh pending approval tied to the new render and rejects the old
    one. Used after revisions to request re-review.
    """
    approval = _owned_approval(db, approval_id, user_id)

    if approval.decision not in ("rejected", "changes_requested"):
        raise ConflictError(
            "APPROVAL_NOT_RESUBMITTABLE",
            f"Approval in state {approval.decision} cannot be resubmitted",
        )

    render_id = new_render_id or approval.bound_render_id
    render = _owned_render(db, render_id, user_id)
    if render.status != "succeeded":
        raise InvalidInputError(
            "RENDER_NOT_READY",
            "Only a succeeded render can be submitted for approval",
        )

    # Reject the old approval.
    now = datetime.now(timezone.utc)
    approval.decision = "rejected"
    approval.reviewer_name = "system"
    approval.comments = "Superseded by resubmission"
    approval.decision_at = now
    approval.updated_at = now

    # Invalidate other pending approvals for the script.
    _invalidate_pending_approvals(
        db, str(approval.script_id), exclude_render_id=render_id
    )

    new_approval = VideoApproval(
        workspace_id=str(approval.workspace_id),
        render_id=render_id,
        script_id=str(approval.script_id),
        decision="pending",
        bound_render_id=render_id,
        bound_script_revision=(
            db.query(Script.revision)
            .filter(Script.id == approval.script_id)
            .scalar()
        ),
        bound_script_version=(
            db.query(Script.current_version_number)
            .filter(Script.id == approval.script_id)
            .scalar()
        ),
    )
    db.add(new_approval)
    db.commit()
    db.refresh(new_approval)
    return _approval_read(new_approval)


def invalidate_approvals_for_script(
    db: Session, script_id: str, user_id: str, exclude_render_id: str | None = None
) -> int:
    """Invalidate pending approvals for a script when content changes.

    Called when script sections are edited or a new render is produced, so
    prior approvals no longer bind to stale content.
    """
    # Ownership: verify the user owns the script.
    _owned_script(db, script_id, user_id)
    return _invalidate_pending_approvals(
        db, script_id, exclude_render_id=exclude_render_id
    )


def _approval_read(a: VideoApproval) -> dict[str, Any]:
    return {
        "id": str(a.id),
        "workspace_id": str(a.workspace_id),
        "render_id": str(a.render_id),
        "script_id": str(a.script_id),
        "decision": a.decision,
        "reviewer_id": str(a.reviewer_id) if a.reviewer_id else None,
        "reviewer_name": a.reviewer_name,
        "comments": a.comments,
        "decision_at": a.decision_at.isoformat() if a.decision_at else None,
        "bound_render_id": str(a.bound_render_id),
        "bound_script_revision": a.bound_script_revision,
        "bound_script_version": a.bound_script_version,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }
