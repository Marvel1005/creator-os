"""Source normalization and deduplication helpers."""

from typing import Any

from app.ai.research.schemas.base import SourceRetrieval


def normalize_source(raw: SourceRetrieval) -> SourceRetrieval:
    """Normalize a source record: trim excerpt, ensure URL, set defaults."""
    url = (raw.url or "").strip()
    title = (raw.title or "").strip() or None
    publisher = (raw.publisher or "").strip() or None
    content_excerpt = (raw.content_excerpt or "").strip() or None
    if content_excerpt and len(content_excerpt) > 2000:
        content_excerpt = content_excerpt[:2000] + "..."
    return SourceRetrieval(
        url=url,
        title=title,
        publisher=publisher,
        published_at=raw.published_at,
        retrieved_at=raw.retrieved_at,
        retrieved_from=raw.retrieved_from,
        access_status=raw.access_status,
        content_excerpt=content_excerpt,
        source_metadata=raw.source_metadata or {},
    )


def deduplicate_sources(
    sources: list[SourceRetrieval], limit: int = 10
) -> list[SourceRetrieval]:
    """Deduplicate by URL (case-insensitive), preserving first occurrence order."""
    seen: set[str] = set()
    unique: list[SourceRetrieval] = []
    for src in sources:
        key = src.url.lower()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(src)
        if len(unique) >= limit:
            break
    return unique
