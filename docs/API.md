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

## Phase 2 implemented endpoints

### AI (Bearer required)

- `GET /api/v1/ai/providers` → provider status/capabilities/models (no secrets)
- `GET /api/v1/ai/ollama/status` → connectivity and installed models
- `GET /api/v1/ai/usage/summary` → current month spend, budget, daily run count, and active `task_backend`
- `GET /api/v1/ai/workers/health` → local in-process runner or Celery worker status

### Agents (Bearer required)

- `POST /api/v1/agents/ideas/generate` → structured idea generation (`background=true` default, or `background=false` synchronous)
- `GET /api/v1/agents/runs` → authorized agent runs (optional `workspace_id`, `limit`, `offset`)
- `GET /api/v1/agents/runs/{id}` → execution details
- `POST /api/v1/agents/runs/{id}/retry` → bounded retry of a failed run

## Phase 3 implemented endpoints

### Discovery & Research (Bearer required)

- `POST /api/v1/discovery/topics` → discover and persist niche topic opportunities
- `GET /api/v1/discovery/topics` → list authorized topics (optional `niche_id`, `research_status`, `topic_status`)
- `GET /api/v1/discovery/topics/{topic_id}` → get single topic
- `PATCH /api/v1/discovery/topics/{topic_id}/status` → update topic status (`saved|researched|approved|rejected` via query or JSON body)
- `POST /api/v1/discovery/research` → queue or run topic research (`background=true` default)
- `GET /api/v1/discovery/research` → list authorized research reports
- `GET /api/v1/discovery/research/{report_id}` → get report with persisted sources & claims
- `POST /api/v1/discovery/research/{report_id}/retry` → bounded retry of a failed report

AI errors use the same envelope with codes such as `PROVIDER_UNAVAILABLE`,
`PROVIDER_TIMEOUT`, `PROVIDER_RATE_LIMITED`, `STRUCTURED_OUTPUT_ERROR`, and `BUDGET_EXCEEDED`.

## Phase 4 implemented endpoints

### Content Studio (Bearer required)

- `GET /api/v1/studio/platforms` → platform format rules (`youtube_long`, `youtube_shorts`, `instagram_reels`) & duration presets
- `GET /api/v1/studio/researched-topics` → list authorized topics with succeeded research summaries
- `GET /api/v1/studio/research/{report_id}` → inspect research report, supported/flagged claims, and sources
- `POST /api/v1/studio/strategies` → generate content strategy
- `GET /api/v1/studio/strategies/{strategy_id}` → get strategy
- `POST /api/v1/studio/strategies/{strategy_id}/regenerate` → regenerate strategy
- `POST /api/v1/studio/strategies/{strategy_id}/hooks` → generate alternative hooks
- `POST /api/v1/studio/strategies/{strategy_id}/hooks/regenerate` → regenerate a single hook
- `POST /api/v1/studio/strategies/{strategy_id}/hooks/select` → select hook
- `POST /api/v1/studio/scripts` → create & generate structured script (`background=true|false`)
- `GET /api/v1/studio/scripts` → list authorized scripts
- `GET /api/v1/studio/scripts/{script_id}` → get script detail, quality metadata, storyboard scenes, and metadata
- `POST /api/v1/studio/scripts/{script_id}/retry` → retry failed script generation
- `PATCH /api/v1/studio/scripts/{script_id}` → update title/config/sections/order (supports `expected_revision`)
- `PATCH /api/v1/studio/scripts/{script_id}/sections/{section_id}` → edit one section manually
- `POST /api/v1/studio/scripts/{script_id}/sections/{section_id}/regenerate` → targeted section action (`regenerate|change_tone|shorten|expand|improve_transition|rewrite_cta`)
- `POST /api/v1/studio/scripts/{script_id}/storyboard` → generate deterministic storyboard scenes
- `PUT /api/v1/studio/scripts/{script_id}/storyboard/reorder` → reorder storyboard scenes
- `PATCH /api/v1/studio/scripts/{script_id}/storyboard/{scene_id}` → edit one storyboard scene
- `POST /api/v1/studio/scripts/{script_id}/storyboard/{scene_id}/regenerate` → regenerate one scene
- `POST /api/v1/studio/scripts/{script_id}/metadata` → generate platform metadata & derived chapters
- `PATCH /api/v1/studio/scripts/{script_id}/metadata` → edit platform metadata
- `POST /api/v1/studio/scripts/{script_id}/versions` → save immutable version snapshot
- `GET /api/v1/studio/scripts/{script_id}/versions` → list versions
- `GET /api/v1/studio/scripts/{script_id}/versions/compare` → diff two versions section-by-section
- `GET /api/v1/studio/scripts/{script_id}/versions/{version_number}` → get version
- `POST /api/v1/studio/scripts/{script_id}/versions/{version_number}/restore` → restore version as a new draft version

