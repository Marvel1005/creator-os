"""Phase 4 Content Studio unit, grounding, versioning, concurrency, and task tests."""

import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.exceptions import BudgetExceededError, InvalidInputError
from app.ai.providers.mock import MockLLMProvider
from app.ai.studio import studio_service
from app.ai.studio.grounding import compute_chapters_from_sections, evaluate_script_grounding
from app.ai.studio.schemas import (
    CreateScriptRequest,
    GenerateHooksRequest,
    GenerateMetadataRequest,
    GenerateStoryboardRequest,
    RegenerateHookRequest,
    SaveVersionRequest,
    ScriptUpdateRequest,
    SectionEditRequest,
    SectionRegenerateRequest,
    SelectHookRequest,
    StoryboardReorderRequest,
    StoryboardSceneEditRequest,
    StudioContentConfig,
)
from app.config import settings
from app.database import Base
from app.errors import ConflictError, NotFoundError
from app.models.agent_run import AgentRun
from app.models.discovery import (
    DiscoveredTopic,
    ResearchClaim,
    ResearchReport,
    ResearchSource,
)
from app.models.provider_usage import ProviderUsage
from app.models.studio import Script, ScriptVersion
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace, delete_workspace


def _setup_researched_topic(db, *, sources_count: int = 2, include_unsupported: bool = True):
    user = create_user(
        db, UserCreate(email=f"studio-{uuid.uuid4()}@example.com", password="password123")
    )
    ws = create_workspace(db, user.id, WorkspaceCreate(name="Studio WS"))
    niche = create_niche(db, ws.id, NicheCreate(name="Science"))
    topic = DiscoveredTopic(
        workspace_id=ws.id,
        niche_id=niche.id,
        title="How Geothermal Energy Works",
        description="Deep dive on geothermal power plants",
        content_angle="Engineering breakdown",
        suggested_format="deep_dive_explainer",
        target_audience="Students",
        why_relevant="Clean energy basics",
        research_status="researched",
        topic_status="approved",
        input_payload={"keywords": ["geothermal"]},
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)

    report = ResearchReport(
        workspace_id=ws.id,
        niche_id=niche.id,
        topic_id=topic.id,
        provider="wikipedia",
        model="mock-model",
        research_question="How does geothermal energy generate electricity?",
        topic_overview="Geothermal plants use subsurface steam or hot water to drive turbines.",
        key_findings=["Subsurface steam spins turbines", "Baseload power is continuous"],
        knowledge_gaps=["Regional drilling cost variance"],
        conflicting_information=[],
        research_confidence="high" if sources_count > 0 else "low",
        coverage_limitation="Wikipedia starting sources only.",
        input_payload={"topic_id": topic.id},
        status="succeeded",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    sources = []
    for i in range(sources_count):
        src = ResearchSource(
            workspace_id=ws.id,
            research_report_id=report.id,
            url=f"https://en.wikipedia.org/wiki/Geothermal_{i + 1}",
            title=f"Geothermal Source {i + 1}",
            publisher="Wikipedia",
            retrieved_at=datetime.now(timezone.utc),
            retrieved_from="wikipedia",
            access_status="ok",
            content_excerpt="Geothermal plants tap underground heat reservoirs.",
        )
        db.add(src)
        sources.append(src)
    db.commit()
    for s in sources:
        db.refresh(s)

    claims = []
    if sources_count > 0:
        c1 = ResearchClaim(
            workspace_id=ws.id,
            research_report_id=report.id,
            claim_text="Geothermal power uses subsurface heat to spin steam turbines.",
            claim_type="supported",
            confidence="high",
        )
        db.add(c1)
        claims.append(c1)
        if include_unsupported:
            c2 = ResearchClaim(
                workspace_id=ws.id,
                research_report_id=report.id,
                claim_text="Every home will run on geothermal by 2030.",
                claim_type="unsupported",
                confidence="low",
            )
            db.add(c2)
            claims.append(c2)
    db.commit()
    for c in claims:
        db.refresh(c)

    return user, ws, niche, topic, report, sources, claims


def _script_json(
    title: str,
    claim_ids: list[str],
    source_ids: list[str],
    *,
    include_unverified_stat: bool = False,
    main_duration: int = 180,
) -> str:
    body_text = (
        "Geothermal plants tap naturally heated underground water and steam reservoirs to spin industrial turbines "
        "around the clock, generating continuous baseload electricity without relying on sunlight or wind shifts. "
        "Engineers drill production wells into deep permeable rock formations, channel pressurized steam to the surface "
        "generator hall, and reinject cooled condensate back underground so the thermal reservoir stays balanced "
        "over decades of steady clean power operation."
    )
    if include_unverified_stat:
        body_text = (
            "A 2025 study proved 99.4% of factories switched overnight to geothermal steam turbines "
            "after cutting grid reliance completely without any transitional backup generators or storage."
        )
    return json.dumps({
        "title": title,
        "sections": [
            {
                "section_id": "sec_hook",
                "section_type": "hook",
                "heading": "Hook",
                "narration_text": (
                    "Beneath our feet sits a nonstop heat engine running quietly every single day "
                    "regardless of weather, clouds, or nighttime darkness."
                ),
                "estimated_duration_seconds": 15,
                "visual_direction": "Earth cross-section graphic",
                "on_screen_text": "Earth's Heat Engine",
                "transition_instructions": "Cut to diagram",
                "claim_ids": [],
                "source_ids": [],
                "editing_notes": "Keep fast",
            },
            {
                "section_id": "sec_main",
                "section_type": "main_content",
                "heading": "Core Mechanism",
                "narration_text": body_text,
                "estimated_duration_seconds": main_duration,
                "visual_direction": "Turbine animation",
                "on_screen_text": "Steam -> Turbine",
                "transition_instructions": "Dissolve",
                "claim_ids": claim_ids,
                "source_ids": source_ids,
                "editing_notes": "Verify diagram labels",
            },
            {
                "section_id": "sec_cta",
                "section_type": "cta",
                "heading": "Call to Action",
                "narration_text": (
                    "Share which clean energy engineering topic we should break down next in the comments below, "
                    "and subscribe for more deep dives."
                ),
                "estimated_duration_seconds": 15,
                "visual_direction": "Host on camera",
                "on_screen_text": "Comment below",
                "transition_instructions": "Fade out",
                "claim_ids": [],
                "source_ids": [],
                "editing_notes": "",
            },
        ],
        "quality_assessment": {
            "hook_strength_explanation": "Opens directly on a concrete physical contrast.",
            "narrative_clarity_assessment": "Clear progression from hook to mechanism to CTA.",
            "research_coverage_summary": "Grounded in Wikipedia geothermal overview.",
            "unsupported_claim_warnings": [],
            "missing_evidence_warnings": [],
        },
    })


def test_strategy_hooks_and_script_grounding_flow(db):
    user, ws, _niche, _topic, report, sources, claims = _setup_researched_topic(db)
    supported_id = claims[0].id
    source_id = sources[0].id

    # 1. Generate strategy (idempotent)
    cfg = StudioContentConfig(
        research_report_id=report.id,
        platform="youtube_long",
        content_format="deep_dive_explainer",
        target_audience="Students",
        target_duration_seconds=480,
        tone="Analytical",
        language="English",
        content_objective="Explain geothermal mechanics",
    )
    strat = studio_service.generate_strategy(db, cfg, str(user.id), lambda n, m: MockLLMProvider())
    strat_replay = studio_service.generate_strategy(db, cfg, str(user.id), lambda n, m: MockLLMProvider())
    assert strat["id"] == strat_replay["id"]

    # 2. Generate hooks, regenerate one hook, and select one
    hooks_payload = json.dumps({
        "hooks": [
            {
                "hook_id": "h1",
                "hook_text": "Why does the ground beneath Iceland power whole cities?",
                "hook_type": "question",
                "intended_audience_reaction": "Curiosity",
                "topic_fit_reason": "Connects directly to subsurface steam",
                "platform_suitability": "Strong opening question for YouTube",
            },
            {
                "hook_id": "h2",
                "hook_text": "Solar stops at night; underground heat never clocks out.",
                "hook_type": "contrarian",
                "intended_audience_reaction": "Surprise",
                "topic_fit_reason": "Highlights baseload reliability",
                "platform_suitability": "Crisp opening contrast",
            },
            {
                "hook_id": "h3",
                "hook_text": "One plant in Iceland runs on steam trapped miles underground.",
                "hook_type": "story_driven",
                "intended_audience_reaction": "Wonder",
                "topic_fit_reason": "Real-world engineering scale",
                "platform_suitability": "Visual documentary opener",
            },
        ]
    })
    with_hooks = studio_service.generate_hooks(
        db, strat["id"], GenerateHooksRequest(count=3), str(user.id),
        lambda n, m: MockLLMProvider(content=hooks_payload),
    )
    assert len(with_hooks["hooks"]) == 3

    regen_hook = json.dumps({
        "hook": {
            "hook_id": "h2",
            "hook_text": "What runs 24/7 beneath your feet without burning fuel?",
            "hook_type": "curiosity",
            "intended_audience_reaction": "Intrigue",
            "topic_fit_reason": "Focuses on continuous heat",
            "platform_suitability": "Clear YouTube hook",
        }
    })
    updated_hooks = studio_service.regenerate_single_hook(
        db, strat["id"], RegenerateHookRequest(hook_id="h2"), str(user.id),
        lambda n, m: MockLLMProvider(content=regen_hook),
    )
    assert any(h["hook_text"].startswith("What runs 24/7") for h in updated_hooks["hooks"])

    selected = studio_service.select_hook(
        db, strat["id"], SelectHookRequest(hook_id="h2"), str(user.id)
    )
    assert selected["selected_hook"]["hook_id"] == "h2"

    # 3. Generate script — verify hallucinated claim IDs are stripped & valid ones preserved
    script_payload = _script_json(
        "Geothermal Explained",
        claim_ids=[supported_id, "hallucinated-claim-999"],
        source_ids=[source_id, "hallucinated-source-999"],
    )
    queued = studio_service.create_queued_script(
        db,
        CreateScriptRequest(research_report_id=report.id, strategy_id=strat["id"], platform="youtube_long"),
        str(user.id),
    )
    ready = studio_service.execute_script(
        db, queued["id"], str(user.id), lambda n, m: MockLLMProvider(content=script_payload)
    )
    assert ready["status"] == "ready"
    assert ready["current_version_number"] == 1
    assert ready["input_tokens"] == 100
    assert ready["output_tokens"] == 50

    main_sec = next(s for s in ready["sections"] if s["section_id"] == "sec_main")
    assert main_sec["claim_ids"] == [supported_id]
    assert main_sec["source_ids"] == [source_id]
    assert main_sec["needs_review"] is False


def test_unsupported_claim_and_missing_evidence_warnings(db):
    user, _ws, _niche, _topic, report, sources, claims = _setup_researched_topic(
        db, sources_count=1, include_unsupported=True
    )
    unsupported_id = claims[1].id

    # Case A: script references unsupported claim AND includes unverified stat
    raw_sections = json.loads(_script_json(
        "Risky Draft",
        claim_ids=[unsupported_id],
        source_ids=[sources[0].id],
        include_unverified_stat=True,
    ))["sections"]

    cleaned, quality, _warnings = evaluate_script_grounding(
        raw_sections, report, sources, claims
    )
    main_sec = next(s for s in cleaned if s["section_id"] == "sec_main")
    assert main_sec["needs_review"] is True
    assert len(main_sec["review_reasons"]) >= 2
    assert quality["unsupported_claim_warnings"]
    assert quality["missing_evidence_warnings"]

    # Case B: zero-source report produces explicit source warning
    _u2, _w2, _n2, _t2, empty_report, empty_sources, empty_claims = _setup_researched_topic(
        db, sources_count=0
    )
    cleaned2, _q2, warnings2 = evaluate_script_grounding(
        raw_sections, empty_report, empty_sources, empty_claims
    )
    assert warnings2
    assert any(s["needs_review"] for s in cleaned2)


def test_section_regen_preserves_other_sections_and_versioning_restore_compare(db):
    user, _ws, _niche, _topic, report, sources, claims = _setup_researched_topic(db)
    script_payload = _script_json("Draft One", [claims[0].id], [sources[0].id])

    queued = studio_service.create_queued_script(
        db, CreateScriptRequest(research_report_id=report.id, platform="youtube_long"), str(user.id)
    )
    ready = studio_service.execute_script(
        db, queued["id"], str(user.id), lambda n, m: MockLLMProvider(content=script_payload)
    )

    # Edit hook manually
    edited = studio_service.edit_section(
        db,
        ready["id"],
        "sec_hook",
        SectionEditRequest(narration_text="Custom human-edited hook line."),
        str(user.id),
    )
    assert edited["sections"][0]["narration_text"] == "Custom human-edited hook line."
    assert edited["sections"][0]["edit_source"] == "manual"

    # Regenerate ONLY sec_cta — hook & main_content must remain untouched!
    cta_regen = json.dumps({
        "section": {
            "section_id": "sec_cta",
            "section_type": "cta",
            "heading": "Call to Action",
            "narration_text": "Subscribe for weekly clean-tech breakdowns.",
            "estimated_duration_seconds": 12,
            "visual_direction": "End screen cards",
            "on_screen_text": "Subscribe",
            "transition_instructions": "Fade",
            "claim_ids": [],
            "source_ids": [],
            "editing_notes": "",
        }
    })
    after_regen = studio_service.regenerate_section(
        db,
        ready["id"],
        "sec_cta",
        SectionRegenerateRequest(action="rewrite_cta"),
        str(user.id),
        lambda n, m: MockLLMProvider(content=cta_regen),
    )
    assert after_regen["sections"][0]["narration_text"] == "Custom human-edited hook line."
    assert after_regen["sections"][1]["narration_text"].startswith("Geothermal plants tap naturally heated underground water")
    assert after_regen["sections"][2]["narration_text"] == "Subscribe for weekly clean-tech breakdowns."

    # Save v2, compare v1 vs v2, restore v1 -> creates v3 cleanly without destroying v1/v2
    v2 = studio_service.save_version(
        db, ready["id"], SaveVersionRequest(change_summary="Hook + CTA update"), str(user.id)
    )
    assert v2["version_number"] == 2
    assert set(v2["changed_section_ids"]) == {"sec_hook", "sec_cta"}

    diff = studio_service.compare_versions(db, ready["id"], 1, 2, str(user.id))
    assert len(diff["section_diffs"]) == 2

    restored = studio_service.restore_version(db, ready["id"], 1, str(user.id))
    assert restored["current_version_number"] == 3
    assert restored["latest_edit_source"] == "restored"
    assert restored["sections"][0]["narration_text"].startswith("Beneath our feet sits a nonstop heat engine")
    versions = studio_service.list_versions(db, ready["id"], str(user.id))
    assert [v["version_number"] for v in versions] == [3, 2, 1]


def test_optimistic_concurrency_conflict_and_concurrent_version_creation(db):
    user, _ws, _niche, _topic, report, sources, claims = _setup_researched_topic(db)
    script_payload = _script_json("Concurrency Draft", [claims[0].id], [sources[0].id], main_duration=25)
    queued = studio_service.create_queued_script(
        db, CreateScriptRequest(research_report_id=report.id, platform="youtube_shorts", target_duration_seconds=45), str(user.id)
    )
    ready = studio_service.execute_script(
        db, queued["id"], str(user.id), lambda n, m: MockLLMProvider(content=script_payload)
    )
    # Shorts duration must be clamped <= 60 and chapters must NOT be emitted
    assert ready["target_duration_seconds"] == 45
    assert compute_chapters_from_sections("youtube_shorts", ready["sections"]) == []

    # Stale expected_revision must fail with 409 VERSION_CONFLICT
    with pytest.raises(ConflictError):
        studio_service.update_script(
            db,
            ready["id"],
            ScriptUpdateRequest(title="Stale Write", expected_revision=1),
            str(user.id),
        )

    # Multi-thread concurrent version saves on file-backed SQLite WAL must never collide
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = Path(tmpdir) / "concurrent_studio.db"
        file_engine = create_engine(
            f"sqlite:///{db_path}",
            connect_args={"check_same_thread": False, "timeout": 30},
        )
        try:
            with file_engine.begin() as conn:
                conn.exec_driver_sql("PRAGMA journal_mode=WAL")
            Base.metadata.create_all(bind=file_engine)
            LocalSess = sessionmaker(bind=file_engine, expire_on_commit=False)

            s0 = LocalSess()
            u, _w, _n, _t, rep, srcs, clms = _setup_researched_topic(s0)
            q = studio_service.create_queued_script(
                s0, CreateScriptRequest(research_report_id=rep.id, platform="instagram_reels"), str(u.id)
            )
            r = studio_service.execute_script(
                s0,
                q["id"],
                str(u.id),
                lambda n, m: MockLLMProvider(
                    content=_script_json("Concurrent Script Title", [clms[0].id], [srcs[0].id], main_duration=15)
                ),
            )
            assert r["status"] == "ready"
            script_id = r["id"]
            uid = str(u.id)
            s0.close()

            def _worker(idx: int):
                sess = LocalSess()
                try:
                    return studio_service.save_version(
                        sess, script_id, SaveVersionRequest(change_summary=f"save-{idx}"), uid
                    )["version_number"]
                finally:
                    sess.close()

            with ThreadPoolExecutor(max_workers=4) as pool:
                nums = sorted(pool.map(_worker, range(4)))
            assert nums == [2, 3, 4, 5]
        finally:
            file_engine.dispose()


def test_storyboard_metadata_and_budget_gate(db):
    user, ws, _niche, _topic, report, sources, claims = _setup_researched_topic(db)
    script_payload = _script_json("Story Draft", [claims[0].id], [sources[0].id])
    queued = studio_service.create_queued_script(
        db, CreateScriptRequest(research_report_id=report.id, platform="youtube_long"), str(user.id)
    )
    ready = studio_service.execute_script(
        db, queued["id"], str(user.id), lambda n, m: MockLLMProvider(content=script_payload)
    )

    # Storyboard generation & deterministic ordering + edit + reorder
    sb_json = json.dumps({
        "scenes": [
            {
                "scene_number": 99,
                "section_id": "sec_hook",
                "scene_purpose": "Open curiosity",
                "narration_excerpt": "Beneath our feet...",
                "visual_concept": "Cross section of Earth crust",
                "shot_type": "wide",
                "camera_movement": "zoom_in",
                "on_screen_text": "Heat Engine",
                "transition": "cut",
                "estimated_duration_seconds": 15,
                "stock_keywords": ["volcano", "steam"],
                "image_prompt": "Diagram of Earth geothermal crust",
            },
            {
                "scene_number": 100,
                "section_id": "nonexistent_sec",
                "scene_purpose": "Explain turbine",
                "narration_excerpt": "Geothermal plants convert...",
                "visual_concept": "Steam spinning turbine",
                "shot_type": "medium",
                "camera_movement": "pan",
                "on_screen_text": "Turbine",
                "transition": "dissolve",
                "estimated_duration_seconds": 30,
                "stock_keywords": ["power plant"],
                "image_prompt": "Clean geothermal steam turbine",
            },
        ]
    })
    scenes = studio_service.generate_storyboard(
        db, ready["id"], GenerateStoryboardRequest(), str(user.id),
        lambda n, m: MockLLMProvider(content=sb_json),
    )
    assert [s["scene_number"] for s in scenes] == [1, 2]
    assert scenes[1]["section_id"] == "sec_main"  # invalid section normalized deterministically

    edited_scene = studio_service.edit_storyboard_scene(
        db, ready["id"], scenes[0]["id"], StoryboardSceneEditRequest(shot_type="close_up"), str(user.id)
    )
    assert edited_scene["shot_type"] == "close_up"
    assert edited_scene["edit_source"] == "manual"

    reordered = studio_service.reorder_storyboard_scenes(
        db, ready["id"], StoryboardReorderRequest(scene_ids=[scenes[1]["id"], scenes[0]["id"]]), str(user.id)
    )
    assert reordered[0]["id"] == scenes[1]["id"]
    assert reordered[0]["scene_number"] == 1

    # Metadata generation includes deterministic chapters for youtube_long >= 120s
    meta = studio_service.generate_metadata(
        db, ready["id"], GenerateMetadataRequest(), str(user.id),
        lambda n, m: MockLLMProvider(),
    )
    assert len(meta["chapters"]) == 3
    assert meta["chapters"][0]["timestamp"] == "00:00"
    assert meta["chapters"][1]["timestamp"] == "00:15"

    # Paid provider blocked without budget authorization
    paid = MockLLMProvider()
    paid.capabilities.paid = True
    with pytest.raises(BudgetExceededError):
        studio_service.generate_metadata(
            db, ready["id"], GenerateMetadataRequest(), str(user.id), lambda n, m: paid
        )

    # Workspace delete cascades Phase 4 tables cleanly
    delete_workspace(db, ws.id, user.id)
    assert db.query(Script).filter(Script.workspace_id == ws.id).count() == 0
    assert db.query(ScriptVersion).filter(ScriptVersion.workspace_id == ws.id).count() == 0


def test_celery_studio_script_task_and_bounded_correction(db, monkeypatch):
    user, _ws, _niche, _topic, report, sources, claims = _setup_researched_topic(db)
    valid_json = _script_json("Celery Draft", [claims[0].id], [sources[0].id], main_duration=60)

    # Verify bounded correction works when first output is malformed
    corr_provider = MockLLMProvider(responses=["{broken", valid_json], input_tokens=30, output_tokens=20)
    q = studio_service.create_queued_script(
        db, CreateScriptRequest(research_report_id=report.id, platform="instagram_reels", target_duration_seconds=90), str(user.id)
    )
    res = studio_service.execute_script(
        db, q["id"], str(user.id), lambda n, m: corr_provider
    )
    assert res["status"] == "ready"
    assert res["input_tokens"] == 60
    assert res["output_tokens"] == 40

    # Verify Celery task body delegates cleanly to studio_service.execute_script
    from app.workers.tasks import studio_script_task

    q2 = studio_service.create_queued_script(
        db,
        CreateScriptRequest(
            research_report_id=report.id,
            platform="youtube_shorts",
            custom_instructions="Celery task check",
        ),
        str(user.id),
    )
    monkeypatch.setattr("app.database.SessionLocal", lambda: db)
    monkeypatch.setattr("app.ai.providers.factory.get_provider", lambda n=None, m=None: MockLLMProvider(content=valid_json))
    # Prevent task's finally: db.close() from closing our test fixture session
    monkeypatch.setattr(db, "close", lambda: None)

    task_out = studio_script_task(q2["id"], str(user.id))
    assert task_out["status"] == "ready"


def test_lite_mode_sqlite_wal_and_restart_persistence(tmp_path):
    from sqlalchemy.orm import sessionmaker

    db_file = tmp_path / "lite_restart.db"
    url = f"sqlite:///{db_file}"

    # Boot 1: initialize tables, create user/workspace/research/script/version
    eng1 = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    with eng1.begin() as conn:
        conn.exec_driver_sql("PRAGMA journal_mode=WAL")
    Base.metadata.create_all(bind=eng1)
    S1 = sessionmaker(bind=eng1, expire_on_commit=False)
    s1 = S1()
    u, _w, _n, _t, rep, srcs, clms = _setup_researched_topic(s1)
    q = studio_service.create_queued_script(
        s1, CreateScriptRequest(research_report_id=rep.id, platform="youtube_long"), str(u.id)
    )
    r = studio_service.execute_script(
        s1, q["id"], str(u.id),
        lambda n, m: MockLLMProvider(content=_script_json("Restart Persist", [clms[0].id], [srcs[0].id])),
    )
    assert r["status"] == "ready"
    uid = str(u.id)
    sid = r["id"]
    s1.close()
    eng1.dispose()

    # Boot 2: fresh engine & session (simulating app restart) must read full script + version
    eng2 = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})
    S2 = sessionmaker(bind=eng2, expire_on_commit=False)
    s2 = S2()
    detail = studio_service.get_script_detail(s2, sid, uid)
    versions = studio_service.list_versions(s2, sid, uid)
    s2.close()
    eng2.dispose()

    assert detail["title"] == "Restart Persist"
    assert len(versions) == 1
    assert versions[0]["version_number"] == 1


