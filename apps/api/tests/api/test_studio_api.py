"""Phase 4 Content Studio API, isolation, Lite Mode, and versioning endpoint tests."""

import json
import uuid
from datetime import datetime, timezone

from app.ai.providers.mock import MockLLMProvider
from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport, ResearchSource


def _register(client, email: str) -> str:
    resp = client.post("/api/v1/auth/register", json={"email": email, "password": "password123"})
    assert resp.status_code == 201
    return resp.json()["access_token"]


def _seed_researched_report(db, client, token: str) -> tuple[str, str, str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.post("/api/v1/workspaces", json={"name": "Studio API WS"}, headers=headers).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Tech"}, headers=headers
    ).json()

    topic = DiscoveredTopic(
        workspace_id=ws["id"],
        niche_id=niche["id"],
        title="Edge AI on Microcontrollers",
        description="Running tiny ML models on MCUs",
        content_angle="Hands-on guide",
        suggested_format="tutorial",
        target_audience="Makers",
        why_relevant="Low power inference",
        research_status="researched",
        topic_status="approved",
        input_payload={"keywords": ["tinyml"]},
    )
    db.add(topic)
    db.commit()
    db.refresh(topic)

    report = ResearchReport(
        workspace_id=ws["id"],
        niche_id=niche["id"],
        topic_id=topic.id,
        provider="wikipedia",
        model="mock-model",
        research_question="How does TinyML run on microcontrollers?",
        topic_overview="TinyML quantizes neural networks to run in kilobytes of RAM.",
        key_findings=["Int8 quantization reduces memory footprint"],
        knowledge_gaps=[],
        conflicting_information=[],
        research_confidence="high",
        coverage_limitation="Wikipedia only.",
        input_payload={"topic_id": topic.id},
        status="succeeded",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    src = ResearchSource(
        workspace_id=ws["id"],
        research_report_id=report.id,
        url="https://en.wikipedia.org/wiki/TinyML",
        title="TinyML",
        publisher="Wikipedia",
        retrieved_at=datetime.now(timezone.utc),
        retrieved_from="wikipedia",
        access_status="ok",
        content_excerpt="TinyML deploys quantized models on low-power MCUs.",
    )
    db.add(src)
    db.commit()
    db.refresh(src)

    claim = ResearchClaim(
        workspace_id=ws["id"],
        research_report_id=report.id,
        claim_text="TinyML uses quantized neural networks on low-power microcontrollers.",
        claim_type="supported",
        confidence="high",
    )
    db.add(claim)
    db.commit()
    db.refresh(claim)

    return ws["id"], niche["id"], topic.id, report.id


def test_studio_endpoints_require_auth(client):
    assert client.get("/api/v1/studio/platforms").status_code == 401
    assert client.get("/api/v1/studio/researched-topics").status_code == 401
    assert client.post("/api/v1/studio/strategies", json={}).status_code == 401
    assert client.post("/api/v1/studio/scripts", json={}).status_code == 401


def test_studio_end_to_end_api_and_isolation(client, db, mock_factory):
    token = _register(client, f"studio-api-{uuid.uuid4()}@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    ws_id, _niche_id, _topic_id, report_id = _seed_researched_report(db, client, token)

    # 1. List researched topics & inspect research bundle
    topics = client.get("/api/v1/studio/researched-topics", headers=headers)
    assert topics.status_code == 200
    assert any(t["research_report_id"] == report_id for t in topics.json())

    bundle = client.get(f"/api/v1/studio/research/{report_id}", headers=headers)
    assert bundle.status_code == 200
    claim_id = bundle.json()["supported_claims"][0]["id"]
    source_id = bundle.json()["sources"][0]["id"]

    # 2. Generate strategy + hooks
    mock_factory["provider"] = MockLLMProvider()
    strat = client.post(
        "/api/v1/studio/strategies",
        json={
            "research_report_id": report_id,
            "platform": "youtube_long",
            "content_format": "tutorial",
            "target_audience": "Makers",
            "target_duration_seconds": 480,
            "tone": "Practical",
            "language": "English",
            "content_objective": "Teach TinyML basics",
        },
        headers=headers,
    )
    assert strat.status_code == 200
    strategy_id = strat.json()["id"]

    hooks = client.post(
        f"/api/v1/studio/strategies/{strategy_id}/hooks",
        json={"count": 4},
        headers=headers,
    )
    assert hooks.status_code == 200
    assert len(hooks.json()["hooks"]) == 4

    # 3. Create structured script (sync path)
    script_json = json.dumps({
        "title": "TinyML Tutorial",
        "sections": [
            {
                "section_id": "sec_1",
                "section_type": "hook",
                "heading": "Hook",
                "narration_text": "Run neural networks on a $2 microcontroller chip with no cloud connection at all.",
                "estimated_duration_seconds": 25,
                "visual_direction": "Close-up of microcontroller",
                "on_screen_text": "AI on $2 Chip",
                "transition_instructions": "Cut",
                "claim_ids": [],
                "source_ids": [],
                "editing_notes": "",
            },
            {
                "section_id": "sec_2",
                "section_type": "main_content",
                "heading": "Quantization",
                "narration_text": (
                    "TinyML uses quantized neural networks on low-power microcontrollers by shrinking floating-point "
                    "weights into compact 8-bit integers, allowing inference to fit inside kilobytes of SRAM while "
                    "extending battery life across sensors, wearables, and industrial edge monitors without sacrificing "
                    "classification accuracy on audio, vibration, and gesture workloads."
                ),
                "estimated_duration_seconds": 180,
                "visual_direction": "Memory footprint chart",
                "on_screen_text": "Int8 Quantization",
                "transition_instructions": "Fade",
                "claim_ids": [claim_id],
                "source_ids": [source_id],
                "editing_notes": "",
            },
            {
                "section_id": "sec_3",
                "section_type": "cta",
                "heading": "Next Steps",
                "narration_text": "Try deploying a small wake-word model onto a dev board this week and share your results.",
                "estimated_duration_seconds": 35,
                "visual_direction": "Board demo and end card",
                "on_screen_text": "Build with TinyML",
                "transition_instructions": "Fade out",
                "claim_ids": [],
                "source_ids": [],
                "editing_notes": "",
            },
        ],
        "quality_assessment": {
            "hook_strength_explanation": "Clear price-to-capability hook.",
            "narrative_clarity_assessment": "Focused flow.",
            "research_coverage_summary": "Backed by TinyML source.",
            "unsupported_claim_warnings": [],
            "missing_evidence_warnings": [],
        },
    })
    mock_factory["provider"] = MockLLMProvider(content=script_json)
    created_script = client.post(
        "/api/v1/studio/scripts",
        json={"research_report_id": report_id, "strategy_id": strategy_id, "platform": "youtube_long"},
        params={"background": False},
        headers=headers,
    )
    assert created_script.status_code == 200
    script_id = created_script.json()["id"]
    assert created_script.json()["status"] == "ready"
    assert created_script.json()["current_version_number"] == 1

    # 4. Edit section, save v2, compare, restore v1
    edited = client.patch(
        f"/api/v1/studio/scripts/{script_id}/sections/sec_1",
        json={"narration_text": "Edited hook line.", "expected_revision": created_script.json()["revision"]},
        headers=headers,
    )
    assert edited.status_code == 200
    assert edited.json()["sections"][0]["narration_text"] == "Edited hook line."

    v2 = client.post(
        f"/api/v1/studio/scripts/{script_id}/versions",
        json={"change_summary": "Edited hook"},
        headers=headers,
    )
    assert v2.status_code == 200
    assert v2.json()["version_number"] == 2

    diff = client.get(
        f"/api/v1/studio/scripts/{script_id}/versions/compare",
        params={"from_version": 1, "to_version": 2},
        headers=headers,
    )
    assert diff.status_code == 200
    assert diff.json()["section_diffs"][0]["section_id"] == "sec_1"

    restored = client.post(
        f"/api/v1/studio/scripts/{script_id}/versions/1/restore",
        headers=headers,
    )
    assert restored.status_code == 200
    assert restored.json()["current_version_number"] == 3
    assert restored.json()["sections"][0]["narration_text"].startswith("Run neural networks on a $2 microcontroller chip")

    # 5. Generate storyboard & metadata
    mock_factory["provider"] = MockLLMProvider()
    sb = client.post(f"/api/v1/studio/scripts/{script_id}/storyboard", json={}, headers=headers)
    assert sb.status_code == 200
    assert len(sb.json()) >= 1

    meta = client.post(f"/api/v1/studio/scripts/{script_id}/metadata", json={}, headers=headers)
    assert meta.status_code == 200
    assert len(meta.json()["chapters"]) == 3

    # 6. Cross-user workspace isolation (must return 404)
    other_token = _register(client, f"other-studio-{uuid.uuid4()}@example.com")
    other_headers = {"Authorization": f"Bearer {other_token}"}
    assert client.get(f"/api/v1/studio/research/{report_id}", headers=other_headers).status_code == 404
    assert client.get(f"/api/v1/studio/strategies/{strategy_id}", headers=other_headers).status_code == 404
    assert client.get(f"/api/v1/studio/scripts/{script_id}", headers=other_headers).status_code == 404
    assert client.patch(
        f"/api/v1/studio/scripts/{script_id}/sections/sec_1",
        json={"narration_text": "Hijack"},
        headers=other_headers,
    ).status_code == 404
    assert client.get("/api/v1/studio/scripts", params={"workspace_id": ws_id}, headers=other_headers).json() == []


def test_lite_mode_background_script_dispatch(client, db, monkeypatch):
    from app.config import settings

    token = _register(client, f"lite-studio-{uuid.uuid4()}@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    _ws_id, _niche_id, _topic_id, report_id = _seed_researched_report(db, client, token)

    dispatched = []
    monkeypatch.setattr(settings, "task_backend", "local")
    monkeypatch.setattr(
        "app.api.v1.routes.studio.dispatch_studio_script",
        lambda script_id, uid: dispatched.append((script_id, uid)) or "local-task-123",
    )

    resp = client.post(
        "/api/v1/studio/scripts",
        json={"research_report_id": report_id, "platform": "youtube_shorts"},
        params={"background": True},
        headers=headers,
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "queued"
    assert resp.json()["celery_task_id"] == "local-task-123"
    assert len(dispatched) == 1
