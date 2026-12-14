"""Phase 8 Human Approval Centre — approval service tests.

Deterministic tests for the approval state machine:
- create_approval / idempotency
- decide (approve | reject | changes_requested)
- QA gate: block approval when QA FAIL, allow warnings
- resubmission after rejection / changes requested
- invalidation on new render / content change
- workspace ownership isolation
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.ai.exceptions import InvalidInputError
from app.ai.video import approval_service
from app.config import settings
from app.errors import ConflictError, NotFoundError
from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.user import User
from app.models.video import VideoApproval, VideoQAReport, VideoRender
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace


def _seed_studio_fixture(db, tmp_path: Path, email="approval-svc@example.com"):
    user = create_user(db, UserCreate(email=email, password="password123"))
    ws = create_workspace(db, user.id, WorkspaceCreate(name="Approval WS"))
    niche = create_niche(db, ws.id, NicheCreate(name="Approval Niche"))

    topic = DiscoveredTopic(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        title="Approval Topic",
        description="d",
        content_angle="a",
        suggested_format="vertical_short",
        target_audience="General",
        why_relevant="w",
        research_status="researched",
        topic_status="approved",
        input_payload={},
    )
    db.add(topic)
    db.flush()

    report = ResearchReport(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        provider="mock",
        model="mock-model",
        research_question="q",
        topic_overview="overview",
        key_findings=["Supported claim here."],
        knowledge_gaps=[],
        conflicting_information=[],
        research_confidence="high",
        coverage_limitation="",
        input_payload={},
        status="succeeded",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.flush()

    supported = ResearchClaim(
        workspace_id=str(ws.id),
        research_report_id=str(report.id),
        claim_text="Supported claim here.",
        claim_type="supported",
        confidence="high",
    )
    db.add(supported)
    db.flush()

    script = Script(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        research_report_id=str(report.id),
        title="Approval Script",
        platform="youtube_shorts",
        content_format="vertical_short",
        language="English",
        target_audience="General",
        tone="Educational",
        target_duration_seconds=30,
        content_objective="Educate",
        active_sections=[
            {
                "section_id": "sec_1",
                "heading": "Intro",
                "narration_text": "Welcome to the explainer.",
                "estimated_duration_seconds": 10,
                "claim_ids": [str(supported.id)],
            }
        ],
        quality_metadata={},
        source_warnings=[],
        chosen_hook=None,
        input_payload={},
        provider="mock",
        model="mock-model",
        status="ready",
    )
    db.add(script)
    db.flush()

    scene = StoryboardScene(
        workspace_id=str(ws.id),
        script_id=str(script.id),
        scene_number=1,
        section_id="sec_1",
        scene_purpose="Opening",
        narration_excerpt="Welcome to the explainer.",
        visual_concept="A presenter speaking",
        shot_type="medium",
        camera_movement="static",
        estimated_duration_seconds=10,
        stock_keywords=["person"],
        image_prompt="A presenter speaking to camera",
    )
    db.add(scene)
    db.flush()

    audio_file = tmp_path / "sec1.mp3"
    audio_file.write_bytes(b"fake-mp3-bytes")
    img_file = tmp_path / "sc1.jpg"
    img_file.write_bytes(b"fake-jpg-bytes")

    db.add(
        MediaAsset(
            workspace_id=str(ws.id),
            script_id=str(script.id),
            section_id="sec_1",
            asset_type="tts",
            provider="mock",
            model="mock-tts",
            storage_path=str(audio_file),
            storage_url="/media/sec1.mp3",
            mime_type="audio/mpeg",
            file_size_bytes=audio_file.stat().st_size,
            duration_seconds=5,
            status="ready",
            source_license="cc-by",
            source_creator="Jane Doe",
            source_url="https://example.com/asset",
        )
    )
    db.add(
        MediaAsset(
            workspace_id=str(ws.id),
            script_id=str(script.id),
            scene_id=str(scene.id),
            asset_type="image",
            provider="mock",
            model="mock-image",
            storage_path=str(img_file),
            storage_url="/media/sc1.jpg",
            mime_type="image/jpeg",
            file_size_bytes=img_file.stat().st_size,
            status="ready",
            source_license="cc-by",
            source_creator="Jane Doe",
            source_url="https://example.com/asset",
        )
    )
    db.commit()
    return user, ws, script, scene, report


def _make_render(db, script, user_id, status="succeeded", render_id="render-1", tmp_path=None):
    out = tmp_path / "out.mp4"
    out.write_bytes(b"fake-mp4-bytes")
    render = VideoRender(
        id=render_id,
        workspace_id=str(script.workspace_id),
        script_id=str(script.id),
        status=status,
        progress=100,
        preset="9:16",
        width=1080,
        height=1920,
        fps=25,
        bitrate="2500k",
        output_path=str(out),
        output_url=f"/api/v1/video/renders/{render_id}/file",
        mime_type="video/mp4",
        file_size_bytes=out.stat().st_size,
        duration_seconds=10,
    )
    db.add(render)
    db.commit()
    return render


def _make_qa_pass(db, render_id, script, user_id):
    qa = VideoQAReport(
        id=f"qa-{render_id}",
        workspace_id=str(script.workspace_id),
        render_id=render_id,
        script_id=str(script.id),
        overall_status="pass",
        checks=[],
        report={},
        checked_by=user_id,
    )
    db.add(qa)
    db.commit()


def _make_qa_fail(db, render_id, script, user_id):
    qa = VideoQAReport(
        id=f"qa-fail-{render_id}",
        workspace_id=str(script.workspace_id),
        render_id=render_id,
        script_id=str(script.id),
        overall_status="fail",
        checks=[
            {
                "check_id": "qa-video-resolution",
                "name": "Resolution matches preset",
                "status": "fail",
                "severity": "high",
                "evidence": {"expected": "1080x1920", "actual": "640x480"},
                "suggested_fix": "Re-render",
            }
        ],
        report={},
        checked_by=user_id,
    )
    db.add(qa)
    db.commit()


# ---------------------------------------------------------------------------
# create_approval / idempotency
# ---------------------------------------------------------------------------


def test_create_approval(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_pass(db, str(render.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render.id), str(user.id))
    assert approval["decision"] == "pending"
    assert approval["render_id"] == str(render.id)
    assert approval["script_id"] == str(script.id)
    assert approval["bound_render_id"] == str(render.id)

    # Idempotency: same render returns the same pending approval.
    approval2 = approval_service.create_approval(db, str(render.id), str(user.id))
    assert approval2["id"] == approval["id"]


def test_create_approval_requires_succeeded_render(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), status="queued", tmp_path=tmp_path)

    with pytest.raises(InvalidInputError):
        approval_service.create_approval(db, str(render.id), str(user.id))


# ---------------------------------------------------------------------------
# decide
# ---------------------------------------------------------------------------


def test_decide_approve(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_pass(db, str(render.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render.id), str(user.id))
    decided = approval_service.decide_approval(
        db, str(approval["id"]), str(user.id), "approved", "Looks good"
    )
    assert decided["decision"] == "approved"
    assert decided["reviewer_id"] == str(user.id)
    assert decided["reviewer_name"] == str(user.email)
    assert decided["comments"] == "Looks good"
    assert decided["decision_at"] is not None


def test_decide_approve_blocked_by_qa_fail(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_fail(db, str(render.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render.id), str(user.id))
    with pytest.raises(ConflictError):
        approval_service.decide_approval(db, str(approval["id"]), str(user.id), "approved", "ok")


def test_decide_approve_allowed_with_warning(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "approval_allow_warnings", True)
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)

    # QA warning (not fail)
    qa = VideoQAReport(
        id="qa-warn",
        workspace_id=str(script.workspace_id),
        render_id=str(render.id),
        script_id=str(script.id),
        overall_status="warning",
        checks=[
            {
                "check_id": "qa-video-audio-silence",
                "name": "No prolonged audio silence",
                "status": "warning",
                "severity": "medium",
                "evidence": {"silence_count": 1},
                "suggested_fix": "Add voiceover",
            }
        ],
        report={},
        checked_by=str(user.id),
    )
    db.add(qa)
    db.commit()

    approval = approval_service.create_approval(db, str(render.id), str(user.id))
    decided = approval_service.decide_approval(
        db, str(approval["id"]), str(user.id), "approved", "ok with warning"
    )
    assert decided["decision"] == "approved"


def test_decide_reject(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_pass(db, str(render.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render.id), str(user.id))
    decided = approval_service.decide_approval(
        db, str(approval["id"]), str(user.id), "rejected", "Needs work"
    )
    assert decided["decision"] == "rejected"

    # Cannot decide again.
    with pytest.raises(ConflictError):
        approval_service.decide_approval(
            db, str(approval["id"]), str(user.id), "approved", "now ok"
        )


def test_decide_changes_requested(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_pass(db, str(render.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render.id), str(user.id))
    decided = approval_service.decide_approval(
        db, str(approval["id"]), str(user.id), "changes_requested", "Fix scene 2"
    )
    assert decided["decision"] == "changes_requested"


def test_decide_unknown_decision(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_pass(db, str(render.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render.id), str(user.id))
    with pytest.raises(InvalidInputError):
        approval_service.decide_approval(
            db, str(approval["id"]), str(user.id), "maybe", "unsure"
        )


# ---------------------------------------------------------------------------
# resubmit
# ---------------------------------------------------------------------------


def test_resubmit_after_rejection(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render1 = _make_render(db, script, str(user.id), render_id="render-1", tmp_path=tmp_path)
    _make_qa_pass(db, str(render1.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render1.id), str(user.id))
    approval_service.decide_approval(
        db, str(approval["id"]), str(user.id), "rejected", "Needs work"
    )

    render2 = _make_render(
        db, script, str(user.id), render_id="render-2", tmp_path=tmp_path
    )
    _make_qa_pass(db, str(render2.id), script, str(user.id))

    resubmitted = approval_service.resubmit_approval(
        db, str(approval["id"]), str(user.id), new_render_id=str(render2.id)
    )
    assert resubmitted["decision"] == "pending"
    assert resubmitted["render_id"] == str(render2.id)
    assert resubmitted["id"] != str(approval["id"])

    # Old approval is now rejected.
    old = approval_service.get_approval(db, str(approval["id"]), str(user.id))
    assert old["decision"] == "rejected"


# ---------------------------------------------------------------------------
# invalidation
# ---------------------------------------------------------------------------


def test_invalidation_on_new_render(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render1 = _make_render(db, script, str(user.id), render_id="render-1", tmp_path=tmp_path)
    _make_qa_pass(db, str(render1.id), script, str(user.id))

    approval1 = approval_service.create_approval(db, str(render1.id), str(user.id))

    render2 = _make_render(
        db, script, str(user.id), render_id="render-2", tmp_path=tmp_path
    )
    _make_qa_pass(db, str(render2.id), script, str(user.id))
    approval_service.create_approval(db, str(render2.id), str(user.id))

    # First approval should now be rejected (invalidated by new render).
    old = approval_service.get_approval(db, str(approval1["id"]), str(user.id))
    assert old["decision"] == "rejected"


def test_invalidation_on_script_content_change(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_pass(db, str(render.id), script, str(user.id))

    approval = approval_service.create_approval(db, str(render.id), str(user.id))

    # Simulate a content change (script revision bump).
    script.revision += 1
    db.commit()

    count = approval_service.invalidate_approvals_for_script(
        db, str(script.id), str(user.id), exclude_render_id=None
    )
    assert count == 1
    old = approval_service.get_approval(db, str(approval["id"]), str(user.id))
    assert old["decision"] == "rejected"


# ---------------------------------------------------------------------------
# ownership isolation
# ---------------------------------------------------------------------------


def test_ownership_isolation(db, tmp_path):
    user, ws, script, scene, report = _seed_studio_fixture(db, tmp_path)
    other = create_user(db, UserCreate(email="other@example.com", password="password123"))

    render = _make_render(db, script, str(user.id), tmp_path=tmp_path)
    _make_qa_pass(db, str(render.id), script, str(user.id))
    approval = approval_service.create_approval(db, str(render.id), str(user.id))

    # Other user cannot get the approval.
    with pytest.raises(NotFoundError):
        approval_service.get_approval(db, str(approval["id"]), str(other.id))

    # Other user cannot decide.
    with pytest.raises(NotFoundError):
        approval_service.decide_approval(
            db, str(approval["id"]), str(other.id), "approved", "nope"
        )
