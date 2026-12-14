"""Phase 7 QA API endpoint tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.ai.video.service import execute_render
from app.config import settings
from app.models.discovery import DiscoveredTopic, ResearchReport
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


def _seed_script_and_render(client, db, tmp_path: Path, email: str = "qa-api@example.com"):
    token = _register(client, email)
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.post(
        "/api/v1/workspaces", json={"name": "QA API WS"}, headers=headers
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches",
        json={"name": "QA Niche"},
        headers=headers,
    ).json()

    topic = DiscoveredTopic(
        workspace_id=ws["id"],
        niche_id=niche["id"],
        title="QA API Topic",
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

    supported = __import__("app.models.discovery", fromlist=["ResearchClaim"]).ResearchClaim(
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
        title="QA API Script",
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
        )
    )
    db.commit()
    return headers, ws, script


def _make_tiny_mp4(tmp_path: Path) -> Path:
    out = tmp_path / "tiny.mp4"
    import subprocess

    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=2:size=160x90:rate=25",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", "libx264", "-c:a", "aac",
            "-shortest", str(out),
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    return out


def test_qa_run_and_get(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    headers, ws, script = _seed_script_and_render(client, db, tmp_path)

    # Create a succeeded render
    render = VideoRender(
        id="render-qa-api",
        workspace_id=str(ws["id"]),
        script_id=str(script.id),
        status="succeeded",
        progress=100,
        preset="9:16",
        width=1080,
        height=1920,
        fps=25,
        bitrate="2500k",
        output_path=str(tmp_path / "placeholder.mp4"),
        output_url="/api/v1/video/renders/render-qa-api/file",
        mime_type="video/mp4",
        file_size_bytes=100,
        duration_seconds=2,
    )
    db.add(render)
    db.commit()

    # No QA report yet
    resp = client.get(
        f"/api/v1/video/renders/render-qa-api/qa", headers=headers
    )
    assert resp.status_code == 404

    # Run QA
    resp = client.post(
        f"/api/v1/video/renders/render-qa-api/qa", headers=headers
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["overall_status"] in ("pass", "warning", "fail")
    assert "checks" in body
    assert body["render_id"] == "render-qa-api"

    # Get QA report
    resp = client.get(
        f"/api/v1/video/renders/render-qa-api/qa", headers=headers
    )
    assert resp.status_code == 200
    body2 = resp.json()
    assert body2["overall_status"] == body["overall_status"]


def test_qa_recheck(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    headers, ws, script = _seed_script_and_render(client, db, tmp_path)

    render = VideoRender(
        id="render-qa-recheck",
        workspace_id=str(ws["id"]),
        script_id=str(script.id),
        status="succeeded",
        progress=100,
        preset="9:16",
        width=1080,
        height=1920,
        fps=25,
        bitrate="2500k",
        output_path=str(tmp_path / "placeholder.mp4"),
        output_url="/api/v1/video/renders/render-qa-recheck/file",
        mime_type="video/mp4",
        file_size_bytes=100,
        duration_seconds=2,
    )
    db.add(render)
    db.commit()

    resp = client.post(
        f"/api/v1/video/renders/render-qa-recheck/qa/recheck", headers=headers
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["render_id"] == "render-qa-recheck"


def test_qa_ownership_isolation(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    token_a = _register(client, "qa-owner@example.com")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    ws_a = client.post(
        "/api/v1/workspaces", json={"name": "QA Owner WS"}, headers=headers_a
    ).json()
    niche_a = client.post(
        f"/api/v1/workspaces/{ws_a['id']}/niches",
        json={"name": "QA Niche A"},
        headers=headers_a,
    ).json()

    token_b = _register(client, "qa-other@example.com")
    headers_b = {"Authorization": f"Bearer {token_b}"}

    topic = DiscoveredTopic(
        workspace_id=ws_a["id"],
        niche_id=niche_a["id"],
        title="Owner Topic",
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
        workspace_id=ws_a["id"],
        niche_id=niche_a["id"],
        topic_id=topic.id,
        provider="mock",
        model="mock-model",
        research_question="q",
        topic_overview="overview",
        key_findings=[],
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

    script = Script(
        workspace_id=ws_a["id"],
        niche_id=niche_a["id"],
        topic_id=topic.id,
        research_report_id=report.id,
        title="Owner Script",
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
                "narration_text": "Intro text.",
                "estimated_duration_seconds": 10,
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
    db.commit()

    render = VideoRender(
        id="render-qa-owner",
        workspace_id=str(ws_a["id"]),
        script_id=str(script.id),
        status="succeeded",
        progress=100,
        preset="9:16",
        width=1080,
        height=1920,
        fps=25,
        bitrate="2500k",
        output_path=str(tmp_path / "placeholder.mp4"),
        output_url="/api/v1/video/renders/render-qa-owner/file",
        mime_type="video/mp4",
        file_size_bytes=100,
        duration_seconds=2,
    )
    db.add(render)
    db.commit()

    # Other user cannot get QA report
    resp = client.get(
        "/api/v1/video/renders/render-qa-owner/qa", headers=headers_b
    )
    assert resp.status_code == 404

    # Other user cannot run QA
    resp = client.post(
        "/api/v1/video/renders/render-qa-owner/qa", headers=headers_b
    )
    assert resp.status_code == 404