def test_exact_hook_count_correction_and_failure(db):
    from app.ai.exceptions import StructuredOutputError

    user, _ws, _niche, _topic, report, _sources, _claims = _setup_researched_topic(db)
    strat = studio_service.generate_strategy(
        db,
        StudioContentConfig(
            research_report_id=report.id,
            platform="youtube_shorts",
            content_format="quick_fact",
            target_audience="Students",
            target_duration_seconds=45,
            tone="Crisp",
            language="English",
            content_objective="Hook viewers fast",
        ),
        str(user.id),
        lambda n, m: MockLLMProvider(),
    )

    def _mk_hooks(n: int) -> str:
        return json.dumps({
            "hooks": [
                {
                    "hook_id": f"h{i}",
                    "hook_text": f"Hook option number {i} for geothermal",
                    "hook_type": "curiosity",
                    "intended_audience_reaction": "Curiosity",
                    "topic_fit_reason": "Matches subsurface heat topic",
                    "platform_suitability": "Strong Shorts opener",
                }
                for i in range(1, n + 1)
            ]
        })

    seen_prompts = []

    class _CapturingMock(MockLLMProvider):
        def generate(self, messages, config):
            seen_prompts.append("\n".join(m.content for m in messages))
            return super().generate(messages, config)

    # 2 hooks returned when 3 requested -> bounded correction -> 3 hooks persisted + tokens summed
    ok = studio_service.generate_hooks(
        db,
        strat["id"],
        GenerateHooksRequest(count=3),
        str(user.id),
        lambda n, m: _CapturingMock(responses=[_mk_hooks(2), _mk_hooks(3)], input_tokens=30, output_tokens=15),
    )
    assert len(ok["hooks"]) == 3
    assert len(seen_prompts) == 2
    assert "Expected exactly 3 hooks, got 2" in seen_prompts[1]
    latest_run = db.query(AgentRun).filter(AgentRun.agent_name == "studio_hooks").order_by(AgentRun.created_at.desc()).first()
    assert latest_run is not None
    assert latest_run.status == "succeeded"
    assert latest_run.input_tokens == 60 and latest_run.output_tokens == 30 and latest_run.total_tokens == 90

    # Still wrong count after bounded correction -> fails clearly & records accumulated tokens on failed run
    with pytest.raises(StructuredOutputError, match="Expected exactly 4 hooks, got 2"):
        studio_service.generate_hooks(
            db,
            strat["id"],
            GenerateHooksRequest(count=4),
            str(user.id),
            lambda n, m: MockLLMProvider(responses=[_mk_hooks(2), _mk_hooks(2)], input_tokens=25, output_tokens=10),
        )
    failed_run = db.query(AgentRun).filter(AgentRun.agent_name == "studio_hooks").order_by(AgentRun.created_at.desc()).first()
    assert failed_run is not None
    assert failed_run.status == "failed"
    assert failed_run.input_tokens == 50 and failed_run.output_tokens == 20 and failed_run.total_tokens == 70


