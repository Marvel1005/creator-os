"""Discovery API tests."""

import uuid

from app.ai.providers.mock import MockLLMProvider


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
        "/api/v1/workspaces", json={"name": "Discovery WS"}, headers=headers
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


def test_discovery_endpoints_require_auth(client):
    assert client.post("/api/v1/discovery/topics", json={}).status_code == 401
    assert client.get("/api/v1/discovery/topics").status_code == 401
    assert client.post("/api/v1/discovery/research", json={}).status_code == 401
    assert client.get("/api/v1/discovery/research").status_code == 401


def test_discover_topics_and_list(client, mock_factory):
    token = _register(client, f"discover-{uuid.uuid4()}@example.com")
    workspace_id, niche_id = _workspace_and_niche(client, token)
    headers = {"Authorization": f"Bearer {token}"}
    mock_factory["provider"] = MockLLMProvider()

    response = client.post(
        "/api/v1/discovery/topics",
        json={
            "workspace_id": workspace_id,
            "niche_id": niche_id,
            "keywords": ["AI", "automation"],
            "target_audience": "Developers",
            "language": "English",
            "tone": "Informative",
            "number_of_topics": 3,
        },
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert "topics" in body
    assert len(body["topics"]) >= 1
    topic_id = body["topics"][0]["id"]

    listed = client.get("/api/v1/discovery/topics", headers=headers)
    assert listed.status_code == 200
    assert any(t["id"] == topic_id for t in listed.json())

    detail = client.get(f"/api/v1/discovery/topics/{topic_id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["id"] == topic_id


def test_update_topic_status_api(client, mock_factory):
    token = _register(client, f"status-{uuid.uuid4()}@example.com")
    workspace_id, niche_id = _workspace_and_niche(client, token)
    headers = {"Authorization": f"Bearer {token}"}
    mock_factory["provider"] = MockLLMProvider()

    created = client.post(
        "/api/v1/discovery/topics",
        json={
            "workspace_id": workspace_id,
            "niche_id": niche_id,
            "keywords": ["AI"],
            "target_audience": "Developers",
            "language": "English",
            "tone": "Informative",
            "number_of_topics": 1,
        },
        headers=headers,
    )
    topic_id = created.json()["topics"][0]["id"]

    updated = client.patch(
        f"/api/v1/discovery/topics/{topic_id}/status",
        params={"topic_status": "approved"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["topic_status"] == "approved"


def test_workspace_isolation_discovery(client, mock_factory):
    owner_token = _register(client, f"owner-{uuid.uuid4()}@example.com")
    workspace_id, niche_id = _workspace_and_niche(client, owner_token)
    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    mock_factory["provider"] = MockLLMProvider()

    created = client.post(
        "/api/v1/discovery/topics",
        json={
            "workspace_id": workspace_id,
            "niche_id": niche_id,
            "keywords": ["AI"],
            "target_audience": "Developers",
            "language": "English",
            "tone": "Informative",
            "number_of_topics": 1,
        },
        headers=owner_headers,
    )
    topic_id = created.json()["topics"][0]["id"]

    other_token = _register(client, f"other-{uuid.uuid4()}@example.com")
    other_headers = {"Authorization": f"Bearer {other_token}"}
    assert client.get(
        f"/api/v1/discovery/topics/{topic_id}", headers=other_headers
    ).status_code == 404


def test_update_topic_status_json_body_validation_and_workspace_delete(client, mock_factory):
    token = _register(client, f"cascade-{uuid.uuid4()}@example.com")
    workspace_id, niche_id = _workspace_and_niche(client, token)
    headers = {"Authorization": f"Bearer {token}"}
    mock_factory["provider"] = MockLLMProvider()

    created = client.post(
        "/api/v1/discovery/topics",
        json={
            "workspace_id": workspace_id,
            "niche_id": niche_id,
            "keywords": ["cascade"],
            "target_audience": "Developers",
            "language": "English",
            "tone": "Informative",
            "number_of_topics": 1,
        },
        headers=headers,
    )
    topic_id = created.json()["topics"][0]["id"]

    # Invalid status must be rejected with 422
    bad = client.patch(
        f"/api/v1/discovery/topics/{topic_id}/status",
        json={"topic_status": "bogus"},
        headers=headers,
    )
    assert bad.status_code == 422

    # JSON body status update must succeed
    good = client.patch(
        f"/api/v1/discovery/topics/{topic_id}/status",
        json={"topic_status": "approved"},
        headers=headers,
    )
    assert good.status_code == 200
    assert good.json()["topic_status"] == "approved"

    # Deleting workspace with discovered topics must cascade cleanly
    deleted = client.delete(f"/api/v1/workspaces/{workspace_id}", headers=headers)
    assert deleted.status_code == 204
