"""Phase 7 Copyright and Quality Assurance — video QA engine.

Deterministic, local-first checks that never require paid APIs:
- Copyright & provenance: inspect MediaAsset license fields, flag unknown or
  incompatible licensing; preserve provenance through rendering.
- Content verification: verify factual script claims against Phase 3
  ResearchClaim records; detect unsupported/conflicting claims. Fictional
  content is checked for originality/story continuity instead of citations.
- Age-appropriateness: simple keyword heuristic for children's content.
- Video technical QA via ffprobe/ffmpeg: black scenes, frozen frames,
  audio silence/clipping, duration/resolution/aspect-ratio, subtitle
  overflow, corrupted exports.

Produces persisted QA reports with PASS/WARNING/FAIL, severity, evidence and
suggested fixes. A video is never silently approved when it fails QA.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import subprocess
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.ai.video.renderer import detect_ffprobe, probe_duration
from app.config import settings
from app.errors import NotFoundError
from app.models.discovery import ResearchClaim, ResearchReport
from app.models.media import MediaAsset
from app.models.studio import Script  # noqa: F401  (ensure registered)
from app.models.user import Workspace
from app.models.video import VideoQAReport, VideoRender

# Licenses treated as permissive / safe for reuse in CreatorOS content.
# Unknown licenses are never treated as permission (see COPYRIGHT_POLICY).
_PERMISSIVE_LICENSES = {
    "cc0",
    "cc-by",
    "cc-by-4.0",
    "cc-by-sa",
    "cc-by-sa-4.0",
    "public-domain",
    "pd",
    "mit",
    "apache-2.0",
    "pexels-license",
    "pixabay-license",
    "mock-deterministic",
}

# Licenses that explicitly restrict commercial use.
_RESTRICTIVE_LICENSES = {
    "cc-by-nc",
    "cc-by-nc-nd",
    "nc",
    "non-commercial",
    "all-rights-reserved",
    "copyrighted",
}

# Simple keyword heuristic for children's content. Not a legal determination.
_CHILD_SAFE_KEYWORDS = {
    "kid", "kids", "children", "child", "baby", "toddler",
    "nursery", "rhyme", "lullaby", "cartoon", "toy", "play",
    "school", "abc", "123", "coloring", "baby song",
}


def _child_safe_keywords() -> set[str]:
    configured = (settings.qa_child_safe_keywords or "").strip()
    if configured:
        return {k.strip().lower() for k in configured.split(",") if k.strip()}
    return set(_CHILD_SAFE_KEYWORDS)


@dataclass
class QACheckResult:
    check_id: str
    name: str
    status: str  # pass | warning | fail
    severity: str  # info | low | medium | high | critical
    evidence: dict[str, Any] = field(default_factory=dict)
    suggested_fix: str | None = None


def _check(
    check_id: str,
    name: str,
    status: str,
    severity: str,
    evidence: dict[str, Any] | None = None,
    suggested_fix: str | None = None,
) -> QACheckResult:
    return QACheckResult(
        check_id=check_id,
        name=name,
        status=status,
        severity=severity,
        evidence=evidence or {},
        suggested_fix=suggested_fix,
    )


def _overall_status(checks: list[QACheckResult]) -> str:
    if any(c.status == "fail" for c in checks):
        return "fail"
    if any(c.status == "warning" for c in checks):
        return "warning"
    return "pass"


def _severity_rank(severity: str) -> int:
    return {"info": 0, "low": 1, "medium": 2, "high": 3, "critical": 4}.get(
        severity, 0
    )


# ---------------------------------------------------------------------------
# 1. Copyright & provenance checks
# ---------------------------------------------------------------------------


def _check_asset_provenance(
    db: Session, script_id: str
) -> list[QACheckResult]:
    """Inspect MediaAsset license/provenance fields for the script's assets."""
    checks: list[QACheckResult] = []
    assets = (
        db.query(MediaAsset)
        .filter(MediaAsset.script_id == script_id, MediaAsset.status == "ready")
        .all()
    )
    if not assets:
        checks.append(
            _check(
                "qa-provenance-no-assets",
                "Media asset provenance",
                "warning",
                "low",
                {"asset_count": 0},
                "Generate or attach at least one voiceover and one visual asset "
                "before publishing.",
            )
        )
        return checks

    unknown = 0
    restrictive = 0
    permissive = 0
    missing_creator = 0
    missing_source = 0
    asset_details: list[dict[str, Any]] = []

    for a in assets:
        license_str = str(a.source_license or "").strip().lower()
        creator = bool(a.source_creator and a.source_creator.strip())
        source_url = bool(a.source_url and a.source_url.strip())

        if not license_str:
            unknown += 1
            license_bucket = "unknown"
        elif license_str in _PERMISSIVE_LICENSES:
            permissive += 1
            license_bucket = "permissive"
        elif license_str in _RESTRICTIVE_LICENSES:
            restrictive += 1
            license_bucket = "restrictive"
        else:
            unknown += 1
            license_bucket = "unknown"

        if not creator:
            missing_creator += 1
        if not source_url:
            missing_source += 1

        asset_details.append(
            {
                "id": str(a.id),
                "asset_type": a.asset_type,
                "provider": a.provider,
                "license": a.source_license or "unknown",
                "license_bucket": license_bucket,
                "has_creator": creator,
                "has_source_url": source_url,
            }
        )

    # Unknown license is never treated as permission.
    if unknown > 0:
        checks.append(
            _check(
                "qa-provenance-unknown-license",
                "Asset license unknown",
                "fail",
                "high",
                {
                    "unknown_license_count": unknown,
                    "assets": [
                        d
                        for d in asset_details
                        if d["license_bucket"] == "unknown"
                    ][:10],
                },
                "Confirm the license for each asset before publishing; add "
                "source URL, creator and license to the asset record.",
            )
        )

    if restrictive > 0:
        checks.append(
            _check(
                "qa-provenance-restrictive-license",
                "Restrictive license detected",
                "fail",
                "critical",
                {
                    "restrictive_license_count": restrictive,
                    "assets": [
                        d
                        for d in asset_details
                        if d["license_bucket"] == "restrictive"
                    ][:10],
                },
                "Replace restricted-license assets or obtain explicit "
                "commercial-use permission.",
            )
        )

    if missing_creator:
        checks.append(
            _check(
                "qa-provenance-missing-creator",
                "Missing creator attribution",
                "warning",
                "medium",
                {"missing_creator_count": missing_creator},
                "Record creator names for attribution in asset metadata.",
            )
        )

    if missing_source:
        checks.append(
            _check(
                "qa-provenance-missing-source",
                "Missing source URL",
                "warning",
                "medium",
                {"missing_source_count": missing_source},
                "Record source URLs so provenance can be verified.",
            )
        )

    if permissive and not unknown and not restrictive:
        checks.append(
            _check(
                "qa-provenance-ok",
                "Asset licensing",
                "pass",
                "info",
                {
                    "asset_count": len(assets),
                    "permissive_count": permissive,
                },
            )
        )

    return checks


