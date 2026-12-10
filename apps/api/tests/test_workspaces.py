def _token(client) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "creator@example.com", "password": "password123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def test_create_workspace_returns_201(client):
    token = _token(client)
    response = client.post(
        "/api/v1/workspaces",
        json={"name": "My First Niche", "description": "Testing"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "My First Niche"
    assert body["id"]


def test_create_workspace_requires_auth(client):
    response = client.post("/api/v1/workspaces", json={"name": "No Auth"})
    assert response.status_code == 401


def test_create_workspace_missing_name_returns_422(client):
    token = _token(client)
    response = client.post(
        "/api/v1/workspaces",
        json={"description": "No name"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 422


def test_workspace_crud_flow(client):
    token = _token(client)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        "/api/v1/workspaces",
        json={"name": "Tech Niche", "description": "AI tools"},
        headers=headers,
    )
    assert created.status_code == 201
    workspace_id = created.json()["id"]

    listed = client.get("/api/v1/workspaces", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == workspace_id

    fetched = client.get(f"/api/v1/workspaces/{workspace_id}", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Tech Niche"

    updated = client.patch(
        f"/api/v1/workspaces/{workspace_id}",
        json={"name": "AI Tools Niche"},
        headers=headers,
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "AI Tools Niche"

    deleted = client.delete(f"/api/v1/workspaces/{workspace_id}", headers=headers)
    assert deleted.status_code == 204

    missing = client.get(f"/api/v1/workspaces/{workspace_id}", headers=headers)
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"


def test_delete_workspace_cascades_agent_runs_and_usage(client, mock_factory):
    token = _token(client)
    headers = {"Authorization": f"Bearer {token}"}
    ws = client.post("/api/v1/workspaces", json={"name": "With Runs"}, headers=headers).json()
    niche = client.post(
        f"/api/v1/workspaces/{ws['id']}/niches", json={"name": "Science"}, headers=headers
    ).json()
    gen = client.post(
        "/api/v1/agents/ideas/generate",
        json={
            "workspace_id": ws["id"],
            "niche_id": niche["id"],
            "topic": "Black holes",
            "target_audience": "Students",
            "language": "English",
            "tone": "Clear",
            "number_of_ideas": 1,
        },
        headers=headers,
        params={"background": False},
    )
    assert gen.status_code == 200
    assert gen.json()["status"] == "succeeded"

    deleted = client.delete(f"/api/v1/workspaces/{ws['id']}", headers=headers)
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/workspaces/{ws['id']}", headers=headers).status_code == 404
