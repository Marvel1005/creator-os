"""Research API tests."""

import uuid

import pytest

from app.ai.providers.mock import MockLLMProvider
from app.ai.research.providers.factory import get_provider_factory as get_research_provider_factory
from app.ai.research.providers.mock import MockResearchProvider
from app.main import app


@pytest.fixture(autouse=True)
def _mock_research_provider():
    app.dependency_overrides[get_research_provider_factory] = (
        lambda: (lambda name=None: MockResearchProvider())
    )
    yield
    app.dependency_overrides.pop(get_research_provider_factory, None)


def _register(client, email: str) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def _workspace_and_niche_and_topic(client, token: str, mock_factory: dict) -> tuple[str, str, str]:
    headers = {"Authorization": f"Bearer {token}"}
    workspace = client.post(
        "/api/v1/workspaces", json={"name": "Research WS"}, headers=headers
    )
    assert workspace.status_code == 201
    workspace_id = workspace.json()["id"]
    niche = client.post(
        f"/api/v1/workspaces/{workspace_id}/niches",
        json={"name": "Science"},
        headers=headers,
    )
    assert niche.status_code == 201
    niche_id = niche.json()["id"]
    mock_factory["provider"] = MockLLMProvider()
    topic_resp = client.post(
        "/api/v1/discovery/topics",
        json={
            "workspace_id": workspace_id,
            "niche_id": niche_id,
            "keywords": ["science"],
            "target_audience": "Students",
            "language": "English",
            "tone": "Informative",
            "number_of_topics": 1,
        },
        headers=headers,
    )
    assert topic_resp.status_code == 200
    topic_id = topic_resp.json()["topics"][0]["id"]
    return workspace_id, niche_id, topic_id


def test_research_endpoints_require_auth(client):
    assert client.post("/api/v1/discovery/research", json={}).status_code == 401
    assert client.get("/api/v1/discovery/research").status_code == 401


def test_start_and_get_research(client, mock_factory):
    token = _register(client, f"res-{uuid.uuid4()}@example.com")
    workspace_id, niche_id, topic_id = _workspace_and_niche_and_topic(client, token, mock_factory)
    headers = {"Authorization": f"Bearer {token}"}

    started = client.post(
        "/api/v1/discovery/research",
        json={
            "workspace_id": workspace_id,
            "niche_id": niche_id,
            "topic_id": topic_id,
            "research_question": "What is this topic about?",
            "max_sources": 5,
        },
        headers=headers,
        params={"background": False},
    )
    assert started.status_code == 200
    body = started.json()
    assert body["status"] == "succeeded"
    report_id = body["id"]

    detail = client.get(f"/api/v1/discovery/research/{report_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == report_id
    assert detail.json()["status"] == "succeeded"

    listed = client.get("/api/v1/discovery/research", headers=headers)
    assert listed.status_code == 200
    assert any(r["id"] == report_id for r in listed.json())


def test_research_retry(client, mock_factory):
    token = _register(client, f"retry-res-{uuid.uuid4()}@example.com")
    workspace_id, niche_id, topic_id = _workspace_and_niche_and_topic(client, token, mock_factory)
    headers = {"Authorization": f"Bearer {token}"}

    mock_factory["provider"] = MockLLMProvider()
    started = client.post(
        "/api/v1/discovery/research",
        json={
            "workspace_id": workspace_id,
            "niche_id": niche_id,
            "topic_id": topic_id,
            "research_question": "Test question",
            "max_sources": 5,
        },
        headers=headers,
        params={"background": False},
    )
    assert started.status_code == 200
    report_id = started.json()["id"]
    assert started.json()["status"] == "succeeded"
