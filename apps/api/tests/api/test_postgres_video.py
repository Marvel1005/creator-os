"""PostgreSQL integration tests for Phase 6 Video Production Engine."""

from __future__ import annotations

import os
import socket
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.video import service as video_service
from app.ai.video.schemas import CreateRenderRequest
from app.config import settings
from app.database import Base
from app.models.discovery import DiscoveredTopic, ResearchReport
from app.models.studio import Script, StoryboardScene
from app.models.video import VideoRender
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace

DB_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/creatoros_test"


@pytest.fixture(scope="session")
def pg_engine():
    if os.environ.get("REQUIRE_PG_TESTS") != "1":
        try:
            with socket.create_connection(("localhost", 5432), timeout=0.5):
                pass
        except OSError:
            pytest.skip("PostgreSQL not reachable on localhost:5432")
    engine = create_engine(DB_URL, pool_pre_ping=True)
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def pg_session(pg_engine):
    connection = pg_engine.connect()
    transaction = connection.begin()
    session = sessionmaker(bind=connection)()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


def test_pg_video_render_persistence_retry_recovery_and_cascade(pg_session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "pg_videos"))
    monkeypatch.setattr(video_service, "detect_ffmpeg", lambda: "ffmpeg")

    user = create_user(
        pg_session,
        UserCreate(email=f"pg-vid-{uuid.uuid4()}@example.com", password="password123"),
    )
    ws = create_workspace(pg_session, user.id, WorkspaceCreate(name="PG Vid WS"))
    niche = create_niche(pg_session, ws.id, NicheCreate(name="PG Vid Niche"))

    topic = DiscoveredTopic(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        title="PG Tech Explainer",
        description="Tech explainer video",
        content_angle="Deep dive",
        suggested_format="long_form",
        target_audience="Engineers",
        why_relevant="Architecture walkthrough",
        research_status="researched",
        topic_status="approved",
        input_payload={},
    )
    pg_session.add(topic)
    pg_session.commit()

    report = ResearchReport(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        provider="mock",
        model="mock-model",
        research_question="How does it scale?",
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
    pg_session.add(report)
    pg_session.commit()

    script = Script(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        research_report_id=str(report.id),
        title="PG Architecture Walkthrough",
        platform="youtube_long",
        content_format="long_form",
        language="English",
        target_audience="Engineers",
        tone="Technical",
        target_duration_seconds=120,
        content_objective="Educate",
        active_sections=[
            {"section_id": "sec_1", "heading": "Intro", "narration_text": "Hello", "estimated_duration_seconds": 10}
        ],
        quality_metadata={},
        source_warnings=[],
        chosen_hook=None,
        input_payload={},
        provider="mock",
        model="mock-model",
        status="ready",
    )
    pg_session.add(script)
    pg_session.commit()

    scene = StoryboardScene(
        workspace_id=str(ws.id),
        script_id=str(script.id),
        scene_number=1,
        section_id="sec_1",
        scene_purpose="Diagram",
        narration_excerpt="Hello",
        visual_concept="System diagram",
        shot_type="wide",
        camera_movement="static",
        estimated_duration_seconds=10,
        stock_keywords=["server"],
        image_prompt="Clean architecture diagram",
    )
    pg_session.add(scene)
    pg_session.commit()

    job = video_service.create_render_job(
        pg_session,
        str(script.id),
        str(user.id),
        CreateRenderRequest(preset="16:9", quality="balanced"),
    )

    def _fake_renderer(**kwargs):
        out: Path = kwargs["output_path"]
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"PG_MP4")
        return {"output_path": str(out), "duration_seconds": 10, "file_size_bytes": 6}

    done = video_service.execute_render(
        pg_session, job["id"], str(user.id), renderer_fn=_fake_renderer
    )
    assert done["status"] == "succeeded"
    assert done["agent_run_id"] is not None

    # Stale lease recovery in Postgres
    crashed = video_service.create_render_job(
        pg_session,
        str(script.id),
        str(user.id),
        CreateRenderRequest(preset="1:1", force_regenerate=True),
    )
    row = pg_session.query(VideoRender).filter(VideoRender.id == crashed["id"]).first()
    row.status = "running"
    row.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=15)
    pg_session.commit()

    assert video_service.recover_stale_video_renders(pg_session) == 1
    retried = video_service.retry_render(pg_session, crashed["id"], str(user.id))
    assert retried["attempt"] == 2
    assert retried["retry_of_id"] == crashed["id"]

    # Cascade delete when parent script is deleted
    pg_session.delete(script)
    pg_session.commit()
    assert pg_session.query(VideoRender).filter(VideoRender.script_id == script.id).count() == 0
