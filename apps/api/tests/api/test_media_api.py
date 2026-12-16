"""Phase 5 media API tests (deterministic mocks, TestClient + auth)."""

from datetime import datetime, timezone
from pathlib import Path

from app.ai.media.providers.factory import get_media_provider_factory
from app.ai.media.providers.video.mock import MockVideoProvider
from app import main  # noqa: F401  ensure app is registered
from app.ai.media.providers.factory import get_media_provider_factory
from app.ai.media.providers.images.mock import MockImageProvider
from app.ai.media.providers.stock.mock import MockStockProvider
from app.ai.media.providers.tts.mock import MockTTSProvider
from app.ai.media.providers.video.mock import MockVideoProvider
from app.ai.exceptions import ProviderUnavailableError
from app.config import settings
from app.main import app
from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport, ResearchSource
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.user import Niche, User, Workspace


def _register(client, email: str) -> str:
    resp = client.post(
        "/api/v1/auth/register", json={"email": email, "password": "password123"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


def _seed_script_and_scene(db, workspace_id, niche_id):
    topic = DiscoveredTopic(
        workspace_id=workspace_id, niche_id=niche_id, title="API Media Topic",
        description="d", content_angle="a", suggested_format="tutorial",
        target_audience="General", why_relevant="w", research_status="researched",
        topic_status="approved", input_payload={},
    )
    db.add(topic)
    db.flush()

    report = ResearchReport(
        workspace_id=workspace_id, niche_id=niche_id, topic_id=topic.id,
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
        claim_text="Supported claim.", claim_type="supported", confidence="high",
    )
    db.add(claim)
    db.flush()

    script = Script(
        workspace_id=workspace_id, niche_id=niche_id, topic_id=topic.id,
        research_report_id=report.id, title="API Media Script",
        platform="youtube_shorts", content_format="vertical_short",
        language="English", target_audience="General", tone="Informative",
        target_duration_seconds=60, content_objective="Educate",
        active_sections=[
            {"section_id": "sec_1", "heading": "Intro", "narration_text": "Welcome to the video.",
             "estimated_duration_seconds": 30, "visual_direction": "A person speaking"},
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
        estimated_duration_seconds=30, stock_keywords=["person"],
        image_prompt="A friendly person introducing the topic",
    )
    db.add(scene)
    db.flush()
    return str(script.id), str(scene.id)


def _factory():
    providers = {
        ("tts", "mock"): MockTTSProvider(cfg=settings, duration_seconds=5),
        ("image", "mock"): MockImageProvider(cfg=settings, width=512, height=512),
        ("stock", "mock"): MockStockProvider(cfg=settings),
        ("video", "mock"): MockVideoProvider(cfg=settings, width=512, height=512, duration_seconds=5),
    }

    def factory(media_type: str, name: str | None, cfg):
        # Accept any provider name for testing; always return mock providers
        key = (media_type, "mock")
        if key not in providers:
            from app.ai.exceptions import ProviderUnavailableError
            raise ProviderUnavailableError(f"No mock provider for {key}")
        return providers[key]

    return factory
    token = _register(client, "prov-api@example.com")
    ws = client.post(
        "/api/v1/workspaces", json={"name": "Prov WS"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Niche"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    script_id, scene_id = _seed_script_and_scene(db, ws["id"], niche["id"])

    resp = client.get(
        "/api/v1/media/providers",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    types = {p["media_type"] for p in resp.json()}
    assert {"tts", "image", "stock", "video"} <= types


def test_voiceover_api(client, db):
    token = _register(client, "vo-api@example.com")
    ws = client.post(
        "/api/v1/workspaces", json={"name": "VO WS"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Niche"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    script_id, scene_id = _seed_script_and_scene(db, ws["id"], niche["id"])

    resp = client.post(
        f"/api/v1/media/scripts/{script_id}/voiceover",
        json={"section_id": "sec_1"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["asset_type"] == "tts"
    assert body["status"] == "ready"
    assert body["section_id"] == "sec_1"
    assert Path(body["storage_path"]).exists()


def test_scene_image_api(client, db):
    token = _register(client, "img-api@example.com")
    ws = client.post(
        "/api/v1/workspaces", json={"name": "IMG WS"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Niche"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    script_id, scene_id = _seed_script_and_scene(db, ws["id"], niche["id"])

    resp = client.post(
        f"/api/v1/media/scripts/{script_id}/scenes/{scene_id}/image",
        json={"scene_id": scene_id},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["asset_type"] == "image"
    assert body["status"] == "ready"
    assert body["scene_id"] == scene_id
    assert Path(body["storage_path"]).exists()


def test_stock_search_and_download_api(client, db):
    token = _register(client, "stock-api@example.com")
    ws = client.post(
        "/api/v1/workspaces", json={"name": "STOCK WS"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Niche"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    script_id, scene_id = _seed_script_and_scene(db, ws["id"], niche["id"])

    resp = client.get(
        f"/api/v1/media/scripts/{script_id}/stock/search",
        params={"query": "passkeys", "per_page": 5},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["total"] >= 1
    asset = result["assets"][0]

    # Download without authorization -> 400
    bad = client.post(
        f"/api/v1/media/scripts/{script_id}/stock/download",
        json={"scene_id": scene_id, "asset": asset, "authorized": False},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert bad.status_code == 400, bad.text

    # Download with authorization -> ready stock asset
    good = client.post(
        f"/api/v1/media/scripts/{script_id}/stock/download",
        json={"scene_id": scene_id, "asset": asset, "authorized": True},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert good.status_code == 200, good.text
    dbody = good.json()
    assert dbody["asset_type"] == "stock"
    assert dbody["status"] == "ready"
    assert dbody["source_url"] == asset["url"]


def test_asset_crud_api(client, db):
    token = _register(client, "crud-api@example.com")
    ws = client.post(
        "/api/v1/workspaces", json={"name": "CRUD WS"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Niche"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    script_id, scene_id = _seed_script_and_scene(db, ws["id"], niche["id"])

    # Create a voiceover asset
    create = client.post(
        f"/api/v1/media/scripts/{script_id}/voiceover",
        json={"section_id": "sec_1"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert create.status_code == 200
    asset_id = create.json()["id"]

    # List assets
    list_resp = client.get(
        f"/api/v1/media/scripts/{script_id}/assets",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert list_resp.status_code == 200
    assert len(list_resp.json()) >= 1

    # Get single asset
    get_resp = client.get(
        f"/api/v1/media/assets/{asset_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == asset_id

    # Regenerate -> new row, old preserved
    regen = client.post(
        f"/api/v1/media/assets/{asset_id}/regenerate",
        json={},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert regen.status_code == 200, regen.text
    assert regen.json()["id"] != asset_id
    assert db.query(MediaAsset).filter(MediaAsset.id == asset_id).first() is not None

    # Delete the original asset -> file + row gone
    orig_path = db.query(MediaAsset).filter(MediaAsset.id == asset_id).first().storage_path
    del_resp = client.delete(
        f"/api/v1/media/assets/{asset_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert del_resp.status_code == 200
    assert Path(orig_path).exists() is False  # file removed
    assert db.query(MediaAsset).filter(MediaAsset.id == asset_id).first() is None


def test_scene_video_api(client, db):
    token = _register(client, "vid-api@example.com")
    ws = client.post(
        "/api/v1/workspaces", json={"name": "VID WS"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Niche"},
        headers={"Authorization": f"Bearer {token}"},
    ).json()
    script_id, scene_id = _seed_script_and_scene(db, ws["id"], niche["id"])

    # Override provider factory with mock providers
    factory = _factory()
    app.dependency_overrides[get_media_provider_factory] = lambda: factory
    try:
        resp = client.post(
            f"/api/v1/media/scripts/{script_id}/scenes/{scene_id}/video",
            json={"scene_id": scene_id, "prompt": "A friendly person introducing the topic"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["asset_type"] == "video"
        assert body["status"] == "ready"
        assert body["scene_id"] == scene_id
        assert Path(body["storage_path"]).exists()
    finally:
        app.dependency_overrides.pop(get_media_provider_factory, None)
