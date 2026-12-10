def _token(client) -> str:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "creator@example.com", "password": "password123"},
    )
    assert response.status_code == 201
    return response.json()["access_token"]


def _create_workspace(client, token: str) -> str:
    response = client.post(
        "/api/v1/workspaces",
        json={"name": "Education"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def test_create_niche_returns_201(client):
    token = _token(client)
    workspace_id = _create_workspace(client, token)
    response = client.post(
        f"/api/v1/workspaces/{workspace_id}/niches",
        json={"name": "Interesting Facts", "description": "Fun facts"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Interesting Facts"
    assert body["workspace_id"] == workspace_id
    assert body["config"] == {}


def test_create_niche_unknown_workspace_returns_404(client):
    token = _token(client)
    response = client.post(
        "/api/v1/workspaces/does-not-exist/niches",
        json={"name": "Niche"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "WORKSPACE_NOT_FOUND"


def test_niche_crud_flow(client):
    token = _token(client)
    workspace_id = _create_workspace(client, token)
    headers = {"Authorization": f"Bearer {token}"}

    created = client.post(
        f"/api/v1/workspaces/{workspace_id}/niches",
        json={"name": "Space", "description": "Space exploration"},
        headers=headers,
    )
    assert created.status_code == 201
    niche_id = created.json()["id"]

    listed = client.get(f"/api/v1/workspaces/{workspace_id}/niches", headers=headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["id"] == niche_id

    fetched = client.get(
        f"/api/v1/workspaces/{workspace_id}/niches/{niche_id}",
        headers=headers,
    )
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "Space"

    deleted = client.delete(
        f"/api/v1/workspaces/{workspace_id}/niches/{niche_id}",
        headers=headers,
    )
    assert deleted.status_code == 204

    missing = client.get(
        f"/api/v1/workspaces/{workspace_id}/niches/{niche_id}",
        headers=headers,
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NICHE_NOT_FOUND"


def test_niche_ownership_isolation(client):
    owner_token = client.post(
        "/api/v1/auth/register",
        json={"email": "niche-owner@example.com", "password": "password123"},
    ).json()["access_token"]
    other_token = client.post(
        "/api/v1/auth/register",
        json={"email": "niche-other@example.com", "password": "password123"},
    ).json()["access_token"]

    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    other_headers = {"Authorization": f"Bearer {other_token}"}
    workspace_id = _create_workspace(client, owner_token)
    created = client.post(
        f"/api/v1/workspaces/{workspace_id}/niches",
        json={"name": "Private Niche"},
        headers=owner_headers,
    )
    assert created.status_code == 201
    niche_id = created.json()["id"]

    assert client.get(f"/api/v1/workspaces/{workspace_id}/niches", headers=other_headers).status_code == 404
    assert client.post(
        f"/api/v1/workspaces/{workspace_id}/niches",
        json={"name": "Injected"},
        headers=other_headers,
    ).status_code == 404
    assert client.get(
        f"/api/v1/workspaces/{workspace_id}/niches/{niche_id}",
        headers=other_headers,
    ).status_code == 404
    assert client.patch(
        f"/api/v1/workspaces/{workspace_id}/niches/{niche_id}",
        json={"name": "Hijacked"},
        headers=other_headers,
    ).status_code == 404
    assert client.delete(
        f"/api/v1/workspaces/{workspace_id}/niches/{niche_id}",
        headers=other_headers,
    ).status_code == 404
