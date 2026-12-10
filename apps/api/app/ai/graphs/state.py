"""Typed state shared by the idea generation LangGraph nodes."""

from typing import Any, TypedDict


class IdeaGraphState(TypedDict, total=False):
    request: dict[str, Any]
    response_schema: dict[str, Any]
    messages: list[dict[str, Any]]
    response: dict[str, Any]
    output: dict[str, Any]
    usage: dict[str, Any]
    error_code: str
    error_message: str
    needs_correction: bool
    correction_attempts: int
    status: str
    persisted: bool
    duration_ms: int
