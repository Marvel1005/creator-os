import time

import httpx

from app.ai.exceptions import (
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderValidationError,
)
from app.ai.providers.base import BaseLLMProvider, ProviderAvailability, sanitize_error
from app.ai.schemas.base import (
    Message,
    ModelConfig,
    ProviderCapabilities,
    ProviderResponse,
)
from app.config import settings


class OpenAICompatibleProvider(BaseLLMProvider):
    """Adapter for OpenAI-compatible chat completion APIs (Groq, OpenRouter, Cerebras, etc.)."""

    name = "openai_compat"
    capabilities = ProviderCapabilities(
        structured_output=True, system_messages=True, local=False, paid=False
    )

    def __init__(
        self,
        *,
        provider_name: str,
        api_key: str,
        base_url: str,
        model: str,
        cfg=None,
        paid: bool = False,
        client: httpx.Client | None = None,
        extra_headers: dict[str, str] | None = None,
    ):
        super().__init__(model, cfg or settings)
        self.name = provider_name
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.capabilities.paid = paid
        self._client = client
        self._extra_headers = extra_headers or {}

    def is_configured(self) -> bool:
        return bool(self.api_key and self.base_url and self.model)

    def is_enabled(self) -> bool:
        if not self.is_configured():
            return False
        if self.capabilities.paid and not self.cfg.allow_paid_providers:
            return False
        return True

    def _new_client(self) -> tuple[httpx.Client, bool]:
        if self._client is not None:
            return self._client, False
        return (
            httpx.Client(
                base_url=self.base_url,
                timeout=self.cfg.llm_timeout_seconds,
            ),
            True,
        )

    def generate(self, messages: list[Message], config: ModelConfig) -> ProviderResponse:
        if not self.api_key or not self.base_url:
            raise ProviderUnavailableError(f"{self.name} API key or base URL is not configured")
        if self.capabilities.paid and not self.cfg.allow_paid_providers:
            raise ProviderUnavailableError(
                f"{self.name} paid model requires ALLOW_PAID_PROVIDERS=true"
            )

        started = time.perf_counter()
        payload: dict = {
            "model": self.model,
            "messages": [m.model_dump() for m in messages],
            "temperature": config.temperature,
        }
        if config.max_tokens is not None:
            payload["max_tokens"] = config.max_tokens
        if config.response_schema is not None:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            **self._extra_headers,
        }

        client, owned = self._new_client()
        try:
            response = client.post(
                "/chat/completions",
                json=payload,
                headers=headers,
                timeout=config.timeout_seconds or self.cfg.llm_timeout_seconds,
            )
            if response.status_code == 429:
                raise ProviderRateLimitError(
                    f"{self.name} rate limit reached; retry later or switch free provider"
                )
            response.raise_for_status()
            data = response.json()
            choices = data.get("choices") or []
            if not choices:
                raise ProviderValidationError(f"{self.name} returned no completion choices")
            first = choices[0]
            content = first["message"]["content"]
            finish_reason = first.get("finish_reason")
            usage = data.get("usage") or {}
            input_tokens = usage.get("prompt_tokens")
            output_tokens = usage.get("completion_tokens")
            total_tokens = usage.get("total_tokens")
            if total_tokens is None and isinstance(input_tokens, int) and isinstance(output_tokens, int):
                total_tokens = input_tokens + output_tokens
            request_id = data.get("id") or response.headers.get("x-request-id")
        except ProviderRateLimitError:
            raise
        except ProviderValidationError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(
                f"{self.name} request timed out: {sanitize_error(exc)}"
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(
                f"{self.name} returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(
                f"Cannot reach {self.name}: {sanitize_error(exc)}"
            ) from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderValidationError(
                f"Malformed {self.name} response: {sanitize_error(exc)}"
            ) from exc
        finally:
            if owned:
                client.close()

        duration_ms = int((time.perf_counter() - started) * 1000)
        return ProviderResponse(
            provider=self.name,
            model=data.get("model") or self.model,
            content=str(content or ""),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            estimated_cost=0.0 if not self.capabilities.paid else self.cost_for_tokens(input_tokens, output_tokens),
            actual_cost=0.0 if not self.capabilities.paid else None,
            duration_ms=duration_ms,
            finish_reason=str(finish_reason) if finish_reason is not None else None,
            request_id=str(request_id) if request_id is not None else None,
        )

    def check_availability(self) -> ProviderAvailability:
        if not self.api_key or not self.base_url:
            return ProviderAvailability(
                configured=False,
                connected=False,
                models=[self.model] if self.model else [],
                detail=f"{self.name} API key is not configured",
            )
        return ProviderAvailability(
            configured=True,
            connected=False,
            models=[self.model] if self.model else [],
            detail="Configured; live connectivity not verified (no quota spent at startup)",
        )
