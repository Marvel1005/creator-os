import time

import httpx

from app.ai.exceptions import (
    ProviderError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ProviderValidationError,
)
from app.ai.providers.base import (
    BaseLLMProvider,
    ProviderAvailability,
    sanitize_error,
)
from app.ai.schemas.base import (
    Message,
    ModelConfig,
    ProviderCapabilities,
    ProviderResponse,
)
from app.config import settings


class OllamaProvider(BaseLLMProvider):
    name = "ollama"
    capabilities = ProviderCapabilities(
        structured_output=True, system_messages=True, local=True, paid=False
    )

    def __init__(self, model: str, cfg=None, client: httpx.Client | None = None):
        super().__init__(model, cfg or settings)
        self._client = client

    def _new_client(self) -> tuple[httpx.Client, bool]:
        if self._client is not None:
            return self._client, False
        return (
            httpx.Client(
                base_url=self.cfg.ollama_base_url,
                timeout=self.cfg.llm_timeout_seconds,
                trust_env=False,
            ),
            True,
        )

    def generate(self, messages: list[Message], config: ModelConfig) -> ProviderResponse:
        started = time.perf_counter()
        options: dict = {"temperature": config.temperature}
        if config.max_tokens is not None:
            options["num_predict"] = config.max_tokens
        payload: dict = {
            "model": self.model,
            "messages": [m.model_dump() for m in messages],
            "stream": False,
            "options": options,
        }
        if config.response_schema is not None:
            payload["format"] = config.response_schema

        client, owned = self._new_client()
        try:
            response = client.post(
                "/api/chat",
                json=payload,
                timeout=config.timeout_seconds or self.cfg.llm_timeout_seconds,
            )
            response.raise_for_status()
            data = response.json()
            content = data["message"]["content"]
            request_id = response.headers.get("x-request-id")
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"Ollama request timed out: {sanitize_error(exc)}") from exc
        except httpx.HTTPStatusError as exc:
            raise ProviderError(f"Ollama returned HTTP {exc.response.status_code}") from exc
        except httpx.RequestError as exc:
            raise ProviderUnavailableError(
                f"Cannot reach Ollama at configured local endpoint: {sanitize_error(exc)}"
            ) from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderValidationError(
                f"Malformed Ollama response: {sanitize_error(exc)}"
            ) from exc
        finally:
            if owned:
                client.close()

        input_tokens = data.get("prompt_eval_count")
        output_tokens = data.get("eval_count")
        total = (
            input_tokens + output_tokens
            if isinstance(input_tokens, int) and isinstance(output_tokens, int)
            else None
        )
        duration_ms = int((time.perf_counter() - started) * 1000)
        return ProviderResponse(
            provider=self.name,
            model=data.get("model") or self.model,
            content=str(content),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total,
            estimated_cost=self.cost_for_tokens(input_tokens, output_tokens),
            actual_cost=None,
            duration_ms=duration_ms,
            finish_reason=data.get("done_reason"),
            request_id=request_id,
        )

    def check_availability(self) -> ProviderAvailability:
        client, owned = self._new_client()
        try:
            response = client.get("/api/tags", timeout=5.0)
            response.raise_for_status()
            data = response.json()
            models = [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
            return ProviderAvailability(connected=True, models=models, detail="Ollama reachable")
        except Exception as exc:
            return ProviderAvailability(
                connected=False, models=[], detail=sanitize_error(exc)
            )
        finally:
            if owned:
                client.close()
