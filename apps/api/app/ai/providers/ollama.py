import os
from pathlib import Path
import time
from urllib.parse import urlsplit, urlunsplit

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

    @staticmethod
    def _in_container() -> bool:
        return Path("/.dockerenv").exists() or os.getenv("RUNNING_IN_DOCKER", "").lower() == "true"

    def _candidate_base_urls(self) -> list[str]:
        primary = (self.cfg.ollama_base_url or "http://localhost:11434").strip().rstrip("/")
        urls = [primary]
        parsed = urlsplit(primary)
        if self._in_container() and (parsed.hostname or "").lower() in {"localhost", "127.0.0.1", "::1"}:
            port = parsed.port or 11434
            docker_host = urlunsplit(
                (parsed.scheme or "http", f"host.docker.internal:{port}", parsed.path, "", "")
            )
            if docker_host not in urls:
                urls.append(docker_host)
        return urls

    def _new_client(
        self, base_url: str | None = None, *, force_ipv4: bool = False
    ) -> tuple[httpx.Client, bool]:
        if self._client is not None:
            return self._client, False
        kwargs: dict = {
            "base_url": base_url or self.cfg.ollama_base_url,
            "timeout": self.cfg.ollama_timeout_seconds,
            "trust_env": False,
        }
        if force_ipv4:
            kwargs["transport"] = httpx.HTTPTransport(local_address="0.0.0.0")
        return httpx.Client(**kwargs), True

    def _call_with_fallback(
        self,
        method: str,
        path: str,
        *,
        json_payload: dict | None = None,
        timeout: float,
    ) -> httpx.Response:
        if self._client is not None:
            if method == "POST":
                return self._client.post(path, json=json_payload, timeout=timeout)
            return self._client.get(path, timeout=timeout)

        last_exc: Exception | None = None
        for url in self._candidate_base_urls():
            for force_ipv4 in (False, True):
                client, owned = self._new_client(url, force_ipv4=force_ipv4)
                try:
                    if method == "POST":
                        return client.post(path, json=json_payload, timeout=timeout)
                    return client.get(path, timeout=timeout)
                except httpx.ConnectError as exc:
                    last_exc = exc
                    continue
                finally:
                    if owned:
                        client.close()
        assert last_exc is not None
        raise last_exc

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

        try:
            response = self._call_with_fallback(
                "POST",
                "/api/chat",
                json_payload=payload,
                timeout=config.timeout_seconds or self.cfg.ollama_timeout_seconds,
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
            hint = (
                "Ensure Ollama is running on the host and reachable via host.docker.internal:11434."
                if self._in_container()
                else "Ensure Ollama is running locally (ollama serve) or switch providers in /ai/settings."
            )
            raise ProviderUnavailableError(
                f"Cannot reach Ollama at {self.cfg.ollama_base_url}: {sanitize_error(exc)}. {hint}"
            ) from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderValidationError(
                f"Malformed Ollama response: {sanitize_error(exc)}"
            ) from exc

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
        try:
            response = self._call_with_fallback("GET", "/api/tags", timeout=5.0)
            response.raise_for_status()
            data = response.json()
            models = [str(m.get("name", "")) for m in data.get("models", []) if m.get("name")]
            return ProviderAvailability(
                configured=True,
                connected=True,
                models=models,
                detail=f"Ollama reachable ({self.cfg.ollama_base_url})",
            )
        except Exception as exc:
            return ProviderAvailability(
                configured=True,
                connected=False,
                models=[],
                detail=f"{self.cfg.ollama_base_url}: {sanitize_error(exc)}",
            )
