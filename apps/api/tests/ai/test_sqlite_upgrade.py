"""Tests for upgrading an existing persistent Lite Mode SQLite database."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker

from app.ai.providers.mock import MockLLMProvider
from app.ai.studio import studio_service
from app.ai.studio.schemas import CreateScriptRequest, StudioContentConfig
from app.database import init_sqlite_db
from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport, ResearchSource
from app.sqlite_migrations import LATEST_SQLITE_SCHEMA_VERSION
from app.services.niche_service import create_niche
from app.schemas.niche import NicheCreate


def _sqlite_engine_with_pragmas(url: str):
    eng = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(eng, "connect")
    def _configure(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    return eng


def test_sqlite_upgrades_legacy_phase2_db_preserving_records(tmp_path):
    db_file = tmp_path / "legacy_lite.db"
    user_id = str(uuid.uuid4())
    ws_id = str(uuid.uuid4())
    niche_id = str(uuid.uuid4())
    run_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    # 1. Create a pre-0003 SQLite database (no idempotency_key, celery_task_id,
    #    lease_expires_at on agent_runs, and no Phase 3 / Phase 4 tables) with live rows.
    raw_conn = sqlite3.connect(db_file)
    raw_conn.executescript(
        """
        CREATE TABLE users (
            id VARCHAR(36) PRIMARY KEY NOT NULL,
            email VARCHAR(320) NOT NULL UNIQUE,
            hashed_password VARCHAR(255) NOT NULL,
            is_active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        );
        CREATE TABLE workspaces (
            id VARCHAR(36) PRIMARY KEY NOT NULL,
            name VARCHAR(255) NOT NULL,
            description VARCHAR(1000),
            owner_id VARCHAR(36) NOT NULL REFERENCES users(id),
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        );
        CREATE TABLE niches (
            id VARCHAR(36) PRIMARY KEY NOT NULL,
            workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
            name VARCHAR(255) NOT NULL,
            description VARCHAR(1000),
            config JSON,
            is_active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        );
        CREATE TABLE agent_runs (
            id VARCHAR(36) PRIMARY KEY NOT NULL,
            workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id),
            niche_id VARCHAR(36) REFERENCES niches(id),
            agent_name VARCHAR(100) NOT NULL,
            provider VARCHAR(50) NOT NULL,
            model VARCHAR(120) NOT NULL,
            status VARCHAR(20) NOT NULL,
            input_payload JSON NOT NULL,
            output_payload JSON,
            error_code VARCHAR(100),
            error_message VARCHAR(1000),
            input_tokens INTEGER,
            output_tokens INTEGER,
            total_tokens INTEGER,
            estimated_cost NUMERIC(12, 6) NOT NULL DEFAULT 0,
            actual_cost NUMERIC(12, 6),
            duration_ms INTEGER NOT NULL DEFAULT 0,
            started_at DATETIME NOT NULL,
            completed_at DATETIME,
            created_at DATETIME NOT NULL,
            attempt INTEGER NOT NULL DEFAULT 1,
            retry_of_id VARCHAR(36)
        );
        """
    )
    raw_conn.execute(
        "INSERT INTO users (id, email, hashed_password, is_active, created_at, updated_at) "
        "VALUES (?, ?, ?, 1, ?, ?)",
        (user_id, "legacy@example.com", "hashed-pw", now, now),
    )
    raw_conn.execute(
        "INSERT INTO workspaces (id, name, description, owner_id, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (ws_id, "Legacy Workspace", "Preserved workspace", user_id, now, now),
    )
    raw_conn.execute(
        "INSERT INTO niches (id, workspace_id, name, description, config, is_active, created_at, updated_at) "
        "VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
        (niche_id, ws_id, "Legacy Niche", "Preserved niche", "{}", now, now),
    )
    raw_conn.execute(
        "INSERT INTO agent_runs (id, workspace_id, niche_id, agent_name, provider, model, status, "
        "input_payload, started_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (run_id, ws_id, niche_id, "idea_generator", "mock", "mock-model", "succeeded", "{}", now, now),
    )
    raw_conn.commit()
    raw_conn.close()

    # 2. Upgrade via init_sqlite_db() and verify migrations + idempotency
    url = f"sqlite:///{db_file}"
    eng = _sqlite_engine_with_pragmas(url)
    applied_first = init_sqlite_db(eng)
    assert applied_first == [1, 2, 3, 4, 5]
    applied_second = init_sqlite_db(eng)
    assert applied_second == []

    inspector = inspect(eng)
    agent_run_cols = {c["name"] for c in inspector.get_columns("agent_runs")}
    assert {"idempotency_key", "celery_task_id", "lease_expires_at"}.issubset(agent_run_cols)
    video_cols = {c["name"] for c in inspector.get_columns("video_renders")}
    assert {"attempt", "retry_of_id", "lease_expires_at", "render_duration_ms", "agent_run_id"}.issubset(
        video_cols
    )
    assert {
        "discovered_topics",
        "research_reports",
        "content_strategies",
        "scripts",
        "script_versions",
        "storyboard_scenes",
        "content_metadata",
        "media_assets",
        "video_renders",
        "lite_schema_migrations",
    }.issubset(set(inspector.get_table_names()))

    with eng.connect() as conn:
        journal_mode = conn.execute(text("PRAGMA journal_mode")).scalar()
        user_version = conn.execute(text("PRAGMA user_version")).scalar()
        preserved_user = conn.execute(
            text("SELECT email FROM users WHERE id = :uid"), {"uid": user_id}
        ).scalar()
        preserved_run = conn.execute(
            text("SELECT agent_name, idempotency_key, lease_expires_at FROM agent_runs WHERE id = :rid"),
            {"rid": run_id},
        ).fetchone()
    assert str(journal_mode).lower() == "wal"
    assert int(user_version) == LATEST_SQLITE_SCHEMA_VERSION
    assert preserved_user == "legacy@example.com"
    assert preserved_run is not None and preserved_run[0] == "idea_generator"

    # 3. Verify Phase 4 Content Studio can persist linked to the preserved user/workspace/niche
    Session = sessionmaker(bind=eng, expire_on_commit=False)
    db = Session()
    try:
        niche2 = create_niche(db, ws_id, NicheCreate(name="Upgraded Niche"))
        topic = DiscoveredTopic(
            workspace_id=ws_id,
            niche_id=niche2.id,
            title="Upgraded SQLite Studio Topic",
            description="Topic created after schema upgrade",
            content_angle="Explainer",
            suggested_format="tutorial",
            target_audience="Builders",
            why_relevant="Tests upgraded DB",
            research_status="researched",
            topic_status="approved",
            input_payload={"keywords": ["sqlite"]},
        )
        db.add(topic)
        db.commit()
        db.refresh(topic)

        report = ResearchReport(
            workspace_id=ws_id,
            niche_id=niche2.id,
            topic_id=topic.id,
            provider="wikipedia",
            model="mock-model",
            research_question="How does WAL work?",
            topic_overview="WAL preserves concurrent readers.",
            key_findings=["WAL appends changes"],
            research_confidence="high",
            input_payload={"topic_id": topic.id},
            status="succeeded",
            started_at=datetime.now(timezone.utc),
            completed_at=datetime.now(timezone.utc),
        )
        db.add(report)
        db.commit()
        db.refresh(report)

        src = ResearchSource(
            workspace_id=ws_id,
            research_report_id=report.id,
            url="https://sqlite.org/wal.html",
            title="SQLite WAL",
            retrieved_at=datetime.now(timezone.utc),
            retrieved_from="wikipedia",
            access_status="ok",
        )
        db.add(src)
        db.commit()
        db.refresh(src)

        clm = ResearchClaim(
            workspace_id=ws_id,
            research_report_id=report.id,
            claim_text="WAL mode allows concurrent reads alongside writes.",
            claim_type="supported",
            confidence="high",
        )
        db.add(clm)
        db.commit()
        db.refresh(clm)

        strat = studio_service.generate_strategy(
            db,
            StudioContentConfig(
                research_report_id=report.id,
                platform="youtube_long",
                content_format="tutorial",
                target_audience="Builders",
                target_duration_seconds=300,
                tone="Clear",
                language="English",
                content_objective="Explain WAL upgrades",
            ),
            user_id,
            lambda n, m: MockLLMProvider(),
        )
        queued = studio_service.create_queued_script(
            db,
            CreateScriptRequest(research_report_id=report.id, strategy_id=strat["id"], platform="youtube_long"),
            user_id,
        )
        script_json = json.dumps({
            "title": "Upgraded DB Script",
            "sections": [
                {
                    "section_id": "sec_1",
                    "section_type": "hook",
                    "heading": "Hook",
                    "narration_text": "Why does SQLite write-ahead logging stay so fast under concurrent read and write workloads?",
                    "estimated_duration_seconds": 30,
                    "visual_direction": "Opening title animation",
                    "on_screen_text": "Why WAL?",
                    "transition_instructions": "Cut",
                    "claim_ids": [],
                    "source_ids": [],
                    "editing_notes": "",
                },
                {
                    "section_id": "sec_2",
                    "section_type": "main_content",
                    "heading": "WAL Mode",
                    "narration_text": (
                        "WAL mode appends page modifications into a dedicated write-ahead log file so active "
                        "readers continue scanning consistent snapshots while a background writer commits new "
                        "transactions cleanly without blocking dashboards, Studio edits, or API lookups during persistent Lite Mode "
                        "operation across local creator workstations and single-node containers every day."
                    ),
                "estimated_duration_seconds": 180,
                    "visual_direction": "Diagram of readers and WAL file",
                    "on_screen_text": "SQLite WAL",
                    "transition_instructions": "Cut",
                    "claim_ids": [clm.id],
                    "source_ids": [src.id],
                    "editing_notes": "",
                },
                {
                    "section_id": "sec_3",
                    "section_type": "cta",
                    "heading": "Summary",
                    "narration_text": "Turn on WAL mode in Lite Mode deployments and subscribe for more architecture walkthroughs.",
                    "estimated_duration_seconds": 30,
                    "visual_direction": "Closing card",
                    "on_screen_text": "Enable WAL",
                    "transition_instructions": "Fade out",
                    "claim_ids": [],
                    "source_ids": [],
                    "editing_notes": "",
                },
            ],
            "quality_assessment": {
                "hook_strength_explanation": "Direct explanation.",
                "narrative_clarity_assessment": "Clear.",
                "research_coverage_summary": "Grounded in SQLite docs.",
                "unsupported_claim_warnings": [],
                "missing_evidence_warnings": [],
            },
        })
        ready = studio_service.execute_script(
            db, queued["id"], user_id, lambda n, m: MockLLMProvider(content=script_json)
        )
        assert ready["status"] == "ready"
        assert ready["current_version_number"] == 1
    finally:
        db.close()
        eng.dispose()
