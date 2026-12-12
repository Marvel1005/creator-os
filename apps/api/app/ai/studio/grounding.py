"""Research grounding, deterministic metrics, and chapter calculations."""

import math
import re
from typing import Any

from app.ai.studio.platform_rules import get_platform_rule

_FACTUAL_HINT_RE = re.compile(
    r"(\b\d+(?:\.\d+)?%|\$\d|\b(?:19|20)\d{2}\b|\bpercent\b|\bstudy\b|\bstudies\b|"
    r"\bresearch(?:ers)?\b|\baccording to\b|\bdata shows\b|\bstatistics?\b|\bmillion\b|\bbillion\b)",
    re.IGNORECASE,
)


def build_research_context_text(
    report: Any,
    sources: list[Any],
    claims: list[Any],
) -> str:
    """Format an authorized research report into an untrusted-data evidence block."""
    lines = [
        "<research_evidence>",
        f"report_id: {report.id}",
        f"research_question: {report.research_question or ''}",
        f"research_confidence: {report.research_confidence or 'unknown'}",
        f"coverage_limitation: {report.coverage_limitation or 'Limited source coverage'}",
        f"topic_overview: {(report.topic_overview or '')[:1200]}",
    ]
    if report.key_findings:
        lines.append("key_findings: " + "; ".join(str(x)[:200] for x in report.key_findings[:5]))
    if report.knowledge_gaps:
        lines.append("knowledge_gaps: " + "; ".join(str(x)[:200] for x in report.knowledge_gaps[:5]))
    if report.conflicting_information:
        lines.append(
            "conflicting_information: "
            + "; ".join(str(x)[:200] for x in report.conflicting_information[:5])
        )
    lines.append("sources:")
    for src in sources[:10]:
        excerpt = (src.content_excerpt or "")[:280].replace("\n", " ")
        lines.append(
            f"- source_id={src.id} | title={src.title or 'Untitled'} | "
            f"url={src.url} | excerpt={excerpt}"
        )
    lines.append("claims:")
    for clm in claims[:20]:
        lines.append(
            f"- claim_id={clm.id} | type={clm.claim_type} | confidence={clm.confidence or 'unknown'} | "
            f"text={clm.claim_text[:300]}"
        )
    lines.append("</research_evidence>")
    return "\n".join(lines)