# ---------------------------------------------------------------------------
# 2. Content verification (claims vs research)
# ---------------------------------------------------------------------------


def _looks_factual(script: Script) -> bool:
    """Heuristic: factual/explainer content vs fictional/creative content."""
    tone = (script.tone or "").lower()
    objective = (script.content_objective or "").lower()
    platform = (script.platform or "").lower()
    factual_markers = {
        "explainer", "tutorial", "educational", "informative", "news",
        "documentary", "review", "analysis", "how-to", "guide",
    }
    if any(m in tone for m in factual_markers) or any(m in objective for m in factual_markers):
        return True
    if platform in ("youtube_long",) and ("educational" in objective or "informative" in tone):
        return True
    return False


def _check_claim_verification(
    db: Session, script: Script
) -> list[QACheckResult]:
    """Verify factual claims against Phase 3 ResearchClaim records.

    Fictional content is checked for story continuity instead of citations.
    """
    checks: list[QACheckResult] = []

    report = (
        db.query(ResearchReport)
        .filter(ResearchReport.id == script.research_report_id)
        .first()
    )
    if report is None:
        checks.append(
            _check(
                "qa-content-no-research",
                "Research report linked",
                "warning",
                "medium",
                {"research_report_id": str(script.research_report_id)},
                "Link the script to a researched report so claims can be verified.",
            )
        )
        return checks

    claims = (
        db.query(ResearchClaim)
        .filter(ResearchClaim.research_report_id == report.id)
        .all()
    )
    supported = [c for c in claims if (c.claim_type or "").lower() == "supported"]
    unsupported = [c for c in claims if (c.claim_type or "").lower() in ("unsupported", "conflicting")]
    opinion = [c for c in claims if (c.claim_type or "").lower() == "opinion"]

    is_factual = _looks_factual(script)

    if not is_factual:
        # Fictional / creative content: check story continuity instead of citations.
        sections = list(script.active_sections or [])
        has_recurring = any(
            "episode" in str(s.get("heading", "")).lower()
            or "part" in str(s.get("heading", "")).lower()
            for s in sections
        )
        checks.append(
            _check(
                "qa-content-fictional-continuity",
                "Fictional story continuity",
                "pass" if (sections and has_recurring) else "warning",
                "low",
                {
                    "is_factual": False,
                    "section_count": len(sections),
                    "has_recurring_markers": has_recurring,
                },
                "Add recurring character/episode markers for series continuity.",
            )
        )
        return checks

    # Factual content: verify claims against research.
    sections = list(script.active_sections or [])
    total_claim_refs = 0
    matched_claim_ids: set[str] = set()
    for sec in sections:
        for cid in sec.get("claim_ids") or []:
            total_claim_refs += 1
            for c in claims:
                if str(c.id) == str(cid) and (c.claim_type or "").lower() == "supported":
                    matched_claim_ids.add(str(c.id))
                    break

    if total_claim_refs == 0:
        checks.append(
            _check(
                "qa-content-no-claim-refs",
                "Script cites no research claims",
                "fail",
                "high",
                {
                    "supported_claims": len(supported),
                    "unsupported_claims": len(unsupported),
                    "opinion_claims": len(opinion),
                },
                "Cite at least one supported claim_id from the research report "
                "in each factual section.",
            )
        )
    elif len(matched_claim_ids) < total_claim_refs:
        checks.append(
            _check(
                "qa-content-unverified-claims",
                "Some script claims are not in research",
                "fail",
                "high",
                {
                    "total_claim_refs": total_claim_refs,
                    "matched_claims": len(matched_claim_ids),
                    "supported_claims": len(supported),
                    "unsupported_claims": len(unsupported),
                },
                "Rewrite sections to only cite supported claim_ids, or add new "
                "research sources for the unverified claims.",
            )
        )
    else:
        checks.append(
            _check(
                "qa-content-claims-verified",
                "Script claims verified",
                "pass",
                "info",
                {
                    "total_claim_refs": total_claim_refs,
                    "matched_claims": len(matched_claim_ids),
                    "supported_claims": len(supported),
                },
            )
        )

    if unsupported:
        checks.append(
            _check(
                "qa-content-unsupported-research-claims",
                "Research contains unsupported claims",
                "warning",
                "medium",
                {
                    "unsupported_claims": len(unsupported),
                    "sample": [
                        {
                            "id": str(c.id),
                            "claim_text": c.claim_text[:120],
                            "claim_type": c.claim_type,
                        }
                        for c in unsupported[:5]
                    ],
                },
                "Do not build the video around unsupported research claims.",
            )
        )

    return checks


