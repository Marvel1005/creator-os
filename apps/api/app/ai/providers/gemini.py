import time

from app.ai.exceptions import (
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.providers.base import BaseLLMProvider, ProviderAvailability, sanitize_error
from app.ai.schemas.base import (
    Message,
    ModelConfig,
    ProviderCapabilities,
    ProviderResponse,
)
from app.config import settings


class GeminiProvider(BaseLLMProvider):
    name = "gemini"
    capabilities = ProviderCapabilities(
        structured_output=True, system_messages=True, paid=True
    )

    def __init__(
        self,
        api_key: str,
        model: str,
        cfg=None,
        client=None,
        *,
        free_tier: bool = False,
    ):
        super().__init__(model, cfg or settings)
        self.api_key = api_key
        self._client = client
        self.free_tier = free_tier
        if free_tier:
            self.capabilities.paid = False

    def is_configured(self) -> bool:
        return bool(self.api_key)

    def is_enabled(self) -> bool:
        return bool(self.api_key) and (
            bool(self.cfg.allow_paid_providers) or bool(self.cfg.gemini_free_tier)
        )

    def _get_client(self):
        if self._client is not None:
            return self._client
        from google import genai
        from google.genai import types

        return genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=self.cfg.llm_timeout_seconds * 1000),
        )

    def generate(self, messages: list[Message], config: ModelConfig) -> ProviderResponse:
        if not self.api_key:
            raise ProviderUnavailableError("Gemini API key is not configured")
        started = time.perf_counter()
        try:
            from google.genai import types

            client = self._get_client()
            system = "\n".join(m.content for m in messages if m.role == "system")
            user = "\n".join(m.content for m in messages if m.role == "user")
            kwargs: dict = {"system_instruction": system, "temperature": config.temperature}
            if config.max_tokens is not None:
                kwargs["max_output_tokens"] = config.max_tokens
            if config.response_schema is not None:
                kwargs["response_mime_type"] = "application/json"
                kwargs["response_json_schema"] = config.response_schema
            response = client.models.generate_content(
                model=self.model,
                contents=user,
                config=types.GenerateContentConfig(**kwargs),
            )
            content = response.text
            usage = getattr(response, "usage_metadata", None)
            input_tokens = getattr(usage, "prompt_token_count", None)
            output_tokens = getattr(usage, "candidates_token_count", None)
            total = getattr(usage, "total_token_count", None)
            if total is None and isinstance(input_tokens, int) and isinstance(output_tokens, int):
                total = input_tokens + output_tokens
            request_id = getattr(response, "response_id", None)
            finish_reason = None
            candidates = getattr(response, "candidates", None)
            if candidates:
                finish_reason = getattr(candidates[0], "finish_reason", None)
        except Exception as exc:
            message = sanitize_error(exc)
            if "429" in message or "quota" in message.lower() or "rate limit" in message.lower():
                raise ProviderRateLimitError(f"Gemini rate limit reached: {message}") from exc
            if "timeout" in message.lower() or "deadline" in message.lower():
                raise ProviderTimeoutError(f"Gemini request timed out: {message}") from exc
            raise ProviderError(f"Gemini request failed: {message}") from exc

        duration_ms = int((time.perf_counter() - started) * 1000)
        return ProviderResponse(
            provider=self.name,
            model=self.model,
            content=str(content or ""),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total,
            estimated_cost=0.0 if self.free_tier else self.cost_for_tokens(input_tokens, output_tokens),
            actual_cost=0.0 if self.free_tier else None,
            duration_ms=duration_ms,
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            request_id=str(request_id) if request_id is not None else None,
        )

    def check_availability(self) -> ProviderAvailability:
        if not self.api_key:
            return ProviderAvailability(
                configured=False, connected=False, detail="GEMINI_API_KEY is not configured"
            )
        mode = "free tier" if self.cfg.gemini_free_tier and not self.cfg.allow_paid_providers else "paid tier"
        return ProviderAvailability(
            configured=True,
            connected=False,
            models=[self.model],
            detail=f"Configured ({mode}); live connectivity not verified (no request made at startup)",
        )
