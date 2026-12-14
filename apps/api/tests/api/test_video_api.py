"""Phase 6 Video Production Engine API endpoint tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from app.ai.video import service as video_service
from app.config import settings
from app.models.discovery import DiscoveredTopic, ResearchReport
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene


def _register(client, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


def _setup_workspace_script(client, db, tmp_path: Path, email: str = "vid-api@example.com"):
    token = _register(client, email)
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.post("/api/v1/workspaces", json={"name": "Vid WS"}, headers=headers).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches",
        json={"name": "Vid Niche"},
        headers=headers,
    ).json()

    topic = DiscoveredTopic(
        workspace_id=ws["id"],
        niche_id=niche["id"],
        title="Children's Counting Rhyme",
        description="Five little stars",
        content_angle="Playful kids song",
        suggested_format="vertical_short",
        target_audience="Kids",
        why_relevant="Rhythm & counting",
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
        research_question="Rhyme structure?",
        topic_overview="Simple rhyming couplets",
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
        workspace_id=ws["id"],
        niche_id=niche["id"],
        topic_id=topic.id,
        research_report_id=report.id,
        title="Five Little Stars",
        platform="youtube_shorts",
        content_format="vertical_short",
        language="English",
        target_audience="Kids",
        tone="Cheerful",
        target_duration_seconds=30,
        content_objective="Entertain",
        active_sections=[
            {
                "section_id": "sec_1",
                "heading": "Verse 1",
                "narration_text": "One bright star began to glow!",
                "estimated_duration_seconds": 5,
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
        script_id=script.id,
        scene_number=1,
        section_id="sec_1",
        scene_purpose="Star lights up night sky",
        narration_excerpt="One bright star began to glow!",
        visual_concept="Smiling cartoon star over night hills",
        shot_type="wide",
        camera_movement="gentle zoom",
        on_screen_text="1 STAR",
        estimated_duration_seconds=5,
        stock_keywords=["stars", "night"],
        image_prompt="Cute storybook smiling yellow star over blue hills",
    )
    db.add(scene)
    db.flush()

    audio_path = tmp_path / "verse1.mp3"
    audio_path.write_bytes(b"mp3-bytes")
    img_path = tmp_path / "star1.jpg"
    img_path.write_bytes(b"jpg-bytes")

    db.add(
        MediaAsset(
            workspace_id=ws["id"],
            script_id=script.id,
            section_id="sec_1",
            asset_type="tts",
            provider="mock",
            model="mock-tts",
            storage_path=str(audio_path),
            storage_url="/media/verse1.mp3",
            mime_type="audio/mpeg",
            file_size_bytes=len(b"mp3-bytes"),
            duration_seconds=5,
            status="ready",
        )
    )
    db.add(
        MediaAsset(
            workspace_id=ws["id"],
            script_id=script.id,
            scene_id=scene.id,
            asset_type="image",
            provider="mock",
            model="mock-image",
            storage_path=str(img_path),
            storage_url="/media/star1.jpg",
            mime_type="image/jpeg",
            file_size_bytes=len(b"jpg-bytes"),
            status="ready",
        )
    )
    db.commit()
    return headers, str(script.id)


def test_video_api_sync_render_stream_cancel_retry_and_isolation(client, db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "vid_out"))
    monkeypatch.setattr(video_service, "detect_ffmpeg", lambda: "ffmpeg")

    def _fake_render(**kwargs):
        out: Path = kwargs["output_path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"FAKE_MP4_PAYLOAD")
        return {"output_path": str(out), "duration_seconds": 5, "file_size_bytes": 16}

    monkeypatch.setattr(video_service, "render_video", _fake_render)

    headers, script_id = _setup_workspace_script(client, db, tmp_path)

    # Presets require auth & return all 3 aspect ratios
    assert client.get("/api/v1/video/presets").status_code == 401
    presets_res = client.get("/api/v1/video/presets", headers=headers)
    assert presets_res.status_code == 200
    assert {p["name"] for p in presets_res.json()} == {"9:16", "16:9", "1:1"}

    # Timeline preview shows audio + visual readiness without calling providers
    tl_res = client.get(f"/api/v1/video/scripts/{script_id}/timeline", headers=headers)
    assert tl_res.status_code == 200
    tl = tl_res.json()
    assert tl["audio_ready_count"] == 1
    assert tl["visuals_ready_count"] == 1
    assert tl["missing_assets"] == []

    # Synchronous render (?background=false) completes and exposes MP4 stream + download
    create_res = client.post(
        f"/api/v1/video/scripts/{script_id}/render?background=false",
        json={"preset": "9:16", "quality": "draft", "subtitle_format": "ass"},
        headers=headers,
    )
    assert create_res.status_code == 202, create_res.text
    rendered = create_res.json()
    assert rendered["status"] == "succeeded"
    render_id = rendered["id"]

    stream_res = client.get(f"/api/v1/video/renders/{render_id}/file", headers=headers)
    assert stream_res.status_code == 200
    assert stream_res.content == b"FAKE_MP4_PAYLOAD"
    assert stream_res.headers["content-type"] == "video/mp4"

    dl_res = client.get(f"/api/v1/video/renders/{render_id}/file?download=true", headers=headers)
    assert dl_res.status_code == 200
    assert "attachment" in dl_res.headers.get("content-disposition", "")

    # Cross-user isolation checks
    other_token = _register(client, "intruder-vid@example.com")
    other_headers = {"Authorization": f"Bearer {other_token}"}
    assert client.get(f"/api/v1/video/renders/{render_id}", headers=other_headers).status_code == 404
    assert client.get(f"/api/v1/video/renders/{render_id}/file", headers=other_headers).status_code == 404
    assert client.delete(f"/api/v1/video/renders/{render_id}", headers=other_headers).status_code == 404

    # Queued background render -> cancel -> retry lifecycle
    monkeypatch.setattr("app.api.v1.routes.video.dispatch_video_render", lambda r, s, u, p: "bg-task-1")
    bg_res = client.post(
        f"/api/v1/video/scripts/{script_id}/render?background=true",
        json={"preset": "16:9", "force_regenerate": True},
        headers=headers,
    )
    assert bg_res.status_code == 202
    bg_id = bg_res.json()["id"]
    assert bg_res.json()["status"] == "queued"

    cancel_res = client.post(f"/api/v1/video/renders/{bg_id}/cancel", headers=headers)
    assert cancel_res.status_code == 200
    assert cancel_res.json()["status"] == "cancelled"

    retry_res = client.post(
        f"/api/v1/video/renders/{bg_id}/retry?background=false", headers=headers
    )
    assert retry_res.status_code == 202
    retried = retry_res.json()
    assert retried["attempt"] == 2
    assert retried["retry_of_id"] == bg_id
    assert retried["status"] == "succeeded"

    # List renders & delete cleans up file
    list_res = client.get(f"/api/v1/video/scripts/{script_id}/renders", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()) == 3

    out_file = Path(rendered["output_path"])
    assert out_file.exists()
    del_res = client.delete(f"/api/v1/video/renders/{render_id}", headers=headers)
    assert del_res.status_code == 200
    assert not out_file.exists()