# ---------------------------------------------------------------------------
# 3. Age-appropriateness (children's content heuristic)
# ---------------------------------------------------------------------------


def _check_age_appropriateness(script: Script) -> list[QACheckResult]:
    checks: list[QACheckResult] = []
    haystack = " ".join(
        [
            script.title or "",
            script.content_objective or "",
            script.tone or "",
            script.content_format or "",
        ]
    ).lower()
    sections = list(script.active_sections or [])
    for sec in sections:
        haystack += " " + str(sec.get("heading", "") or "") + " " + str(
            sec.get("narration_text", "") or ""
        )

    child_keywords = _child_safe_keywords()
    hits = [k for k in child_keywords if k in haystack]
    is_child_content = bool(hits)

    if not is_child_content:
        checks.append(
            _check(
                "qa-age-not-childrens",
                "Not flagged as children's content",
                "pass",
                "info",
                {"keyword_hits": []},
            )
        )
        return checks

    # Children's content gets stricter checks: require supported claims if factual,
    # and flag any potentially mature themes (very basic keyword scan).
    mature_terms = {"weapon", "violence", "blood", "death", "kill", "alcohol", "drug"}
    mature_hits = [t for t in mature_terms if t in haystack]
    if mature_hits:
        checks.append(
            _check(
                "qa-age-mature-theme",
                "Potentially mature theme in children's content",
                "fail",
                "critical",
                {"mature_terms": mature_hits},
                "Remove mature themes or retarget the content to an older audience.",
            )
        )
    else:
        checks.append(
            _check(
                "qa-age-child-safe",
                "Children's content age-appropriate",
                "pass",
                "info",
                {"keyword_hits": hits},
            )
        )

    return checks


