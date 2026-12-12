"""Typed state shared by the research LangGraph nodes."""

from typing import Any, TypedDict


class ResearchGraphState(TypedDict, total=False):
    request: dict[str, Any]
    topics: list[dict[str, Any]]
    sources: list[dict[str, Any]]
    normalized_sources: list[dict[str, Any]]
    claims: list[dict[str, Any]]
    report: dict[str, Any]
    usage: dict[str, Any]
    error_code: str
    error_message: str
    status: str
    persisted: bool
    duration_ms: int
