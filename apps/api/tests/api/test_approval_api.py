"""Phase 8 Human Approval Centre — approval API endpoint tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.ai.video import approval_service
from app.config import settings
from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.video import VideoQAReport, VideoRender
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace


def _register(client, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


def _seed_and_render(client, db, tmp_path: Path, email="approval-api@example.com"):
    token = _register(client, email)
    headers = {"Authorization": f"Bearer {token}"}

    ws = client.post(
        "/api/v1/workspaces", json={"name": "Approval API WS"}, headers=headers
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches",
        json={"name": "Approval Niche"},
        headers=headers,
    ).json()

    topic = DiscoveredTopic(
        workspace_id=ws["id"],
        niche_id=niche["id"],
        title="Approval API Topic",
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
        workspace_id=ws["id"],
        niche_id=niche["id"],
        topic_id=topic.id,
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
        workspace_id=ws["id"],
        research_report_id=report.id,
        claim_text="Supported claim here.",
        claim_type="supported",
        confidence="high",
    )
    db.add(supported)
    db.flush()

    script = Script(
        workspace_id=ws["id"],
        niche_id=niche["id"],
        topic_id=topic.id,
        research_report_id=report.id,
        title="Approval API Script",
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
        workspace_id=ws["id"],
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
            workspace_id=ws["id"],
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
            workspace_id=ws["id"],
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

    # Create a succeeded render directly (bypassing ffmpeg).
    out = tmp_path / "out.mp4"
    out.write_bytes(b"fake-mp4-bytes")
    render = VideoRender(
        id="render-approval-api",
        workspace_id=str(ws["id"]),
        script_id=str(script.id),
        status="succeeded",
        progress=100,
        preset="9:16",
        width=1080,
        height=1920,
        fps=25,
        bitrate="2500k",
        output_path=str(out),
        output_url="/api/v1/video/renders/render-approval-api/file",
        mime_type="video/mp4",
        file_size_bytes=out.stat().st_size,
        duration_seconds=10,
    )
    db.add(render)
    db.commit()

    qa = VideoQAReport(
        id="qa-approval-api",
        workspace_id=str(ws["id"]),
        render_id="render-approval-api",
        script_id=str(script.id),
        overall_status="pass",
        checks=[],
        report={},
        checked_by=_current_user_id(client, headers),
    )
    db.add(qa)
    db.commit()

    return headers, ws, script, "render-approval-api"


def _current_user_id(client, headers: dict) -> str:
    resp = client.get("/api/v1/auth/me", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["id"]


def test_approval_crud_flow(client, db, tmp_path):
    headers, ws, script, render_id = _seed_and_render(client, db, tmp_path)

    # No approval yet.
    resp = client.get(
        f"/api/v1/video/renders/{render_id}/approval", headers=headers
    )
    assert resp.status_code == 404

    # Create approval.
    resp = client.post(
        f"/api/v1/video/renders/{render_id}/approval", headers=headers
    )
    assert resp.status_code == 200, resp.text
    approval = resp.json()
    assert approval["decision"] == "pending"
    assert approval["render_id"] == render_id

    # Get approval.
    resp = client.get(
        f"/api/v1/video/renders/{render_id}/approval", headers=headers
    )
    assert resp.status_code == 200
    assert resp.json()["decision"] == "pending"

    # Approve.
    resp = client.post(
        f"/api/v1/video/approvals/{approval['id']}/decide?decision=approved&comments=Looks%20good",
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    decided = resp.json()
    assert decided["decision"] == "approved"
    assert decided["reviewer_id"] is not None

    # Cannot decide again.
    resp = client.post(
        f"/api/v1/video/approvals/{approval['id']}/decide?decision=rejected",
        headers=headers,
    )
    assert resp.status_code == 409

    # List approvals (dashboard).
    resp = client.get("/api/v1/video/approvals", headers=headers)
    assert resp.status_code == 200
    listings = resp.json()
    assert any(a["id"] == approval["id"] for a in listings)


def test_approval_blocked_by_qa_fail(client, db, tmp_path):
    headers, ws, script, render_id = _seed_and_render(client, db, tmp_path)

    # Override QA to fail.
    qa = db.query(VideoQAReport).filter(
        VideoQAReport.render_id == render_id
    ).first()
    qa.overall_status = "fail"
    qa.checks = [
        {
            "check_id": "qa-video-resolution",
            "name": "Resolution matches preset",
            "status": "fail",
            "severity": "high",
            "evidence": {},
            "suggested_fix": "Fix",
        }
    ]
    db.commit()

    # Create approval (allowed), but deciding approve should fail.
    resp = client.post(
        f"/api/v1/video/renders/{render_id}/approval", headers=headers
    )
    assert resp.status_code == 200
    approval = resp.json()

    resp = client.post(
        f"/api/v1/video/approvals/{approval['id']}/decide?decision=approved",
        headers=headers,
    )
    assert resp.status_code == 409


def test_approval_ownership_isolation(client, db, tmp_path):
    headers_a, ws_a, script_a, render_id_a = _seed_and_render(
        client, db, tmp_path, email="approval-owner@example.com"
    )

    # Register a second user.
    token_b = _register(client, "approval-other@example.com")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Create approval as user A.
    resp = client.post(
        f"/api/v1/video/renders/{render_id_a}/approval", headers=headers_a
    )
    assert resp.status_code == 200
    approval = resp.json()

    # User B cannot get the approval.
    resp = client.get(
        f"/api/v1/video/renders/{render_id_a}/approval", headers=headers_b
    )
    assert resp.status_code == 404

    # User B cannot decide.
    resp = client.post(
        f"/api/v1/video/approvals/{approval['id']}/decide?decision=approved",
        headers=headers_b,
    )
    assert resp.status_code == 404


def test_dashboard_filters(client, db, tmp_path):
    headers, ws, script, render_id = _seed_and_render(client, db, tmp_path)

    # Create and approve.
    resp = client.post(
        f"/api/v1/video/renders/{render_id}/approval", headers=headers
    )
    assert resp.status_code == 200
    approval = resp.json()
    client.post(
        f"/api/v1/video/approvals/{approval['id']}/decide?decision=approved",
        headers=headers,
    )

    # List all.
    resp = client.get("/api/v1/video/approvals", headers=headers)
    assert resp.status_code == 200
    all_listings = resp.json()
    assert any(a["id"] == approval["id"] for a in all_listings)

    # Filter by decision=approved.
    resp = client.get(
        "/api/v1/video/approvals?decision=approved", headers=headers
    )
    assert resp.status_code == 200
    filtered = resp.json()
    assert all(a["decision"] == "approved" for a in filtered)
    assert any(a["id"] == approval["id"] for a in filtered)
