import json

import httpx
import pytest

from app.ai.exceptions import (
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from app.ai.providers.base import sanitize_error
from app.ai.providers.factory import get_provider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.mock import MockLLMProvider, _default_for_schema
from app.ai.providers.ollama import OllamaProvider
from app.ai.providers.openai_compat import OpenAICompatibleProvider
from app.ai.schemas.base import Message, ModelConfig
from app.ai.schemas.content_idea import IdeaGenerationResult
from app.config import settings

SCHEMA = IdeaGenerationResult.model_json_schema()
VALID_CONTENT = json.dumps(_default_for_schema(SCHEMA))
MESSAGES = [
    Message(role="system", content="You generate ideas."),
    Message(role="user", content="topic: AI tools"),
]


class FakeResponse:
    def __init__(self, data: dict, headers: dict | None = None):
        self._data = data
        self.headers = headers or {}

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class FakeOllamaClient:
    def __init__(self, data=None, error=None, tags=None, headers=None):
        self.data = data
        self.error = error
        self.tags = tags or {"models": [{"name": "llama3.2"}]}
        self.headers = headers or {}

    def post(self, url, json=None, timeout=None):
        if self.error:
            raise self.error
        return FakeResponse(self.data, self.headers)

    def get(self, url, timeout=None):
        return FakeResponse(self.tags)


def _ollama_data(content=VALID_CONTENT):
    return {
        "model": "llama3.2",
        "message": {"role": "assistant", "content": content},
        "prompt_eval_count": 11,
        "eval_count": 22,
        "done_reason": "stop",
    }


def test_ollama_response_parsing_and_structured_output():
    client = FakeOllamaClient(data=_ollama_data(), headers={"x-request-id": "req-1"})
    provider = OllamaProvider("llama3.2", settings, client=client)
    response = provider.generate(MESSAGES, ModelConfig(response_schema=SCHEMA))
    assert response.provider == "ollama"
    assert response.content == VALID_CONTENT
    assert response.input_tokens == 11
    assert response.output_tokens == 22
    assert response.total_tokens == 33
    assert response.estimated_cost == 0.0
    assert response.finish_reason == "stop"
    assert response.request_id == "req-1"
    parsed = IdeaGenerationResult.model_validate_json(response.content)
    assert len(parsed.ideas) >= 1


def test_ollama_unavailable_is_normalized():
    provider = OllamaProvider(
        "llama3.2", settings, client=FakeOllamaClient(error=httpx.RequestError("offline"))
    )
    with pytest.raises(ProviderUnavailableError):
        provider.generate(MESSAGES, ModelConfig())


def test_ollama_timeout_is_normalized():
    provider = OllamaProvider(
        "llama3.2", settings, client=FakeOllamaClient(error=httpx.TimeoutException("slow"))
    )
    with pytest.raises(ProviderTimeoutError):
        provider.generate(MESSAGES, ModelConfig())


def test_ollama_uses_local_inference_timeout_budget():
    captured = {}

    class _TimeoutCapturingClient(FakeOllamaClient):
        def post(self, url, json=None, timeout=None):
            captured["timeout"] = timeout
            return super().post(url, json=json, timeout=timeout)

    provider = OllamaProvider(
        "llama3.2", settings, client=_TimeoutCapturingClient(data=_ollama_data())
    )
    provider.generate(MESSAGES, ModelConfig())
    assert captured["timeout"] == settings.ollama_timeout_seconds
    assert settings.ollama_timeout_seconds >= settings.llm_timeout_seconds

    provider.generate(MESSAGES, ModelConfig(timeout_seconds=17))
    assert captured["timeout"] == 17


def test_ollama_malformed_response_is_rejected():
    provider = OllamaProvider("llama3.2", settings, client=FakeOllamaClient(data={"unexpected": 1}))
    with pytest.raises(Exception):
        provider.generate(MESSAGES, ModelConfig())


class FakeUsage:
    prompt_token_count = 10
    candidates_token_count = 20
    total_token_count = 30


class FakeCandidate:
    finish_reason = "STOP"


class FakeGeminiResponse:
    text = VALID_CONTENT
    usage_metadata = FakeUsage()
    response_id = "gemini-req-1"
    candidates = [FakeCandidate()]


class FakeGeminiModels:
    def __init__(self, error=None):
        self.error = error

    def generate_content(self, **kwargs):
        if self.error:
            raise self.error
        return FakeGeminiResponse()


class FakeGeminiClient:
    def __init__(self, error=None):
        self.models = FakeGeminiModels(error)


def test_gemini_missing_credentials():
    provider = GeminiProvider("", "gemini-4-hydrogen", settings)
    with pytest.raises(ProviderUnavailableError):
        provider.generate(MESSAGES, ModelConfig())


def test_gemini_response_normalization():
    provider = GeminiProvider(
        "test-key", "gemini-4-hydrogen", settings, client=FakeGeminiClient()
    )
    response = provider.generate(MESSAGES, ModelConfig(response_schema=SCHEMA))
    assert response.provider == "gemini"
    assert response.input_tokens == 10
    assert response.output_tokens == 20
    assert response.total_tokens == 30
    assert response.request_id == "gemini-req-1"
    assert response.estimated_cost is not None and response.estimated_cost > 0
    assert response.actual_cost is None
    IdeaGenerationResult.model_validate_json(response.content)


def test_gemini_errors_do_not_leak_api_key():
    provider = GeminiProvider(
        "SECRET-KEY-123", "gemini-4-hydrogen", settings,
        client=FakeGeminiClient(error=Exception("failed api_key=SECRET-KEY-123")),
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.generate(MESSAGES, ModelConfig())
    assert "SECRET-KEY-123" not in str(exc_info.value)
    assert "REDACTED" in str(exc_info.value)


def test_mock_provider_is_deterministic():
    provider = MockLLMProvider()
    first = provider.generate(MESSAGES, ModelConfig(response_schema=SCHEMA))
    second = MockLLMProvider().generate(MESSAGES, ModelConfig(response_schema=SCHEMA))
    assert first.content == second.content
    assert first.input_tokens == 100 and first.actual_cost == 0.0
    assert IdeaGenerationResult.model_validate_json(first.content)


def test_mock_provider_failure_and_malformed_output():
    with pytest.raises(ProviderError):
        MockLLMProvider(fail=True).generate(MESSAGES, ModelConfig())
    malformed = MockLLMProvider(malformed=True).generate(MESSAGES, ModelConfig(response_schema=SCHEMA))
    with pytest.raises(Exception):
        IdeaGenerationResult.model_validate_json(malformed.content)


def test_factory_rejects_unknown_and_disabled_paid_providers():
    from app.ai.exceptions import ProviderUnavailableError as Unavailable

    with pytest.raises(Unavailable):
        get_provider("unknown", None, settings)
    with pytest.raises(Unavailable):
        get_provider("gemini", None, settings)
    assert get_provider("mock", None, settings).name == "mock"


def test_sanitize_error_redacts_bearer_token():
    assert "REDACTED" in sanitize_error(Exception("Authorization: Bearer abcdef"))


class _FakeCompatResponse:
    def __init__(self, status_code: int, data: dict, headers: dict | None = None):
        self.status_code = status_code
        self._data = data
        self.headers = headers or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
            resp = httpx.Response(self.status_code, request=req)
            raise httpx.HTTPStatusError("HTTP error", request=req, response=resp)

    def json(self):
        return self._data


class _FakeCompatClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error
        self.last_headers = None

    def post(self, url, json=None, headers=None, timeout=None):
        self.last_headers = headers
        if self.error:
            raise self.error
        return self.response


def test_openai_compat_provider_parses_free_response_and_rate_limit():
    client = _FakeCompatClient(
        response=_FakeCompatResponse(
            200,
            {
                "id": "chatcmpl-1",
                "model": "llama-3.1-8b-instant",
                "choices": [{"message": {"content": VALID_CONTENT}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 15, "completion_tokens": 25, "total_tokens": 40},
            },
        )
    )
    provider = OpenAICompatibleProvider(
        provider_name="groq",
        api_key="gsk-secret",
        base_url="https://api.groq.com/openai/v1",
        model="llama-3.1-8b-instant",
        cfg=settings,
        paid=False,
        client=client,
    )
    resp = provider.generate(MESSAGES, ModelConfig(response_schema=SCHEMA))
    assert resp.provider == "groq"
    assert resp.input_tokens == 15 and resp.output_tokens == 25
    assert resp.estimated_cost == 0.0 and resp.actual_cost == 0.0
    assert client.last_headers["Authorization"] == "Bearer gsk-secret"

    limited_provider = OpenAICompatibleProvider(
        provider_name="groq",
        api_key="gsk-secret",
        base_url="https://api.groq.com/openai/v1",
        model="llama-3.1-8b-instant",
        cfg=settings,
        client=_FakeCompatClient(response=_FakeCompatResponse(429, {})),
    )
    with pytest.raises(ProviderRateLimitError):
        limited_provider.generate(MESSAGES, ModelConfig())


def test_factory_free_cloud_providers_and_gemini_free_tier():
    cfg = settings.model_copy(
        update={
            "groq_api_key": "gsk-test",
            "openrouter_api_key": "or-test",
            "gemini_api_key": "gem-test",
            "gemini_free_tier": True,
            "allow_paid_providers": False,
        }
    )
    groq = get_provider("groq", None, cfg)
    assert groq.name == "groq" and groq.capabilities.paid is False

    gemini = get_provider("gemini", None, cfg)
    assert gemini.name == "gemini" and gemini.capabilities.paid is False

    # OpenRouter non-:free model must be blocked when allow_paid_providers=False
    with pytest.raises(ProviderUnavailableError):
        get_provider("openrouter", "openai/gpt-4o", cfg)
    free_or = get_provider("openrouter", "meta-llama/llama-3.3-70b-instruct:free", cfg)
    assert free_or.capabilities.paid is False


def test_ollama_container_localhost_to_host_docker_internal_fallback(monkeypatch):
    cfg = settings.model_copy(update={"ollama_base_url": "http://localhost:11434"})
    provider = OllamaProvider("qwen2.5:0.5b", cfg)
    monkeypatch.setattr(provider, "_in_container", lambda: True)
    candidates = provider._candidate_base_urls()
    assert candidates == ["http://localhost:11434", "http://host.docker.internal:11434"]

    called: list[tuple[str, bool]] = []

    class _FakeHttpClient:
        def __init__(self, url: str, force_ipv4: bool):
            self.url = url
            self.force_ipv4 = force_ipv4

        def get(self, path: str, timeout=None):
            called.append((self.url, self.force_ipv4))
            if self.url != "http://host.docker.internal:11434":
                raise httpx.ConnectError("[Errno 101] Network is unreachable")
            return FakeResponse({"models": [{"name": "qwen2.5:0.5b"}]})

        def close(self):
            return None

    monkeypatch.setattr(
        provider,
        "_new_client",
        lambda base_url=None, *, force_ipv4=False: (_FakeHttpClient(base_url, force_ipv4), True),
    )
    avail = provider.check_availability()
    assert avail.connected is True
    assert avail.models == ["qwen2.5:0.5b"]
    assert ("http://host.docker.internal:11434", False) in called
