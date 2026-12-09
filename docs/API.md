# CreatorOS — API Design

Base path: `/api/v1`.

## Phase 1 implemented endpoints

### Health

- `GET /api/v1/health` → `{"status": "ok", "service": "creatoros-api"}`

### Auth

- `POST /api/v1/auth/register` → create user, return access token (201)
- `POST /api/v1/auth/login` → return access token
- `GET /api/v1/auth/me` → current user (Bearer)

### Workspaces (Bearer required)

- `POST /api/v1/workspaces` → create (201)
- `GET /api/v1/workspaces` → list workspaces of current user
- `GET /api/v1/workspaces/{workspace_id}` → get
- `PATCH /api/v1/workspaces/{workspace_id}` → update
- `DELETE /api/v1/workspaces/{workspace_id}` → delete (204)

### Niches (Bearer + workspace required)

- `POST /api/v1/workspaces/{workspace_id}/niches` → create (201)
- `GET /api/v1/workspaces/{workspace_id}/niches` → list
- `GET /api/v1/workspaces/{workspace_id}/niches/{niche_id}` → get
- `PATCH /api/v1/workspaces/{workspace_id}/niches/{niche_id}` → update
- `DELETE /api/v1/workspaces/{workspace_id}/niches/{niche_id}` → delete (204)

## Error format

All errors return:

```json
{
  "error": {
    "code": "INVALID_TOKEN",
    "message": "Invalid or expired token",
    "details": {}
  }
}
```

## Planned endpoints (later phases)

Discovery, research, content, storyboard, generation, render, rights, quality, approval, social, publishing, engagement, analytics, costs — to be added phase by phase per the master roadmap.
