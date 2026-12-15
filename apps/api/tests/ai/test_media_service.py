"""Phase 5 media service tests (deterministic mocks, SQLite)."""

from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.ai.exceptions import InvalidInputError, ProviderError
from app.ai.media.media_service import (
    delete_media_asset,
    download_stock,
    generate_scene_image,
    generate_scene_video,
    generate_voiceover,
    get_media_asset,
    list_media_assets,
    list_media_requirements,
    regenerate_media_asset,
    search_stock,
)
from app.ai.media.providers.factory import get_media_provider_factory
from app.ai.media.providers.images.mock import MockImageProvider
from app.ai.media.providers.stock.mock import MockStockProvider
from app.ai.media.providers.tts.mock import MockTTSProvider
from app.ai.media.providers.video.mock import MockVideoProvider
from app.ai.media.storage import storage_root
from app.config import settings
from app.models.agent_run import AgentRun
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.user import Niche, User, Workspace


def _factory():
    """Factory returning fresh deterministic mock providers (test-only injection)."""
    providers = {
        ("tts", "mock"): MockTTSProvider(cfg=settings, duration_seconds=5),
        ("image", "mock"): MockImageProvider(cfg=settings, width=512, height=512),
        ("stock", "mock"): MockStockProvider(cfg=settings),
        ("video", "mock"): MockVideoProvider(cfg=settings, width=512, height=512, duration_seconds=5),
    }

    def factory(media_type: str, name: str | None, cfg):
        key = (media_type, name or "mock")
        if key not in providers:
            from app.ai.exceptions import ProviderUnavailableError

            raise ProviderUnavailableError(f"No mock provider for {key}")
        return providers[key]

    return factory


def _seed_user_workspace(db):
    import uuid

    user = User(email=f"media-{uuid.uuid4()}@example.com", hashed_password="x")
    db.add(user)
    db.flush()
    ws = Workspace(name="Media WS", owner_id=user.id)
    db.add(ws)
    db.flush()
    return str(user.id), str(ws.id)


