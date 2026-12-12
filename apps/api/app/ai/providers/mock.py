import json

from app.ai.exceptions import ProviderError
from app.ai.providers.base import BaseLLMProvider, ProviderAvailability
from app.ai.schemas.base import (
    Message,
    ModelConfig,
    ProviderCapabilities,
    ProviderResponse,
)
from app.config import settings


def _default_for_schema(schema: dict, depth: int = 0, root: dict | None = None) -> object:
    """Build one deterministic, schema-valid JSON value (for tests only)."""
    root = root if root is not None else schema
    if depth > 6:
        return "x"
    if "$ref" in schema:
        name = str(schema["$ref"]).split("/")[-1]
        target = root.get("$defs", {}).get(name) or root.get("definitions", {}).get(name)
        if target is not None:
            return _default_for_schema(target, depth + 1, root)
        return "x"
    if "const" in schema:
        return schema["const"]
    if "default" in schema and isinstance(schema["default"], (str, int, float, bool)):
        return schema["default"]
    if "anyOf" in schema:
        options = [s for s in schema["anyOf"] if s.get("type") != "null"]
        if options:
            return _default_for_schema(options[0], depth + 1, root)
    kind = schema.get("type")
    if kind == "object":
        return {
            k: _default_for_schema(v, depth + 1, root)
            for k, v in schema.get("properties", {}).items()
        }
    if kind == "array":
        min_items = max(int(schema.get("minItems", 1)), 1)
        max_items = int(schema["maxItems"]) if "maxItems" in schema else 20
        count = max(1, min(min_items, max_items, 20))
        return [_default_for_schema(schema.get("items", {}), depth + 1, root) for _ in range(count)]
    if kind == "string":
        values = schema.get("enum")
        if values:
            return values[0]
        return "x" * max(int(schema.get("minLength", 3)), 3)
    if kind == "integer":
        return int(schema.get("minimum", 30))
    if kind == "number":
        return float(schema.get("minimum", 1.0))
    if kind == "boolean":
        return True
    return "x"


class MockLLMProvider(BaseLLMProvider):
    """Deterministic, network-free provider. Explicit selection only."""

    name = "mock"
    capabilities = ProviderCapabilities(
        structured_output=True, system_messages=True, local=True, paid=False
    )

    def __init__(
        self,
        model: str = "mock-model",
        cfg=None,
        *,
        content: str | None = None,
        responses: list[str] | None = None,
        fail: bool = False,
        malformed: bool = False,
        input_tokens: int = 100,
        output_tokens: int = 50,
    ):
        super().__init__(model, cfg or settings)
        self.content = content
        self.responses = list(responses or [])
        self.fail = fail
        self.malformed = malformed
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens

    def generate(self, messages: list[Message], config: ModelConfig) -> ProviderResponse:
        if self.fail:
            raise ProviderError("Mock provider configured to fail")
        if self.responses:
            content = self.responses.pop(0)
        elif self.content is not None:
            content = self.content
        elif self.malformed:
            content = "{ this is not valid JSON"
        elif config.response_schema is not None:
            content = json.dumps(_default_for_schema(config.response_schema))
        else:
            content = '{"ok": true}'
        return ProviderResponse(
            provider=self.name,
            model=self.model,
            content=content,
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
            total_tokens=self.input_tokens + self.output_tokens,
            estimated_cost=self.cost_for_tokens(self.input_tokens, self.output_tokens),
            actual_cost=0.0,
            duration_ms=1,
            finish_reason="stop",
            request_id="mock-request",
        )

    def check_availability(self) -> ProviderAvailability:
        return ProviderAvailability(
            configured=True, connected=True, models=[self.model], detail="Deterministic test provider"
        )
