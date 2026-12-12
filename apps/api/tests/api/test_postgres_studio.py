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
    script_payload = json.dumps({
        "title": "PG Ocean Acoustics Script",
        "sections": [
            {
                "section_id": "sec_1",
                "section_type": "hook",
                "heading": "Opening Hook",
                "narration_text": "How can a whale song travel across an entire ocean basin without fading away?",
                "estimated_duration_seconds": 30,
                "visual_direction": "Deep ocean wave visual",
                "on_screen_text": "Sound in Deep Ocean",
                "transition_instructions": "Cut",
                "claim_ids": [],
                "source_ids": [],
            },
            {
                "section_id": "sec_2",
                "section_type": "main_content",
                "heading": "SOFAR Channel",
                "narration_text": (
                    "The SOFAR channel traps low-frequency acoustic waves inside a horizontal ocean depth zone "
                    "where water temperature and pressure bend sound rays inward, preventing energy from scattering "
                    "into the surface or seabed across thousands of kilometers of continuous underwater travel "
                    "even when marine mammals communicate across entire oceanic basins between continents."
                ),
                "estimated_duration_seconds": 180,
                "visual_direction": "Acoustic refraction diagram",
                "on_screen_text": "SOFAR Sound Channel",
                "transition_instructions": "Dissolve",
                "claim_ids": [str(claim.id)],
                "source_ids": [str(src.id)],
            },
            {
                "section_id": "sec_3",
                "section_type": "cta",
                "heading": "Closing",
                "narration_text": "Leave a question about ocean acoustics below and follow for our next physics breakdown.",
                "estimated_duration_seconds": 30,
                "visual_direction": "End screen card",
                "on_screen_text": "Ask in Comments",
                "transition_instructions": "Fade",
                "claim_ids": [],
                "source_ids": [],
            },
        ],
        "quality_assessment": {
            "hook_strength_explanation": "Curiosity-driven physics hook.",
            "narrative_clarity_assessment": "Smooth progression.",
            "research_coverage_summary": "Grounded in SOFAR claim.",
            "unsupported_claim_warnings": [],
            "missing_evidence_warnings": [],
        },
    })
    ready = studio_service.execute_script(
        pg_session, queued["id"], str(user.id), lambda n, m: MockLLMProvider(content=script_payload)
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


def test_pg_studio_isolation_concurrency_and_restart_persistence(pg_engine):
    from concurrent.futures import ThreadPoolExecutor
    from app.errors import NotFoundError
    from app.models.user import User, Workspace

    SessionFactory = sessionmaker(bind=pg_engine, expire_on_commit=False)
    s = SessionFactory()
    created_ws_ids: list[str] = []
    created_user_ids: list[str] = []
    try:
        owner = create_user(
            s, UserCreate(email=f"pg-owner-{uuid.uuid4()}@example.com", password="password123")
        )
        other = create_user(
            s, UserCreate(email=f"pg-other-{uuid.uuid4()}@example.com", password="password123")
        )
        created_user_ids.extend([str(owner.id), str(other.id)])
        ws = create_workspace(s, owner.id, WorkspaceCreate(name="PG Concurrent WS"))
        created_ws_ids.append(str(ws.id))
        niche = create_niche(s, ws.id, NicheCreate(name="PG Concurrent Niche"))

        topic = DiscoveredTopic(
            workspace_id=str(ws.id),
            niche_id=str(niche.id),
            title="PG Concurrency & Isolation",
            description="Concurrency test topic",
            content_angle="Deep dive",
            suggested_format="deep_dive_explainer",
            target_audience="Engineers",
            why_relevant="Tests PG concurrent versions",
            research_status="researched",
            topic_status="approved",
            input_payload={"keywords": ["postgres"]},
        )
        s.add(topic)
        s.commit()
        s.refresh(topic)

        report = ResearchReport(
            workspace_id=str(ws.id),
            niche_id=str(niche.id),
            topic_id=str(topic.id),
            provider="wikipedia",
            model="mock-model",
            research_question="How does Postgres enforce FK & uniqueness?",
            topic_overview="Postgres uses MVCC and unique indexes.",
            key_findings=["MVCC snapshots"],
            research_confidence="high",
            input_payload={"topic_id": str(topic.id)},
            status="succeeded",
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
        )
        s.add(report)
        s.commit()
        s.refresh(report)

        queued = studio_service.create_queued_script(
            s, CreateScriptRequest(research_report_id=str(report.id), platform="youtube_shorts", target_duration_seconds=45), str(owner.id)
        )
        pg_script_payload = json.dumps({
            "title": "Postgres MVCC Shorts",
            "sections": [
                {
                    "section_id": "sec_1",
                    "section_type": "hook",
                    "heading": "Hook",
                    "narration_text": "How does PostgreSQL let two saves happen at once without corrupting versions?",
                    "estimated_duration_seconds": 10,
                    "visual_direction": "Split terminal visual",
                },
                {
                    "section_id": "sec_2",
                    "section_type": "main_content",
                    "heading": "Unique Index & Retry",
                    "narration_text": "Unique constraints reject duplicate version numbers while safe transactional retry increments cleanly.",
                    "estimated_duration_seconds": 25,
                    "visual_direction": "Transaction sequence diagram",
                },
                {
                    "section_id": "sec_3",
                    "section_type": "cta",
                    "heading": "Takeaway",
                    "narration_text": "Always back concurrency guarantees with database unique keys and clean retry handling.",
                    "estimated_duration_seconds": 10,
                    "visual_direction": "Checklist card",
                },
            ],
            "quality_assessment": {
                "hook_strength_explanation": "Technical hook.",
                "narrative_clarity_assessment": "Clear.",
                "research_coverage_summary": "Consistent.",
                "unsupported_claim_warnings": [],
                "missing_evidence_warnings": [],
            },
        })
        ready = studio_service.execute_script(
            s, queued["id"], str(owner.id), lambda n, m: MockLLMProvider(content=pg_script_payload)
        )
        script_id = ready["id"]
        owner_id = str(owner.id)
        other_id = str(other.id)

        # Workspace isolation check
        with pytest.raises(NotFoundError):
            studio_service.get_script_detail(s, script_id, other_id)
        s.close()

        # Concurrent version creation across separate PostgreSQL sessions
        def _save_in_thread(idx: int) -> int:
            ts = SessionFactory()
            try:
                res = studio_service.save_version(
                    ts, script_id, SaveVersionRequest(change_summary=f"PG concurrent {idx}"), owner_id
                )
                return int(res["version_number"])
            finally:
                ts.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            nums = list(pool.map(_save_in_thread, [1, 2]))
        assert sorted(nums) == [2, 3]

        # Restart persistence: brand-new engine & session reads committed versions + metadata
        fresh_engine = create_engine(DB_URL, pool_pre_ping=True)
        try:
            FreshSession = sessionmaker(bind=fresh_engine, expire_on_commit=False)
            fs = FreshSession()
            try:
                versions = studio_service.list_versions(fs, script_id, owner_id)
                assert [v["version_number"] for v in versions] == [3, 2, 1]
            finally:
                fs.close()
        finally:
            fresh_engine.dispose()
    finally:
        cleanup = SessionFactory()
        try:
            from app.services.workspace_service import delete_workspace
            for wid in created_ws_ids:
                ws_obj = cleanup.query(Workspace).filter(Workspace.id == wid).first()
                if ws_obj is not None:
                    delete_workspace(cleanup, wid, ws_obj.owner_id)
            for uid in created_user_ids:
                u_obj = cleanup.query(User).filter(User.id == uid).first()
                if u_obj is not None:
                    cleanup.delete(u_obj)
            cleanup.commit()
        finally:
            cleanup.close()