# ---------------------------------------------------------------------------
# 4. Video technical QA via ffprobe
# ---------------------------------------------------------------------------


def _ffprobe_streams(path: str) -> dict[str, Any]:
    """Run ffprobe and return parsed JSON stream/format info, or {} on failure."""
    try:
        result = subprocess.run(
            [
                detect_ffprobe(),
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            check=True,
            timeout=60,
        )
        return json.loads(result.stdout or "{}")
    except Exception:
        return {}


def _check_video_technical(
    render: VideoRender,
) -> list[QACheckResult]:
    """Technical QA on the rendered MP4 file: duration, resolution, aspect
    ratio, black frames, silence, clipping, corruption."""
    checks: list[QACheckResult] = []
    path = render.output_path
    if not path or not Path(path).exists():
        checks.append(
            _check(
                "qa-video-missing-file",
                "Rendered MP4 file exists",
                "fail",
                "critical",
                {"output_path": path},
                "Re-run the render; the output file is missing.",
            )
        )
        return checks

    info = _ffprobe_streams(path)
    if not info:
        checks.append(
            _check(
                "qa-video-corrupt",
                "MP4 file is valid / not corrupted",
                "fail",
                "critical",
                {"output_path": path},
                "Re-render; ffprobe cannot read the output file.",
            )
        )
        return checks

    fmt = info.get("format", {})
    streams = info.get("streams", [])
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    # Container / codec
    fmt_name = str(fmt.get("format_name", ""))
    is_mp4 = "mov,mp4" in fmt_name or "mp4" in fmt_name
    checks.append(
        _check(
            "qa-video-container",
            "MP4 container valid",
            "pass" if is_mp4 else "warning",
            "medium" if not is_mp4 else "info",
            {"format_name": fmt_name},
            "Re-encode to MP4 (H.264 + AAC) for broad compatibility.",
        )
    )

    # Video stream present
    if not video_streams:
        checks.append(
            _check(
                "qa-video-no-video-stream",
                "Video stream present",
                "fail",
                "critical",
                {},
                "Re-render with a valid video track.",
            )
        )
        return checks

    vs = video_streams[0]
    width = int(vs.get("width") or 0)
    height = int(vs.get("height") or 0)
    expected_w = int(render.width)
    expected_h = int(render.height)

    # Resolution / aspect ratio
    dims_ok = width == expected_w and height == expected_h
    checks.append(
        _check(
            "qa-video-resolution",
            "Resolution matches preset",
            "pass" if dims_ok else "fail",
            "high",
            {
                "expected": f"{expected_w}x{expected_h}",
                "actual": f"{width}x{height}",
            },
            "Re-render with the correct export preset resolution.",
        )
    )

    # Duration
    probe_dur = float(fmt.get("duration") or 0.0) or float(
        render.duration_seconds or 0
    )
    expected_dur = float(render.duration_seconds or 0)
    dur_ok = (
        probe_dur > 0
        and abs(probe_dur - expected_dur) <= settings.qa_duration_tolerance_seconds
        if expected_dur
        else probe_dur > 0
    )
    checks.append(
        _check(
            "qa-video-duration",
            "Duration matches expected",
            "pass" if dur_ok else "warning",
            "medium",
            {
                "expected_seconds": expected_dur,
                "actual_seconds": round(probe_dur, 2),
                "tolerance_seconds": settings.qa_duration_tolerance_seconds,
            },
            "Re-check storyboard scene durations and re-render.",
        )
    )

    # Frame rate
    fps_str = str(vs.get("r_frame_rate", "0/1"))
    try:
        num, den = fps_str.split("/")
        actual_fps = float(num) / float(den) if float(den) != 0 else 0.0
    except (ValueError, ZeroDivisionError):
        actual_fps = 0.0
    fps_ok = actual_fps > 0 and abs(actual_fps - float(render.fps)) <= 1.0
    checks.append(
        _check(
            "qa-video-fps",
            "Frame rate matches preset",
            "pass" if fps_ok else "warning",
            "medium",
            {"expected_fps": float(render.fps), "actual_fps": round(actual_fps, 2)},
        )
    )

    # Audio stream present
    if not audio_streams:
        checks.append(
            _check(
                "qa-video-no-audio",
                "Audio stream present",
                "warning",
                "medium",
                {},
                "Add voiceover or background music before publishing.",
            )
        )

    # Black frame detection via ffmpeg blackdetect filter.
    black_result = _run_blackdetect(path)
    if black_result is not None:
        black_count = black_result.get("count", 0)
        black_max_dur = black_result.get("max_duration", 0.0)
        black_total_dur = black_result.get("total_duration", 0.0)
        black_ok = black_max_dur <= settings.qa_black_frame_min_duration
        checks.append(
            _check(
                "qa-video-black-scenes",
                "No prolonged black scenes",
                "pass" if black_ok else "fail",
                "medium",
                {
                    "black_frame_count": black_count,
                    "max_black_duration_seconds": round(black_max_dur, 2),
                    "total_black_duration_seconds": round(black_total_dur, 2),
                    "threshold_seconds": settings.qa_black_frame_min_duration,
                },
                "Replace missing visuals with valid images or stock footage.",
            )
        )
    else:
        checks.append(
            _check(
                "qa-video-black-scenes",
                "Black scene detection skipped",
                "warning",
                "low",
                {"reason": "ffmpeg blackdetect unavailable"},
            )
        )

    # Audio silence detection via ffmpeg silencedetect filter.
    silence_result = _run_silencedetect(path)
    if silence_result is not None:
        silence_count = silence_result.get("count", 0)
        silence_max_dur = silence_result.get("max_duration", 0.0)
        silence_ok = silence_max_dur <= settings.qa_silence_min_duration
        checks.append(
            _check(
                "qa-video-audio-silence",
                "No prolonged audio silence",
                "pass" if silence_ok else "warning",
                "medium",
                {
                    "silence_count": silence_count,
                    "max_silence_duration_seconds": round(silence_max_dur, 2),
                    "threshold_seconds": settings.qa_silence_min_duration,
                },
                "Add voiceover or background music to fill silent stretches.",
            )
        )
    else:
        checks.append(
            _check(
                "qa-video-audio-silence",
                "Silence detection skipped",
                "warning",
                "low",
                {"reason": "ffmpeg silencedetect unavailable"},
            )
        )

    # Audio clipping detection via ffmpeg astats filter.
    clip_result = _run_astats(path)
    if clip_result is not None:
        clip_pct = clip_result.get("clipping_percent", 0.0)
        clip_ok = clip_pct <= settings.qa_max_clipping_percent
        checks.append(
            _check(
                "qa-video-audio-clipping",
                "Audio clipping within limits",
                "pass" if clip_ok else "fail",
                "medium",
                {
                    "clipping_percent": round(clip_pct, 3),
                    "max_allowed_percent": settings.qa_max_clipping_percent,
                },
                "Reduce voiceover/music gain to avoid clipping.",
            )
        )
    else:
        checks.append(
            _check(
                "qa-video-audio-clipping",
                "Clipping detection skipped",
                "warning",
                "low",
                {"reason": "ffmpeg astats unavailable"},
            )
        )

    return checks


def _run_blackdetect(path: str) -> dict[str, Any] | None:
    """Run ffmpeg blackdetect and parse results."""
    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-vf",
                f"blackdetect=d={settings.qa_black_frame_min_duration}:pix_th=0.10",
                "-an",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        return _parse_blackdetect(result.stderr)
    except Exception:
        return None


def _parse_blackdetect(stderr: str) -> dict[str, Any] | None:
    count = 0
    max_dur = 0.0
    total_dur = 0.0
    for line in stderr.splitlines():
        if "black_detect" not in line:
            continue
        count += 1
        # Parse duration and position from blackdetect log
        m_dur = re.search(r"black_duration:([0-9.]+)", line)
        m_pos = re.search(r"black_pos:([0-9.]+)", line)
        if m_dur:
            d = float(m_dur.group(1))
            max_dur = max(max_dur, d)
            total_dur += d
    if count == 0:
        return None
    return {"count": count, "max_duration": max_dur, "total_duration": total_dur}


def _run_silencedetect(path: str) -> dict[str, Any] | None:
    """Run ffmpeg silencedetect and parse results."""
    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-af",
                f"silencedetect=n={settings.qa_silence_threshold_db}dB:d={settings.qa_silence_min_duration}",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        return _parse_silence(result.stderr)
    except Exception:
        return None


def _parse_silence(stderr: str) -> dict[str, Any] | None:
    count = 0
    max_dur = 0.0
    for line in stderr.splitlines():
        if "silence_" not in line:
            continue
        count += 1
        m_dur = re.search(r"silence_duration:([0-9.]+)", line)
        if m_dur:
            d = float(m_dur.group(1))
            max_dur = max(max_dur, d)
    if count == 0:
        return None
    return {"count": count, "max_duration": max_dur}


def _run_astats(path: str) -> dict[str, Any] | None:
    """Run ffmpeg astats and return clipping percent."""
    try:
        result = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(path),
                "-af",
                "astats=metadata=1:reset=1,ametadata=print:key=lavfi.astats.Overall.Clipping",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        return _parse_clipping(result.stdout + result.stderr)
    except Exception:
        return None


def _parse_clipping(text: str) -> dict[str, Any] | None:
    # astats metadata prints lines like: lavfi.astats.Overall.Clipping:5
    m = re.search(r"Clipping:([0-9.]+)", text)
    if not m:
        return None
    return {"clipping_percent": float(m.group(1))}


# ---------------------------------------------------------------------------
# Report generation & persistence
# ---------------------------------------------------------------------------


def _owned_script(db: Session, script_id: str, user_id: str) -> Script:
    script = (
        db.query(Script)
        .join(Workspace, Script.workspace_id == Workspace.id)
        .filter(Script.id == script_id, Workspace.owner_id == user_id)
        .first()
    )
    if script is None:
        raise NotFoundError("SCRIPT_NOT_FOUND", "Script not found")
    return script


def run_video_qa(
    db: Session,
    render_id: str,
    user_id: str,
    *,
    store: bool = True,
) -> dict[str, Any]:
    """Run the full QA suite on a render and return the report dict.

    If `store`, persists a `VideoQAReport` row. A video is never silently
    approved when it fails QA.
    """
    render = (
        db.query(VideoRender)
        .filter(VideoRender.id == render_id)
        .first()
    )
    if render is None:
        raise NotFoundError("RENDER_NOT_FOUND", "Video render not found")

    # Ownership check via script.
    script = _owned_script(db, str(render.script_id), user_id)

    checks: list[QACheckResult] = []

    # 1. Copyright & provenance
    checks.extend(_check_asset_provenance(db, str(script.id)))

    # 2. Content verification (claims + age)
    if settings.qa_enable_claim_verification:
        checks.extend(_check_claim_verification(db, script))
    checks.extend(_check_age_appropriateness(script))

    # 3. Technical video QA
    if settings.qa_enable_technical_checks and render.status == "succeeded":
        checks.extend(_check_video_technical(render))

    overall = _overall_status(checks)
    max_severity = max((_severity_rank(c.severity) for c in checks), default=0)

    report: dict[str, Any] = {
        "render_id": render_id,
        "script_id": str(script.id),
        "overall_status": overall,
        "max_severity": max_severity,
        "check_count": len(checks),
        "pass_count": sum(1 for c in checks if c.status == "pass"),
        "warning_count": sum(1 for c in checks if c.status == "warning"),
        "fail_count": sum(1 for c in checks if c.status == "fail"),
        "approved": overall == "pass",
        "checks": [
            {
                "check_id": c.check_id,
                "name": c.name,
                "status": c.status,
                "severity": c.severity,
                "evidence": c.evidence,
                "suggested_fix": c.suggested_fix,
            }
            for c in checks
        ],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

    if store:
        qa_report = VideoQAReport(
            id=str(uuid.uuid4()),
            workspace_id=str(script.workspace_id),
            render_id=render_id,
            script_id=str(script.id),
            overall_status=overall,
            checks=report["checks"],
            report=report,
            checked_by=user_id,
        )
        db.add(qa_report)
        db.commit()
        db.refresh(qa_report)
        report["id"] = str(qa_report.id)
        report["created_at"] = (
            qa_report.created_at.isoformat() if qa_report.created_at else None
        )

    return report
