"""Tests for Phase 6 Video Production Engine service layer & Lite Mode durability."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.ai.video import service as video_service
from app.ai.video.renderer import FFmpegNotFoundError, RenderCancelledError
from app.ai.video.schemas import CreateRenderRequest
from app.config import settings
from app.database import init_sqlite_db
from app.errors import ConflictError, NotFoundError
from app.models.agent_run import AgentRun
from app.models.discovery import DiscoveredTopic, ResearchReport
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.video import VideoRender
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace


def _seed_studio_fixture(db, tmp_path: Path, email: str = "vid-svc@example.com"):
    user = create_user(db, UserCreate(email=email, password="password123"))
    ws = create_workspace(db, user.id, WorkspaceCreate(name="Video WS"))
    niche = create_niche(db, ws.id, NicheCreate(name="Video Niche"))

    topic = DiscoveredTopic(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        title="Episodic Space Cat Story",
        description="Recurring character explainer",
        content_angle="Story",
        suggested_format="vertical_short",
        target_audience="Families",
        why_relevant="Engaging visual storytelling",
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
        research_question="Story arc?",
        topic_overview="Overview",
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
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        research_report_id=str(report.id),
        title="Space Cat Episode 1",
        platform="instagram_reels",
        content_format="reels",
        language="English",
        target_audience="Families",
        tone="Playful",
        target_duration_seconds=30,
        content_objective="Entertain",
        active_sections=[
            {
                "section_id": "sec_1",
                "heading": "Hook",
                "narration_text": "Captain Whiskers floated past the Saturn rings.",
                "estimated_duration_seconds": 6,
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
        scene_purpose="Opening orbital shot",
        narration_excerpt="Captain Whiskers floated past the Saturn rings.",
        visual_concept="Orange tabby cat in miniature spacesuit near Saturn",
        shot_type="wide",
        camera_movement="slow zoom in",
        on_screen_text="EPISODE 1",
        estimated_duration_seconds=6,
        stock_keywords=["cat", "space"],
        image_prompt="Orange tabby cat astronaut orbiting Saturn, pixar lighting",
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
        )
    )
    db.commit()
    return user, ws, script, scene


def test_create_execute_idempotency_and_agent_run(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    user, _ws, script, _sc = _seed_studio_fixture(db, tmp_path)

    dispatched: list[str] = []
    job1 = video_service.create_render_job(
        db,
        str(script.id),
        str(user.id),
        CreateRenderRequest(preset="9:16", quality="draft", subtitle_format="ass"),
        dispatcher=lambda rid, sid, uid, pname: dispatched.append(rid) or "task-1",
    )
    job2 = video_service.create_render_job(
        db,
        str(script.id),
        str(user.id),
        CreateRenderRequest(preset="9:16", quality="draft", subtitle_format="ass"),
        dispatcher=lambda rid, sid, uid, pname: dispatched.append(rid) or "task-2",
    )
    assert job1["id"] == job2["id"]
    assert len(dispatched) == 1

    def _fake_renderer(**kwargs):
        out: Path = kwargs["output_path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"MP4_BYTES_OK")
        kwargs["progress_cb"](50)
        return {"output_path": str(out), "duration_seconds": 6, "file_size_bytes": 12}

    done = video_service.execute_render(
        db,
        job1["id"],
        str(user.id),
        renderer_fn=_fake_renderer,
    )
    assert done["status"] == "succeeded"
    assert done["progress"] == 100
    assert done["file_size_bytes"] == 12
    assert done["output_url"] == f"/api/v1/video/renders/{job1['id']}/file"
    assert done["agent_run_id"] is not None

    run = db.query(AgentRun).filter(AgentRun.id == done["agent_run_id"]).first()
    assert run is not None
    assert run.agent_name == "video_render"
    assert run.provider == "ffmpeg"
    assert float(run.estimated_cost) == 0.0

    # force_regenerate creates a fresh job rather than reusing idempotent match
    job3 = video_service.create_render_job(
        db,
        str(script.id),
        str(user.id),
        CreateRenderRequest(preset="9:16", quality="draft", force_regenerate=True),
    )
    assert job3["id"] != job1["id"]


def test_execute_render_missing_ffmpeg_records_failure(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    monkeypatch.setattr("app.ai.video.renderer.shutil.which", lambda _name: None)
    user, _ws, script, _sc = _seed_studio_fixture(db, tmp_path, "no-ffmpeg@example.com")

    job = video_service.create_render_job(db, str(script.id), str(user.id))
    with pytest.raises(FFmpegNotFoundError):
        video_service.execute_render(db, job["id"], str(user.id))

    failed = video_service.get_render(db, job["id"], str(user.id))
    assert failed["status"] == "failed"
    assert failed["error_code"] == "FFMPEG_NOT_FOUND"


def test_cancel_retry_and_stale_lease_recovery(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    monkeypatch.setattr(settings, "video_max_retries", 2)
    user, _ws, script, _sc = _seed_studio_fixture(db, tmp_path, "retry-svc@example.com")

    job = video_service.create_render_job(db, str(script.id), str(user.id))

    def _cancelling_renderer(**_kwargs):
        raise RenderCancelledError("cancelled during encode")

    cancelled = video_service.execute_render(
        db, job["id"], str(user.id), renderer_fn=_cancelling_renderer
    )
    assert cancelled["status"] == "cancelled"

    retried = video_service.retry_render(db, job["id"], str(user.id))
    assert retried["attempt"] == 2
    assert retried["retry_of_id"] == job["id"]

    # Simulate crashed worker with expired lease
    row = db.query(VideoRender).filter(VideoRender.id == retried["id"]).first()
    row.status = "running"
    row.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=30)
    db.commit()

    recovered = video_service.recover_stale_video_renders(db)
    assert recovered == 1
    after = video_service.get_render(db, retried["id"], str(user.id))
    assert after["status"] == "failed"
    assert after["error_code"] == "WORKER_INTERRUPTED"

    # Retrying succeeds once up to max_retries=2 -> attempt 3 allowed, attempt 4 blocked
    third = video_service.retry_render(db, retried["id"], str(user.id))
    assert third["attempt"] == 3
    row3 = db.query(VideoRender).filter(VideoRender.id == third["id"]).first()
    row3.status = "failed"
    db.commit()
    with pytest.raises(ConflictError):
        video_service.retry_render(db, third["id"], str(user.id))


def test_ownership_and_missing_music_isolation(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    owner, _ws, script, _sc = _seed_studio_fixture(db, tmp_path, "owner-vid@example.com")
    other = create_user(db, UserCreate(email="other-vid@example.com", password="password123"))

    job = video_service.create_render_job(db, str(script.id), str(owner.id))
    with pytest.raises(NotFoundError):
        video_service.get_render(db, job["id"], str(other.id))
    with pytest.raises(NotFoundError):
        video_service.cancel_render(db, job["id"], str(other.id))
    with pytest.raises(NotFoundError):
        video_service.create_render_job(
            db,
            str(script.id),
            str(owner.id),
            CreateRenderRequest(background_music_asset_id=str(uuid.uuid4())),
        )


def test_lite_mode_sqlite_restart_persistence_and_recovery(tmp_path, monkeypatch):
    db_file = tmp_path / "lite_video.db"
    video_dir = tmp_path / "lite_videos"
    monkeypatch.setattr(settings, "video_storage_path", str(video_dir))

    def _make_engine():
        eng = create_engine(
            f"sqlite:///{db_file}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )

        @event.listens_for(eng, "connect")
        def _pragmas(conn, _rec):
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()

        return eng

    eng1 = _make_engine()
    init_sqlite_db(eng1)
    Session1 = sessionmaker(bind=eng1, expire_on_commit=False)
    s1 = Session1()
    try:
        user, _ws, script, _sc = _seed_studio_fixture(s1, tmp_path, "lite-vid@example.com")
        job = video_service.create_render_job(s1, str(script.id), str(user.id))

        def _fake_renderer(**kwargs):
            out = kwargs["output_path"]
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"LITE_MP4")
            return {"output_path": str(out), "duration_seconds": 5, "file_size_bytes": 8}

        video_service.execute_render(s1, job["id"], str(user.id), renderer_fn=_fake_renderer)

        # Also leave a second running render whose lease expired before simulated crash
        crashed = video_service.create_render_job(
            s1, str(script.id), str(user.id), CreateRenderRequest(force_regenerate=True)
        )
        row = s1.query(VideoRender).filter(VideoRender.id == crashed["id"]).first()
        row.status = "running"
        row.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        s1.commit()
        uid, rid, cid = str(user.id), job["id"], crashed["id"]
    finally:
        s1.close()
        eng1.dispose()

    # Simulated process restart on fresh SQLite engine
    eng2 = _make_engine()
    init_sqlite_db(eng2)
    Session2 = sessionmaker(bind=eng2, expire_on_commit=False)
    s2 = Session2()
    try:
        assert video_service.recover_stale_video_renders(s2) == 1
        persisted = video_service.get_render(s2, rid, uid)
        assert persisted["status"] == "succeeded"
        path, mime, _fn = video_service.get_render_file_path(s2, rid, uid)
        assert path.read_bytes() == b"LITE_MP4"
        assert mime == "video/mp4"
        assert video_service.get_render(s2, cid, uid)["status"] == "failed"
    finally:
        s2.close()
        eng2.dispose()
