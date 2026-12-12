import uuid

from app.ai.providers.base import ProviderAvailability
from app.ai.providers.mock import MockLLMProvider
from app.ai.providers.ollama import OllamaProvider
from app.config import settings


def _register(client, email: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def _workspace_and_niche(client, token: str) -> tuple[str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    workspace = client.post(
        "/api/v1/workspaces", json={"name": "Research"}, headers=headers
    )
    assert workspace.status_code == 201
    workspace_id = workspace.json()["id"]
    niche = client.post(
        f"/api/v1/workspaces/{workspace_id}/niches",
        json={"name": "Science"},
        headers=headers,
    )
    assert niche.status_code == 201
    return workspace_id, niche.json()["id"]


def _generate_payload(workspace_id: str, niche_id: str) -> dict:
    return {
        "workspace_id": workspace_id,
        "niche_id": niche_id,
        "topic": "How volcanic islands form",
        "target_audience": "Students",
        "language": "English",
        "tone": "Curious",
        "number_of_ideas": 2,
    }


def test_ai_endpoints_require_authentication(client):
    assert client.get("/api/v1/ai/providers").status_code == 401
    assert client.get("/api/v1/ai/ollama/status").status_code == 401
    assert client.post("/api/v1/agents/ideas/generate", json={}).status_code == 401
    assert client.get("/api/v1/agents/runs").status_code == 401


def test_providers_endpoint_reports_status_without_secrets(client, monkeypatch):
    token = _register(client, f"providers-{uuid.uuid4()}@example.com")
    monkeypatch.setattr(settings, "gemini_api_key", "SECRET-CONFIG-VALUE-123")
    monkeypatch.setattr(settings, "groq_api_key", "SECRET-GROQ-KEY-456")
    monkeypatch.setattr(
        OllamaProvider,
        "check_availability",
        lambda self: ProviderAvailability(configured=True, connected=False, models=[], detail="mocked offline"),
    )
    response = client.get(
        "/api/v1/ai/providers", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    names = {item["name"] for item in response.json()}
    assert names == {"ollama", "gemini", "groq", "openrouter", "cerebras", "mock"}
    assert "SECRET-CONFIG-VALUE-123" not in response.text
    assert "SECRET-GROQ-KEY-456" not in response.text
    gemini = next(item for item in response.json() if item["name"] == "gemini")
    assert gemini["configured"] is True
    assert gemini["status"] in {"disabled", "configured_unverified"}
    groq = next(item for item in response.json() if item["name"] == "groq")
    assert groq["configured"] is True
    assert groq["enabled"] is True
    assert groq["capabilities"]["paid"] is False


def test_ollama_status_endpoint(client, monkeypatch):
    token = _register(client, f"ollama-{uuid.uuid4()}@example.com")
    monkeypatch.setattr(
        OllamaProvider,
        "check_availability",
        lambda self: ProviderAvailability(configured=True, connected=False, models=[], detail="mocked offline"),
    )
    response = client.get(
        "/api/v1/ai/ollama/status", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 200
    assert isinstance(response.json()["connected"], bool)
    assert isinstance(response.json()["models"], list)


def test_usage_summary_and_local_workers_health(client, mock_factory):
    token = _register(client, f"usage-{uuid.uuid4()}@example.com")
    headers = {"Authorization": f"Bearer {token}"}
    summary = client.get("/api/v1/ai/usage/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["task_backend"] == settings.task_backend
    health = client.get("/api/v1/ai/workers/health", headers=headers)
    assert health.status_code == 200
    assert health.json()["healthy"] is True


def test_generate_ideas_and_retrieve_runs(client, mock_factory):
    token = _register(client, f"generate-{uuid.uuid4()}@example.com")
    workspace_id, niche_id = _workspace_and_niche(client, token)
    headers = {"Authorization": f"Bearer {token}"}

    response = client.post(
        "/api/v1/agents/ideas/generate",
        json=_generate_payload(workspace_id, niche_id),
        headers=headers,
        params={"background": False},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "succeeded", body
    assert len(body["output"]["ideas"]) == 2
    assert body["estimated_cost"] == 0
    run_id = body["run_id"]

    listed = client.get("/api/v1/agents/runs", headers=headers)
    assert listed.status_code == 200
    assert any(item["id"] == run_id for item in listed.json())

    detail = client.get(f"/api/v1/agents/runs/{run_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["output_payload"]["ideas"]
    assert detail.json()["status"] == "succeeded"


def test_retry_failed_run_via_api(client, mock_factory):
    token = _register(client, f"retry-{uuid.uuid4()}@example.com")
    workspace_id, niche_id = _workspace_and_niche(client, token)
    headers = {"Authorization": f"Bearer {token}"}
    mock_factory["provider"] = MockLLMProvider(malformed=True)
    failed = client.post(
        "/api/v1/agents/ideas/generate",
        json=_generate_payload(workspace_id, niche_id),
        headers=headers,
        params={"background": False},
    )
    assert failed.status_code == 200
    assert failed.json()["status"] == "failed"

    mock_factory["provider"] = MockLLMProvider()
    retried = client.post(
        f"/api/v1/agents/runs/{failed.json()['run_id']}/retry",
        headers=headers,
        params={"background": False},
    )
    assert retried.status_code == 200
    assert retried.json()["status"] == "succeeded"
    assert retried.json()["run_id"] != failed.json()["run_id"]


def test_workspace_isolation(client, mock_factory):
    owner_token = _register(client, f"owner-{uuid.uuid4()}@example.com")
    workspace_id, niche_id = _workspace_and_niche(client, owner_token)
    generated = client.post(
        "/api/v1/agents/ideas/generate",
        json=_generate_payload(workspace_id, niche_id),
        headers={"Authorization": f"Bearer {owner_token}"},
        params={"background": False},
    )
    assert generated.status_code == 200
    run_id = generated.json()["run_id"]

    other_token = _register(client, f"other-{uuid.uuid4()}@example.com")
    other_headers = {"Authorization": f"Bearer {other_token}"}
    assert client.post(
        "/api/v1/agents/ideas/generate",
        json=_generate_payload(workspace_id, niche_id),
        headers=other_headers,
    ).status_code == 400
    assert client.get(f"/api/v1/agents/runs/{run_id}", headers=other_headers).status_code == 404
    assert client.get(
        "/api/v1/agents/runs", params={"workspace_id": workspace_id}, headers=other_headers
    ).status_code == 404