def evaluate_script_grounding(
    sections: list[dict[str, Any]],
    report: Any,
    sources: list[Any],
    claims: list[Any],
    ai_quality: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[str]]:
    """Verify claim/source IDs against the persisted report and compute deterministic metrics.

    Never promotes unsupported LLM assertions to verified facts.
    """
    valid_claim_map = {str(c.id): c for c in claims}
    valid_source_ids = {str(s.id) for s in sources}
    supported_claim_ids = {
        str(c.id) for c in claims if c.claim_type == "supported"
    }

    unsupported_warnings: list[str] = list((ai_quality or {}).get("unsupported_claim_warnings") or [])
    missing_warnings: list[str] = list((ai_quality or {}).get("missing_evidence_warnings") or [])
    source_warnings: list[str] = []

    if len(sources) == 0:
        msg = "Research report has 0 retrieved sources; factual statements require manual verification."
        missing_warnings.append(msg)
        source_warnings.append(msg)
    if len(supported_claim_ids) == 0:
        msg = "Research report contains no supported factual claims; treat script statements as unverified."
        missing_warnings.append(msg)
        source_warnings.append(msg)
    elif (report.research_confidence or "").lower() == "low":
        msg = "Research report confidence is low; verify key facts before publishing."
        missing_warnings.append(msg)
        source_warnings.append(msg)

    cleaned_sections: list[dict[str, Any]] = []
    total_words = 0
    total_section_duration = 0

    for idx, raw_sec in enumerate(sections):
        sec = dict(raw_sec)
        sec_id = str(sec.get("section_id") or f"sec_{idx + 1}")
        sec["section_id"] = sec_id
        sec.setdefault("edit_source", "ai")

        # Filter out any hallucinated claim/source IDs not present in the report.
        kept_claims = [str(cid) for cid in (sec.get("claim_ids") or []) if str(cid) in valid_claim_map]
        kept_sources = [str(sid) for sid in (sec.get("source_ids") or []) if str(sid) in valid_source_ids]
        sec["claim_ids"] = kept_claims
        sec["source_ids"] = kept_sources

        narration = str(sec.get("narration_text") or "")
        words = len(narration.split())
        total_words += words
        total_section_duration += int(sec.get("estimated_duration_seconds") or 0)

        flagged_reasons: list[str] = []
        for cid in kept_claims:
            ctype = valid_claim_map[cid].claim_type
            if ctype in ("unsupported", "conflicting"):
                flagged_reasons.append(f"References {ctype} claim ({cid})")
                unsupported_warnings.append(
                    f"Section '{sec.get('heading', sec_id)}' references {ctype} claim: {valid_claim_map[cid].claim_text[:140]}"
                )

        has_supported = any(cid in supported_claim_ids for cid in kept_claims)
        is_factual_body = sec.get("section_type") not in ("hook", "cta")
        if _FACTUAL_HINT_RE.search(narration) and not has_supported:
            flagged_reasons.append(
                "Contains numeric/factual wording without a linked supported research claim; marked for review."
            )
            missing_warnings.append(
                f"Section '{sec.get('heading', sec_id)}' includes factual/numeric phrasing without a supported claim_id."
            )
        elif is_factual_body and len(supported_claim_ids) > 0 and not has_supported:
            flagged_reasons.append(
                "Factual body section has no linked supported research claim; marked for review."
            )

        sec["needs_review"] = bool(flagged_reasons) or (len(supported_claim_ids) == 0 and is_factual_body)
        sec["review_reasons"] = flagged_reasons
        cleaned_sections.append(sec)

    # ~145 words per minute (~2.42 words/sec) realistic spoken cadence.
    estimated_speaking_seconds = max(1, math.ceil(total_words / 2.4)) if total_words else 0

    def _dedupe(items: list[str]) -> list[str]:
        seen: set[str] = set()
        out: list[str] = []
        for item in items:
            s = str(item).strip()
            if s and s not in seen:
                seen.add(s)
                out.append(s)
        return out[:20]

    quality_metadata = {
        "estimated_word_count": total_words,
        "estimated_speaking_duration_seconds": estimated_speaking_seconds,
        "planned_section_duration_seconds": total_section_duration,
        "hook_strength_explanation": (ai_quality or {}).get(
            "hook_strength_explanation",
            "Qualitative assessment unavailable; review hook alignment manually.",
        ),
        "narrative_clarity_assessment": (ai_quality or {}).get(
            "narrative_clarity_assessment",
            "Qualitative clarity assessment unavailable; review flow manually.",
        ),
        "research_coverage_summary": (ai_quality or {}).get(
            "research_coverage_summary",
            f"Linked to report {report.id} ({len(sources)} sources, {len(supported_claim_ids)} supported claims).",
        ),
        "unsupported_claim_warnings": _dedupe(unsupported_warnings),
        "missing_evidence_warnings": _dedupe(missing_warnings),
        "assessment_note": "Qualitative editorial signals only — not objective measurements.",
    }
    return cleaned_sections, quality_metadata, _dedupe(source_warnings)


def compute_chapters_from_sections(
    platform: str,
    sections: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Deterministically derive chapters from cumulative section durations when supported."""
    rule = get_platform_rule(platform)
    total_duration = sum(max(1, int(s.get("estimated_duration_seconds") or 0)) for s in sections)
    if not rule.supports_chapters or total_duration < 120 or len(sections) < 2:
        return []
    chapters: list[dict[str, Any]] = []
    elapsed = 0
    for sec in sections:
        minutes, seconds = divmod(elapsed, 60)
        hours, minutes = divmod(minutes, 60)
        ts = f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"
        chapters.append(
            {
                "timestamp": ts,
                "start_seconds": elapsed,
                "title": str(sec.get("heading") or sec.get("section_type") or "Section")[:100],
                "section_id": str(sec.get("section_id") or ""),
            }
        )
        elapsed += max(1, int(sec.get("estimated_duration_seconds") or 0))
    return chapters