def test_script_quality_grounding_rejects_single_section_placeholders_and_ungrounded(db):
    user, _ws, _niche, _topic, report, sources, claims = _setup_researched_topic(db)
    supported_id = claims[0].id
    source_id = sources[0].id

    # Case 1: Single-section script rejected -> bounded correction produces valid multi-section grounded script
    single_section = json.dumps({
        "title": "Single Section Stub",
        "sections": [
            {
                "section_id": "sec_1",
                "section_type": "hook",
                "heading": "Only Hook",
                "narration_text": "One section only without body or call to action.",
                "estimated_duration_seconds": 45,
                "visual_direction": "Host talking head",
                "claim_ids": [supported_id],
                "source_ids": [source_id],
            }
        ],
        "quality_assessment": {
            "hook_strength_explanation": "Short.",
            "narrative_clarity_assessment": "Incomplete.",
            "research_coverage_summary": "Partial.",
        },
    })
    valid_shorts = _script_json("Multi Section Shorts", [supported_id], [source_id])

    seen_prompts = []

    class _CaptureProvider(MockLLMProvider):
        def generate(self, messages, config):
            seen_prompts.append("\n".join(m.content for m in messages))
            return super().generate(messages, config)

    q1 = studio_service.create_queued_script(
        db,
        CreateScriptRequest(
            research_report_id=report.id, platform="youtube_shorts", target_duration_seconds=45
        ),
        str(user.id),
    )
    # Wait: total_duration in _script_json is 150s vs 45s target (max_planned=105s) -> adjust durations for 45s test
    shorts_payload = json.loads(valid_shorts)
    shorts_payload["sections"][0]["estimated_duration_seconds"] = 8
    shorts_payload["sections"][1]["estimated_duration_seconds"] = 27
    shorts_payload["sections"][2]["estimated_duration_seconds"] = 10
    r1 = studio_service.execute_script(
        db,
        q1["id"],
        str(user.id),
        lambda n, m: _CaptureProvider(responses=[single_section, json.dumps(shorts_payload)]),
    )
    assert r1["status"] == "ready"
    assert len(r1["sections"]) == 3
    assert len(seen_prompts) == 2
    assert "requires at least 3 distinct sections" in seen_prompts[1]

    # Case 2: Placeholder text ('str') and ungrounded claims (claim_ids=[]) never mark ready
    placeholder_stub = json.dumps({
        "title": "str",
        "sections": [
            {
                "section_id": f"sec_{i}",
                "section_type": "main_content",
                "heading": "str",
                "narration_text": "str.placeholder words here",
                "estimated_duration_seconds": 15,
                "visual_direction": "str",
                "claim_ids": [],
                "source_ids": [],
            }
            for i in range(1, 4)
        ],
        "quality_assessment": {
            "hook_strength_explanation": "Ok explanation.",
            "narrative_clarity_assessment": "Ok clarity.",
            "research_coverage_summary": "Ok summary.",
        },
    })
    q2 = studio_service.create_queued_script(
        db,
        CreateScriptRequest(
            research_report_id=report.id,
            platform="instagram_reels",
            target_duration_seconds=45,
            custom_instructions="placeholder rejection check",
        ),
        str(user.id),
    )
    r2 = studio_service.execute_script(
        db,
        q2["id"],
        str(user.id),
        lambda n, m: MockLLMProvider(responses=[placeholder_stub, placeholder_stub]),
    )
    assert r2["status"] == "failed"
    assert r2["error_code"] == "STRUCTURED_OUTPUT_ERROR"

    # Case 3: Ungrounded script (missing claim_ids when supported claims exist) fails cleanly
    ungrounded = shorts_payload.copy()
    ungrounded["sections"] = [dict(s, claim_ids=[], source_ids=[]) for s in shorts_payload["sections"]]
    ungrounded_str = json.dumps(ungrounded)
    q3 = studio_service.create_queued_script(
        db,
        CreateScriptRequest(
            research_report_id=report.id,
            platform="youtube_shorts",
            target_duration_seconds=45,
            custom_instructions="ungrounded rejection check",
        ),
        str(user.id),
    )
    r3 = studio_service.execute_script(
        db,
        q3["id"],
        str(user.id),
        lambda n, m: MockLLMProvider(responses=[ungrounded_str, ungrounded_str]),
    )
    assert r3["status"] == "failed"
    assert "supported claim_id" in (r3["error_message"] or "")


