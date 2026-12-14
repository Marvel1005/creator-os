"""Phase 7 Copyright and Quality Assurance — QA service tests.

Deterministic tests for provenance, claim verification, age-appropriateness,
and technical QA checks. Technical QA renders a tiny synthetic MP4 with real
ffmpeg so the check functions are exercised against genuine media bytes.
"""

from __future__ import annotations

import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.ai.video import qa
from app.ai.video.qa import run_video_qa
from app.ai.video.service import execute_render
from app.config import settings
from app.errors import NotFoundError
from app.models.discovery import DiscoveredTopic, ResearchClaim, ResearchReport
from app.models.media import MediaAsset
from app.models.studio import Script, StoryboardScene
from app.models.video import VideoQAReport, VideoRender
from app.schemas.auth import UserCreate
from app.schemas.niche import NicheCreate
from app.schemas.workspace import WorkspaceCreate
from app.services.auth_service import create_user
from app.services.niche_service import create_niche
from app.services.workspace_service import create_workspace


def _seed_studio_fixture(db, tmp_path: Path, email: str = "qa-svc@example.com"):
    user = create_user(db, UserCreate(email=email, password="password123"))
    ws = create_workspace(db, user.id, WorkspaceCreate(name="QA WS"))
    niche = create_niche(db, ws.id, NicheCreate(name="QA Niche"))

    topic = DiscoveredTopic(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        title="QA Topic",
        description="d",
        content_angle="a",
        suggested_format="vertical_short",
        target_audience="General",
        why_relevant="w",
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
        research_question="q",
        topic_overview="overview",
        key_findings=["TinyML uses quantized neural networks."],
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

    # Supported claim on the report
    supported = ResearchClaim(
        workspace_id=str(ws.id),
        research_report_id=str(report.id),
        claim_text="TinyML uses quantized neural networks.",
        claim_type="supported",
        confidence="high",
    )
    db.add(supported)
    db.flush()

    # Unsupported claim on the report
    unsupported = ResearchClaim(
        workspace_id=str(ws.id),
        research_report_id=str(report.id),
        claim_text="TinyML runs on toasters.",
        claim_type="unsupported",
        confidence="low",
    )
    db.add(unsupported)
    db.flush()

    script = Script(
        workspace_id=str(ws.id),
        niche_id=str(niche.id),
        topic_id=str(topic.id),
        research_report_id=str(report.id),
        title="QA Explainer",
        platform="youtube_shorts",
        content_format="vertical_short",
        language="English",
        target_audience="General",
        tone="Educational",
        target_duration_seconds=30,
        content_objective="Educate",
        active_sections=[
            {
                "section_id": "sec_1",
                "heading": "Intro",
                "narration_text": "Welcome to the explainer.",
                "estimated_duration_seconds": 10,
                "claim_ids": [str(supported.id)],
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
        scene_purpose="Opening",
        narration_excerpt="Welcome to the explainer.",
        visual_concept="A presenter speaking",
        shot_type="medium",
        camera_movement="static",
        estimated_duration_seconds=10,
        stock_keywords=["person"],
        image_prompt="A presenter speaking to camera",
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
    return user, ws, script, scene, report, supported, unsupported


def _make_tiny_mp4(tmp_path: Path) -> Path:
    """Render a tiny valid MP4 using real ffmpeg for technical QA tests."""
    out = tmp_path / "tiny.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc=duration=2:size=160x90:rate=25",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", "libx264", "-c:a", "aac",
            "-shortest", str(out),
        ],
        capture_output=True,
        check=True,
        timeout=60,
    )
    assert out.exists() and out.stat().st_size > 0
    return out


# ---------------------------------------------------------------- provenance


def test_provenance_permissive_license_passes(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    # Override asset licenses to permissive
    for a in db.query(MediaAsset).filter(MediaAsset.script_id == str(script.id)).all():
        a.source_license = "cc-by"
        a.source_creator = "Jane Doe"
        a.source_url = "https://example.com/asset"
    db.commit()

    checks = qa._check_asset_provenance(db, str(script.id))
    statuses = {c.name for c in checks}
    assert "Asset licensing" in statuses
    lic_check = next(c for c in checks if c.name == "Asset licensing")
    assert lic_check.status == "pass"


def test_provenance_unknown_license_fails(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    for a in db.query(MediaAsset).filter(MediaAsset.script_id == str(script.id)).all():
        a.source_license = None
    db.commit()

    checks = qa._check_asset_provenance(db, str(script.id))
    fail_checks = [c for c in checks if c.status == "fail"]
    assert any(c.check_id == "qa-provenance-unknown-license" for c in fail_checks)


def test_provenance_restrictive_license_fails(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    for a in db.query(MediaAsset).filter(MediaAsset.script_id == str(script.id)).all():
        a.source_license = "all-rights-reserved"
    db.commit()

    checks = qa._check_asset_provenance(db, str(script.id))
    fail_checks = [c for c in checks if c.status == "fail"]
    assert any(c.check_id == "qa-provenance-restrictive-license" for c in fail_checks)


def test_provenance_missing_creator_warns(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    for a in db.query(MediaAsset).filter(MediaAsset.script_id == str(script.id)).all():
        a.source_creator = None
    db.commit()

    checks = qa._check_asset_provenance(db, str(script.id))
    warn_checks = [c for c in checks if c.status == "warning"]
    assert any(c.check_id == "qa-provenance-missing-creator" for c in warn_checks)


# ---------------------------------------------------------------- claims


def test_claims_verified_passes(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    checks = qa._check_claim_verification(db, script)
    verified = [c for c in checks if c.check_id == "qa-content-claims-verified"]
    assert verified
    assert verified[0].status == "pass"


def test_claims_no_refs_fails(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    script.active_sections = [
        {
            "section_id": "sec_1",
            "heading": "Intro",
            "narration_text": "Welcome to the explainer.",
            "estimated_duration_seconds": 10,
            "claim_ids": [],
        }
    ]
    db.commit()
    checks = qa._check_claim_verification(db, script)
    fail_checks = [c for c in checks if c.status == "fail"]
    assert any(c.check_id == "qa-content-no-claim-refs" for c in fail_checks)


def test_claims_unverified_fails(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    script.active_sections = [
        {
            "section_id": "sec_1",
            "heading": "Intro",
            "narration_text": "TinyML runs on toasters.",
            "estimated_duration_seconds": 10,
            "claim_ids": [str(unsupported.id)],
        }
    ]
    db.commit()
    checks = qa._check_claim_verification(db, script)
    fail_checks = [c for c in checks if c.status == "fail"]
    assert any(c.check_id == "qa-content-unverified-claims" for c in fail_checks)


# ---------------------------------------------------------------- age


def test_age_not_childrens_passes(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    script.tone = "Technical"
    script.content_objective = "Engineering deep dive"
    db.commit()
    checks = qa._check_age_appropriateness(script)
    not_child = [c for c in checks if c.check_id == "qa-age-not-childrens"]
    assert not_child
    assert not_child[0].status == "pass"


def test_age_child_safe_passes(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    script.tone = "Playful"
    script.content_objective = "Kids nursery rhyme"
    script.active_sections = [
        {
            "section_id": "sec_1",
            "heading": "Twinkle Twinkle",
            "narration_text": "Twinkle twinkle little star.",
            "estimated_duration_seconds": 10,
        }
    ]
    db.commit()
    checks = qa._check_age_appropriateness(script)
    safe = [c for c in checks if c.check_id == "qa-age-child-safe"]
    assert safe
    assert safe[0].status == "pass"


def test_age_mature_theme_fails(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    script.tone = "Playful"
    script.content_objective = "Kids nursery rhyme"
    script.active_sections = [
        {
            "section_id": "sec_1",
            "heading": "Weapon demo",
            "narration_text": "Here is how the weapon works.",
            "estimated_duration_seconds": 10,
        }
    ]
    db.commit()
    checks = qa._check_age_appropriateness(script)
    fail_checks = [c for c in checks if c.status == "fail"]
    assert any(c.check_id == "qa-age-mature-theme" for c in fail_checks)


# ---------------------------------------------------------------- technical QA


def test_technical_qa_valid_video_passes(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    mp4 = _make_tiny_mp4(tmp_path)

    render = VideoRender(
        id="render-tech-test",
        workspace_id=str(ws.id),
        script_id=str(script.id),
        status="succeeded",
        progress=100,
        preset="16:9",
        width=160,
        height=90,
        fps=25,
        bitrate="4000k",
        output_path=str(mp4),
        output_url="/api/v1/video/renders/render-tech-test/file",
        mime_type="video/mp4",
        file_size_bytes=mp4.stat().st_size,
        duration_seconds=2,
    )
    db.add(render)
    db.commit()

    checks = qa._check_video_technical(render)
    statuses = {c.check_id: c.status for c in checks}
    assert statuses.get("qa-video-container") == "pass"
    assert statuses.get("qa-video-resolution") == "pass"
    assert statuses.get("qa-video-fps") in ("pass", "warning")


def test_technical_qa_wrong_resolution_fails(db, tmp_path):
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    mp4 = _make_tiny_mp4(tmp_path)

    render = VideoRender(
        id="render-tech-wrong",
        workspace_id=str(ws.id),
        script_id=str(script.id),
        status="succeeded",
        progress=100,
        preset="9:16",
        width=1080,
        height=1920,
        fps=25,
        bitrate="2500k",
        output_path=str(mp4),
        output_url="/api/v1/video/renders/render-tech-wrong/file",
        mime_type="video/mp4",
        file_size_bytes=mp4.stat().st_size,
        duration_seconds=2,
    )
    db.add(render)
    db.commit()

    checks = qa._check_video_technical(render)
    res_check = next(c for c in checks if c.check_id == "qa-video-resolution")
    assert res_check.status == "fail"


# ---------------------------------------------------------------- full run


def test_run_video_qa_persists_report(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "video_storage_path", str(tmp_path / "videos"))
    user, ws, script, scene, report, supported, unsupported = _seed_studio_fixture(
        db, tmp_path
    )
    mp4 = _make_tiny_mp4(tmp_path)

    # Create a succeeded render first
    vr = VideoRender(
        id="render-full-qa",
        workspace_id=str(ws.id),
        script_id=str(script.id),
        status="succeeded",
        progress=100,
        preset="9:16",
        width=1080,
        height=1920,
        fps=25,
        bitrate="2500k",
        output_path=str(mp4),
        output_url="/api/v1/video/renders/render-full-qa/file",
        mime_type="video/mp4",
        file_size_bytes=mp4.stat().st_size,
        duration_seconds=2,
    )
    db.add(vr)
    db.commit()

    result = run_video_qa(db, "render-full-qa", str(user.id), store=True)
    assert result["overall_status"] in ("pass", "warning", "fail")
    assert "checks" in result
    assert result["render_id"] == "render-full-qa"

    # Verify it was persisted
    row = (
        db.query(VideoQAReport)
        .filter(VideoQAReport.render_id == "render-full-qa")
        .first()
    )
    assert row is not None
    assert row.overall_status == result["overall_status"]


def test_run_video_qa_render_not_found(db):
    with pytest.raises(NotFoundError):
        run_video_qa(db, "does-not-exist", "user-1", store=True)