def _seed_script(db, workspace_id, user_id):
    from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport, ResearchSource

    niche = Niche(
        workspace_id=workspace_id, name="Media Niche", description="d", is_active=True
    )
    db.add(niche)
    db.flush()

    topic = DiscoveredTopic(
        workspace_id=workspace_id, niche_id=str(niche.id), title="Media Topic",
        description="d", content_angle="a", suggested_format="tutorial",
        target_audience="General", why_relevant="w", research_status="researched",
        topic_status="approved", input_payload={},
    )
    db.add(topic)
    db.flush()

    report = ResearchReport(
        workspace_id=workspace_id, niche_id=str(niche.id), topic_id=topic.id,
        provider="mock", model="mock-model", research_question="q",
        topic_overview="overview", key_findings=[], knowledge_gaps=[],
        conflicting_information=[], research_confidence="high",
        coverage_limitation="", input_payload={}, status="succeeded",
        started_at=datetime.now(timezone.utc), completed_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.flush()

    src = ResearchSource(
        workspace_id=workspace_id, research_report_id=report.id,
        url="https://en.wikipedia.org/wiki/X", title="X", publisher="Wikipedia",
        retrieved_at=datetime.now(timezone.utc), retrieved_from="mock",
        access_status="ok", content_excerpt="excerpt",
    )
    db.add(src)
    db.flush()

    claim = ResearchClaim(
        workspace_id=workspace_id, research_report_id=report.id,
        claim_text="Supported claim about media.", claim_type="supported",
        confidence="high",
    )
    db.add(claim)
    db.flush()

    script = Script(
        workspace_id=workspace_id, niche_id=str(niche.id), topic_id=topic.id,
        research_report_id=report.id, title="Media Script",
        platform="youtube_shorts", content_format="vertical_short",
        language="English", target_audience="General", tone="Informative",
        target_duration_seconds=60, content_objective="Educate",
        active_sections=[
            {"section_id": "sec_1", "heading": "Intro", "narration_text": "Welcome to the video about media.",
             "estimated_duration_seconds": 30, "visual_direction": "A person speaking"},
            {"section_id": "sec_2", "heading": "Body", "narration_text": "Here is the main content explained.",
             "estimated_duration_seconds": 30, "visual_direction": "Screen recording"},
        ],
        quality_metadata={}, source_warnings=[], chosen_hook=None,
        input_payload={}, provider="mock", model="mock-model", status="ready",
    )
    db.add(script)
    db.flush()

    scene = StoryboardScene(
        workspace_id=workspace_id, script_id=script.id, scene_number=1,
        section_id="sec_1", scene_purpose="Intro scene", narration_excerpt="Welcome",
        visual_concept="A person speaking", shot_type="medium shot", camera_movement="static",
        estimated_duration_seconds=30, stock_keywords=["person", "speaking"],
        image_prompt="A friendly person introducing the topic",
    )
    db.add(scene)
    db.flush()

    return str(script.id), str(user_id), str(workspace_id)


def test_list_media_requirements_pending(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    req = list_media_requirements(db, script_id, user_id)
    assert req["script_id"] == script_id
    assert len(req["sections"]) == 2
    assert len(req["scenes"]) == 1
    assert req["sections"][0]["media_needed"] == "tts"
    assert req["sections"][0]["status"] == "pending"
    assert req["sections"][0]["asset"] is None
    assert req["scenes"][0]["media_needed"] == "image"
    assert req["scenes"][0]["status"] == "pending"


def test_generate_voiceover_creates_asset(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    asset = generate_voiceover(
        db, script_id, "sec_1", user_id, factory, provider="mock", model="mock-tts",
    )
    assert asset["asset_type"] == "tts"
    assert asset["section_id"] == "sec_1"
    assert asset["status"] == "ready"
    assert asset["file_size_bytes"] > 0
    assert asset["mime_type"] == "audio/wav"
    assert Path(asset["storage_path"]).exists()

    row = db.query(MediaAsset).filter(MediaAsset.id == asset["id"]).first()
    assert row is not None
    assert row.status == "ready"


def test_voiceover_idempotency_reuses_asset(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    a1 = generate_voiceover(db, script_id, "sec_1", user_id, factory, provider="mock", model="mock-tts")
    a2 = generate_voiceover(db, script_id, "sec_1", user_id, factory, provider="mock", model="mock-tts")
    assert a1["id"] == a2["id"]
    count = db.query(MediaAsset).filter(MediaAsset.script_id == script_id, MediaAsset.asset_type == "tts").count()
    assert count == 1


def test_voiceover_registers_agent_run_and_cost(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    generate_voiceover(db, script_id, "sec_1", user_id, factory, provider="mock", model="mock-tts")
    run = (
        db.query(AgentRun)
        .filter(AgentRun.agent_name == "media_tts", AgentRun.workspace_id == workspace_id)
        .order_by(AgentRun.created_at.desc())
        .first()
    )
    assert run is not None
    assert run.status == "succeeded"


def test_generate_scene_image_creates_asset(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    # find scene id
    scene = db.query(StoryboardScene).filter(StoryboardScene.script_id == script_id).first()
    factory = _factory()

    asset = generate_scene_image(
        db, script_id, str(scene.id), user_id, factory, provider="mock", model="mock-image",
    )
    assert asset["asset_type"] == "image"
    assert asset["scene_id"] == str(scene.id)
    assert asset["status"] == "ready"
    assert asset["width"] == 512
    assert asset["height"] == 512
    assert Path(asset["storage_path"]).exists()
    assert asset["storage_path"].endswith(".png")


def test_stock_search_and_authorized_download(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    result = search_stock(db, script_id, user_id, "passkeys", factory, provider="mock")
    assert result["total"] >= 1
    assert len(result["assets"]) >= 1
    a = result["assets"][0]
    assert a["license"] == "mock-deterministic"

    # Download without authorization must fail
    with pytest.raises(InvalidInputError):
        download_stock(db, script_id, str(scene_id_for(db, script_id)), user_id, factory,
                       provider="mock", asset_ref=a, authorized=False)

    # Download with authorization creates a stock asset
    scene_id = str(scene_id_for(db, script_id))
    asset = download_stock(db, script_id, scene_id, user_id, factory,
                           provider="mock", asset_ref=a, authorized=True)
    assert asset["asset_type"] == "stock"
    assert asset["scene_id"] == scene_id
    assert asset["source_url"] == a["url"]
    assert asset["source_license"] == "mock-deterministic"


def test_list_and_get_assets(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    generate_voiceover(db, script_id, "sec_1", user_id, factory, provider="mock", model="mock-tts")
    scene_id = str(scene_id_for(db, script_id))
    generate_scene_image(db, script_id, scene_id, user_id, factory, provider="mock", model="mock-image")

    all_assets = list_media_assets(db, script_id, user_id)
    assert len(all_assets) == 2
    assert {a["asset_type"] for a in all_assets} == {"tts", "image"}

    tts_only = list_media_assets(db, script_id, user_id, asset_type="tts")
    assert len(tts_only) == 1

    first = all_assets[0]
    detail = get_media_asset(db, first["id"], user_id)
    assert detail["id"] == first["id"]


def test_cannot_access_another_users_asset(db):
    user_id_a, workspace_id_a = _seed_user_workspace(db)
    user_id_b, workspace_id_b = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id_a, user_id_a)
    factory = _factory()

    asset = generate_voiceover(db, script_id, "sec_1", user_id_a, factory, provider="mock", model="mock-tts")
    # User B owns nothing in workspace A; script belongs to A
    with pytest.raises(Exception):
        get_media_asset(db, asset["id"], user_id_b)


def test_regenerate_creates_new_row_preserves_old(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    a1 = generate_voiceover(db, script_id, "sec_1", user_id, factory, provider="mock", model="mock-tts")
    old_path = a1["storage_path"]
    assert Path(old_path).exists()

    a2 = regenerate_media_asset(db, a1["id"], user_id, factory)
    assert a2["id"] != a1["id"]
    assert a2["asset_type"] == "tts"
    assert a2["status"] == "ready"

    # Old asset row still present (history preserved)
    old_row = db.query(MediaAsset).filter(MediaAsset.id == a1["id"]).first()
    assert old_row is not None
    assert old_row.status == "ready"
    assert Path(old_path).exists()


def test_delete_asset_removes_file_and_row(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    asset = generate_voiceover(db, script_id, "sec_1", user_id, factory, provider="mock", model="mock-tts")
    path = asset["storage_path"]
    assert Path(path).exists()

    delete_media_asset(db, asset["id"], user_id)
    assert not Path(path).exists()
    assert db.query(MediaAsset).filter(MediaAsset.id == asset["id"]).first() is None


def test_voiceover_missing_section_raises(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()
    with pytest.raises(Exception):
        generate_voiceover(db, script_id, "no_such_section", user_id, factory)


def scene_id_for(db, script_id):
    scene = db.query(StoryboardScene).filter(StoryboardScene.script_id == script_id).first()
    return scene.id


# --- Video generation ---


def test_generate_scene_video(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    scene_id = str(scene_id_for(db, script_id))
    asset = generate_scene_video(
        db, script_id, scene_id, user_id, factory, provider="mock", model="mock-video",
    )
    assert asset["asset_type"] == "video"
    assert asset["scene_id"] == scene_id
    assert asset["status"] == "ready"
    assert asset["file_size_bytes"] > 0
    assert asset["mime_type"] == "video/mp4"
    assert Path(asset["storage_path"]).exists()


def test_video_idempotency(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    scene_id = str(scene_id_for(db, script_id))
    a1 = generate_scene_video(
        db, script_id, scene_id, user_id, factory, provider="mock", model="mock-video",
    )
    a2 = generate_scene_video(
        db, script_id, scene_id, user_id, factory, provider="mock", model="mock-video",
    )
    assert a1["id"] == a2["id"]
    count = db.query(MediaAsset).filter(MediaAsset.script_id == script_id, MediaAsset.asset_type == "video").count()
    assert count == 1


def test_video_regenerate_creates_new_row(db):
    user_id, workspace_id = _seed_user_workspace(db)
    script_id, _, _ = _seed_script(db, workspace_id, user_id)
    factory = _factory()

    scene_id = str(scene_id_for(db, script_id))
    a1 = generate_scene_video(
        db, script_id, scene_id, user_id, factory, provider="mock", model="mock-video",
    )
    old_path = a1["storage_path"]
    assert Path(old_path).exists()

    a2 = regenerate_media_asset(db, a1["id"], user_id, factory)
    assert a2["id"] != a1["id"]
    assert a2["asset_type"] == "video"
    assert a2["status"] == "ready"

    # Old asset row still present (history preserved)
    old_row = db.query(MediaAsset).filter(MediaAsset.id == a1["id"]).first()
    assert old_row is not None
    assert old_row.status == "ready"
    assert Path(old_path).exists()