## Phase 5 implemented endpoints

### Media (Bearer required)

- `GET /api/v1/media/providers` → media provider status/capabilities (no secrets)
- `POST /api/v1/media/scripts/{script_id}/voiceover` → generate TTS narration for a section
- `POST /api/v1/media/scripts/{script_id}/scenes/{scene_id}/image` → generate AI image for a storyboard scene
- `GET /api/v1/media/scripts/{script_id}/stock/search` → search stock media by keyword
- `POST /api/v1/media/scripts/{script_id}/stock/download` → download an explicitly authorized stock asset
- `GET /api/v1/media/scripts/{script_id}/assets` → list media assets (filter by type/section/scene)
- `GET /api/v1/media/assets/{asset_id}` → asset detail incl. provenance & license
- `POST /api/v1/media/assets/{asset_id}/regenerate` → regenerate a single asset (new row/file)
- `DELETE /api/v1/media/assets/{asset_id}` → delete asset file + row
- `POST /api/v1/media/scripts/{script_id}/generate` → background: generate all missing media

## Phase 6 implemented endpoints

### Video Production (Bearer required)

- `GET /api/v1/video/presets` → export presets (9:16, 16:9, 1:1) with resolution/FPS/bitrate
- `GET /api/v1/video/scripts/{script_id}/timeline` → timeline preview with asset readiness & missing-asset warnings
- `POST /api/v1/video/scripts/{script_id}/render` → create (idempotent) or run a video render job (`background` query)
- `GET /api/v1/video/scripts/{script_id}/renders` → list render jobs for a script
- `GET /api/v1/video/renders/{render_id}` → render job detail & progress
- `GET /api/v1/video/renders/{render_id}/file` → stream/download the rendered MP4
- `POST /api/v1/video/renders/{render_id}/cancel` → cancel a queued/running render
- `POST /api/v1/video/renders/{render_id}/retry` → retry a failed/cancelled render (bounded attempts)
- `DELETE /api/v1/video/renders/{render_id}` → delete render job + MP4 file

### Video QA (Bearer required)

- `GET /api/v1/video/renders/{render_id}/qa` → latest QA report for a render
- `POST /api/v1/video/renders/{render_id}/qa` → run QA checks and persist report
- `POST /api/v1/video/renders/{render_id}/qa/recheck` → re-run QA checks (fresh report)

### Video Approval Centre (Bearer required)

- `POST /api/v1/video/renders/{render_id}/approval` → create a pending approval for a render (submits to human review)
- `GET /api/v1/video/renders/{render_id}/approval` → latest approval for a render
- `GET /api/v1/video/approvals` → dashboard listing of approvals across owned workspaces (filter by `decision`)
- `GET /api/v1/video/approvals/{approval_id}` → approval detail with ownership check
- `POST /api/v1/video/approvals/{approval_id}/decide?decision=approved|rejected|changes_requested&comments=...` → decide on a pending approval (approve/reject/request changes); blocked when QA is FAIL
- `POST /api/v1/video/approvals/{approval_id}/resubmit?new_render_id=...` → resubmit a rejected/changes_requested approval for a new render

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
