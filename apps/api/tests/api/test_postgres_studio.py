"""PostgreSQL integration tests for Phase 4 Content Studio."""

import json
import os
import socket
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.providers.mock import MockLLMProvider
from app.ai.studio import studio_service
from app.ai.studio.schemas import (
    CreateScriptRequest,
    GenerateMetadataRequest,
    GenerateStoryboardRequest,
    SaveVersionRequest,
    StudioContentConfig,
)
from app.database import Base
from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport, ResearchSource
from app.models.studio import ContentMetadata, Script, ScriptVersion, StoryboardScene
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


def test_pg_studio_full_persistence_and_version_restore(pg_session):
    user = create_user(
        pg_session,
        UserCreate(email=f"pg-studio-{uuid.uuid4()}@example.com", password="password123"),
    )
    ws = create_workspace(pg_session, user.id, WorkspaceCreate(name="PG Studio WS"))
    niche = create_niche(pg_session, ws.id, NicheCreate(name="PG Studio Niche"))
    topic = DiscoveredTopic(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        title="PG Ocean Acoustics",
        description="Sound in deep ocean",
        content_angle="Physics explainer",
        suggested_format="deep_dive_explainer",
        target_audience="Learners",
        why_relevant="Clear science story",
        research_status="researched",
        topic_status="approved",
        input_payload={"keywords": ["acoustics"]},
    )
    pg_session.add(topic)
    pg_session.commit()
    pg_session.refresh(topic)

    report = ResearchReport(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        provider="wikipedia",
        model="mock-model",
        research_question="How does sound travel in the ocean?",
        topic_overview="Sound travels faster in water than air.",
        key_findings=["SOFAR channel guides low-frequency sound"],
        research_confidence="high",
        input_payload={"topic_id": str(topic.id)},
        status="succeeded",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )
    pg_session.add(report)
    pg_session.commit()
    pg_session.refresh(report)

    src = ResearchSource(
        workspace_id=str(ws.id),
        research_report_id=str(report.id),
        url="https://en.wikipedia.org/wiki/SOFAR_channel",
        title="SOFAR channel",
        retrieved_at=datetime.now(timezone.utc),
        retrieved_from="wikipedia",
        access_status="ok",
    )
    pg_session.add(src)
    pg_session.commit()
    pg_session.refresh(src)

    claim = ResearchClaim(
        workspace_id=str(ws.id),
        research_report_id=str(report.id),
        claim_text="The SOFAR channel traps low-frequency acoustic waves.",
        claim_type="supported",
        confidence="high",
    )
    pg_session.add(claim)
    pg_session.commit()
    pg_session.refresh(claim)

    strat = studio_service.generate_strategy(
        pg_session,
        StudioContentConfig(
            research_report_id=str(report.id),
            platform="youtube_long",
            content_format="deep_dive_explainer",
            target_audience="Learners",
            target_duration_seconds=300,
            tone="Curious",
            language="English",
            content_objective="Explain SOFAR channel",
        ),
        str(user.id),
        lambda n, m: MockLLMProvider(),
    )

    queued = studio_service.create_queued_script(
        pg_session,
        CreateScriptRequest(research_report_id=str(report.id), strategy_id=strat["id"], platform="youtube_long"),
        str(user.id),
    )
    ready = studio_service.execute_script(
        pg_session, queued["id"], str(user.id), lambda n, m: MockLLMProvider()
    )
    assert ready["status"] == "ready"
    assert pg_session.get(Script, ready["id"]) is not None

    v2 = studio_service.save_version(
        pg_session, ready["id"], SaveVersionRequest(change_summary="PG v2"), str(user.id)
    )
    assert v2["version_number"] == 2
    assert pg_session.query(ScriptVersion).filter(ScriptVersion.script_id == ready["id"]).count() == 2

    scenes = studio_service.generate_storyboard(
        pg_session, ready["id"], GenerateStoryboardRequest(), str(user.id), lambda n, m: MockLLMProvider()
    )
    assert len(scenes) >= 1
    assert pg_session.query(StoryboardScene).filter(StoryboardScene.script_id == ready["id"]).count() >= 1

    meta = studio_service.generate_metadata(
        pg_session, ready["id"], GenerateMetadataRequest(), str(user.id), lambda n, m: MockLLMProvider()
    )
    assert meta["platform"] == "youtube_long"
    assert pg_session.query(ContentMetadata).filter(ContentMetadata.script_id == ready["id"]).count() == 1
