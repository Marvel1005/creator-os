import copy
import re
from collections.abc import Callable

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ValidationError

from app.ai.exceptions import AIError
from app.ai.graphs.state import IdeaGraphState
from app.ai.prompts.idea_generation import build_correction_prompt, build_idea_prompt
from app.ai.providers.base import sanitize_error
from app.ai.schemas.base import Message, ModelConfig, ProviderResponse
from app.ai.schemas.agent_output import IdeaGenerationRequest
from app.ai.schemas.content_idea import IdeaGenerationResult

GenerateFn = Callable[[list[Message], ModelConfig], ProviderResponse]
PersistFn = Callable[[dict], None]

_CODE_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*\n?(.*?)\n?\s*```\s*$", re.DOTALL | re.IGNORECASE)


def _strip_code_fences(raw: str) -> str:
    text = raw.strip()
    match = _CODE_FENCE_RE.match(text)
    return match.group(1).strip() if match else text


def _sum_optional_int(a: int | None, b: int | None) -> int | None:
    if a is None and b is None:
        return None
    return (a or 0) + (b or 0)


def _sum_optional_float(a: float | None, b: float | None) -> float | None:
    if a is None and b is None:
        return None
    return (a or 0.0) + (b or 0.0)


def _merge_usage(previous: dict | None, response: ProviderResponse) -> dict:
    prev = previous or {}
    return {
        "input_tokens": _sum_optional_int(prev.get("input_tokens"), response.input_tokens),
        "output_tokens": _sum_optional_int(prev.get("output_tokens"), response.output_tokens),
        "total_tokens": _sum_optional_int(prev.get("total_tokens"), response.total_tokens),
        "estimated_cost": _sum_optional_float(prev.get("estimated_cost"), response.estimated_cost),
        "actual_cost": _sum_optional_float(prev.get("actual_cost"), response.actual_cost),
    }


def _error_summary(exc: ValidationError) -> str:
    errors = exc.errors()
    first = errors[0] if errors else {}
    loc = ".".join(str(part) for part in first.get("loc", ()))
    return f"Validation failed at {loc or 'root'}: {first.get('msg', 'invalid value')}"[:300]


def build_idea_graph(
    *,
    generate: GenerateFn,
    persist_cb: PersistFn,
    max_corrections: int = 1,
    max_prompt_chars: int = 8000,
    request_schema: type[BaseModel] = IdeaGenerationRequest,
    output_schema: type[BaseModel] = IdeaGenerationResult,
):
    """Build the idea generation graph.

    The graph never writes to the database itself: `persist` is an application
    service callback. No LangGraph checkpointer is attached — agent_runs is the
    single execution history.
    """

    def validate_input(state: IdeaGraphState) -> dict:
        try:
            request = request_schema.model_validate(state["request"]).model_dump()
            if (
                len(request["topic"]) + len(request["target_audience"])
                + len(request["language"]) + len(request["tone"])
                > max_prompt_chars
            ):
                raise ValueError("Prompt fields exceed configured size limit")
            return {"request": request, "status": "running"}
        except (ValidationError, ValueError, KeyError) as exc:
            return {
                "error_code": "INVALID_INPUT",
                "error_message": sanitize_error(exc, 300),
                "status": "failed",
            }

    def build_prompt(state: IdeaGraphState) -> dict:
        schema = copy.deepcopy(output_schema.model_json_schema())
        expected_count = state["request"].get("number_of_ideas")
        if expected_count is not None and "ideas" in schema.get("properties", {}):
            count_int = int(expected_count)
            schema["properties"]["ideas"]["minItems"] = count_int
            schema["properties"]["ideas"]["maxItems"] = count_int
        messages = build_idea_prompt(state["request"], schema)
        return {"messages": [m.model_dump() for m in messages], "response_schema": schema}

    def call_provider(state: IdeaGraphState) -> dict:
        try:
            messages = [Message.model_validate(m) for m in state["messages"]]
            response = generate(
                messages, ModelConfig(response_schema=state["response_schema"])
            )
            return {
                "response": response.model_dump(),
                "usage": {
                    "input_tokens": response.input_tokens,
                    "output_tokens": response.output_tokens,
                    "total_tokens": response.total_tokens,
                    "estimated_cost": response.estimated_cost,
                    "actual_cost": response.actual_cost,
                },
                "duration_ms": response.duration_ms,
            }
        except AIError as exc:
            return {"error_code": exc.code, "error_message": exc.message, "status": "failed"}
        except Exception as exc:
            return {
                "error_code": "PROVIDER_ERROR",
                "error_message": sanitize_error(exc),
                "status": "failed",
            }

    def _validate_exact_ideas(cleaned: str, state: IdeaGraphState) -> BaseModel:
        result = output_schema.model_validate_json(cleaned)
        expected_count = state["request"].get("number_of_ideas")
        if expected_count is not None and hasattr(result, "ideas"):
            actual = len(getattr(result, "ideas"))
            if actual != int(expected_count):
                raise ValueError(f"Expected exactly {int(expected_count)} ideas, got {actual}")
        return result

    def validate_output(state: IdeaGraphState) -> dict:
        if state.get("error_code"):
            return {}
        try:
            cleaned = _strip_code_fences(state["response"]["content"])
            result = _validate_exact_ideas(cleaned, state)
            return {"output": result.model_dump(), "needs_correction": False, "error_code": None, "error_message": None}
        except (ValidationError, ValueError, KeyError) as exc:
            if isinstance(exc, ValidationError):
                message = _error_summary(exc)
            else:
                message = sanitize_error(exc, 300)
            return {
                "needs_correction": True,
                "error_code": "STRUCTURED_OUTPUT_ERROR",
                "error_message": message,
            }

    def correct_output(state: IdeaGraphState) -> dict:
        messages = build_correction_prompt(
            state.get("error_message", ""),
            state.get("response_schema"),
            original_request=state.get("request"),
            previous_output=state.get("response", {}).get("content"),
        )
        attempts = int(state.get("correction_attempts", 0)) + 1
        try:
            response = generate(
                messages, ModelConfig(response_schema=state["response_schema"])
            )
            merged_usage = _merge_usage(state.get("usage"), response)
            total_duration = int(state.get("duration_ms", 0)) + response.duration_ms
            try:
                result = _validate_exact_ideas(_strip_code_fences(response.content), state)
            except (ValidationError, ValueError) as exc:
                msg = _error_summary(exc) if isinstance(exc, ValidationError) else sanitize_error(exc, 300)
                return {
                    "response": response.model_dump(),
                    "correction_attempts": attempts,
                    "needs_correction": True,
                    "error_code": "STRUCTURED_OUTPUT_ERROR",
                    "error_message": msg,
                    "usage": merged_usage,
                    "duration_ms": total_duration,
                }
            return {
                "output": result.model_dump(),
                "needs_correction": False,
                "error_code": None,
                "error_message": None,
                "correction_attempts": attempts,
                "usage": merged_usage,
                "duration_ms": total_duration,
            }
        except AIError as exc:
            return {
                "correction_attempts": attempts,
                "needs_correction": False,
                "error_code": exc.code,
                "error_message": exc.message,
            }
        except Exception as exc:
            return {
                "correction_attempts": attempts,
                "needs_correction": False,
                "error_code": "PROVIDER_ERROR",
                "error_message": sanitize_error(exc),
            }

    def persist(state: IdeaGraphState) -> dict:
        final_status = (
            "failed" if state.get("error_code") or state.get("needs_correction") else "succeeded"
        )
        persist_cb(dict(state))
        return {"status": final_status, "persisted": True}

    def after_validate(state: IdeaGraphState) -> str:
        return "persist" if state.get("error_code") else "build_prompt"

    def after_provider(state: IdeaGraphState) -> str:
        return "persist" if state.get("error_code") else "validate_output"

    def after_validation(state: IdeaGraphState) -> str:
        if state.get("needs_correction") and state.get("correction_attempts", 0) < max_corrections:
            return "correct_output"
        return "persist"

    builder = StateGraph(IdeaGraphState)
    builder.add_node("validate_input", validate_input)
    builder.add_node("build_prompt", build_prompt)
    builder.add_node("call_provider", call_provider)
    builder.add_node("validate_output", validate_output)
    builder.add_node("correct_output", correct_output)
    builder.add_node("persist", persist)

    builder.add_edge(START, "validate_input")
    builder.add_conditional_edges(
        "validate_input", after_validate, {"build_prompt": "build_prompt", "persist": "persist"}
    )
    builder.add_edge("build_prompt", "call_provider")
    builder.add_conditional_edges(
        "call_provider", after_provider, {"validate_output": "validate_output", "persist": "persist"}
    )
    builder.add_conditional_edges(
        "validate_output", after_validation, {"correct_output": "correct_output", "persist": "persist"}
    )
    builder.add_edge("correct_output", "persist")
    builder.add_edge("persist", END)
    return builder.compile()