def test_truncated_provider_output_fails_clearly_with_accumulated_usage(db):
    from app.ai.exceptions import StructuredOutputError

    user, _ws, _niche, _topic, report, _sources, _claims = _setup_researched_topic(db)
    strat = studio_service.generate_strategy(
        db,
        StudioContentConfig(
            research_report_id=report.id,
            platform="youtube_shorts",
            content_format="quick_fact",
            target_audience="Students",
            target_duration_seconds=45,
            tone="Crisp",
            language="English",
            content_objective="Hook viewers fast",
        ),
        str(user.id),
        lambda n, m: MockLLMProvider(),
    )

    class _TruncatingMock(MockLLMProvider):
        def generate(self, messages, config):
            response = super().generate(messages, config)
            return response.model_copy(update={"finish_reason": "length"})

    with pytest.raises(StructuredOutputError, match="truncated"):
        studio_service.generate_hooks(
            db,
            strat["id"],
            GenerateHooksRequest(count=3),
            str(user.id),
            lambda n, m: _TruncatingMock(input_tokens=20, output_tokens=5),
        )

    failed_run = db.query(AgentRun).filter(AgentRun.agent_name == "studio_hooks").order_by(AgentRun.created_at.desc()).first()
    assert failed_run is not None
    assert failed_run.status == "failed"
    # Initial attempt + bounded correction both recorded
    assert failed_run.input_tokens == 40 and failed_run.output_tokens == 10
