# CreatorOS — Architecture

## Overview

Modular monolith: FastAPI backend + Next.js frontend + background workers (Celery/LangGraph planned).

```
Browser → Next.js dashboard (:3000) → FastAPI (:8000) → PostgreSQL/Redis
                                        ↳ Celery workers → LLM/Video/Image/Voice providers
                                        ↳ FFmpeg rendering
```

## Phase 1 structure

```
apps/api/app/
  main.py            FastAPI app, exception handlers, router registration
  config.py          pydantic-settings based configuration
  database.py        SQLAlchemy engine/session (get_db dependency)
  errors.py          APIError + handlers
  models/            SQLAlchemy ORM models (users, workspaces, niches)
  schemas/           Pydantic v2 schemas
  services/          business logic layer (auth, workspace, niche)
  api/v1/            routers (health, auth, workspaces, niches)
  auth/              security dependencies (JWT bearer)
  utils/jwt.py      token creation/validation

apps/web/            Next.js 16 + React 19 + Tailwind v4 dashboard shell
infra/               docker-compose.yml, Dockerfiles, env examples
docs/                product/engineering documentation
```

## Phase 2 additions

```
apps/api/app/ai/
  providers/   base + factory + ollama / gemini / mock adapters
  schemas/     normalized responses, idea request/result schemas
  graphs/      idea_generation_graph (validate → prompt → LLM → validate → correct → persist)
  services/    llm_service (budget + usage), agent_service (run lifecycle), usage_service
  prompts/     idea_generation.py (injection-resistant, delimited user data)
  utils/       retry.py, cost.py (configurable pricing registry)
app/repositories/agent_run_repository.py
app/api/v1/routes/{ai,agents}.py
apps/web/app/ai/{settings,playground}/page.tsx
```

## Phase 3 additions

```
apps/api/app/ai/research/
  providers/   base + factory + wikipedia / external / mock research adapters
  schemas/     ResearchQuery, SourceRetrieval, TopicDiscoveryRequest, ResearchRequest
  graphs/      research_graph (validate → retrieve → normalize → extract → match → issues → score → build → persist)
  services/    discovery_service (topic discovery), research_service (report lifecycle & recovery)
  utils/       source_normalizer.py (normalization + URL deduplication)
app/models/discovery.py
app/api/v1/routes/discovery.py
app/workers/dispatcher.py (local thread pool vs Celery routing for ideas & research)
apps/web/app/ai/discovery/page.tsx
```

The graph never writes to the database directly — persistence is an application
service callback. There is no LangGraph checkpointer: `agent_runs` and
`research_reports` are the single execution histories.

## Phase 4 additions

```
apps/api/app/ai/studio/
  platform_rules.py  platform formats & duration presets (YouTube Long/Shorts, Instagram Reels)
  schemas.py         strict Pydantic request/output schemas
  grounding.py       evidence formatting, claim/source validation, deterministic metrics/chapters
  prompts.py         injection-safe prompt builders + bounded correction prompt
  studio_service.py  strategy, hooks, scripts, targeted section regen, storyboards, metadata, versioning
app/models/studio.py
app/api/v1/routes/studio.py
apps/web/app/ai/studio/page.tsx
apps/web/components/studio/{ResearchInspector,ScriptEditor,StoryboardEditor,MetadataEditor,VersionHistoryPanel}.tsx
```

## Phase 5 additions

```
apps/api/app/ai/media/
  storage.py           filesystem storage, content-addressed dedup, safe cleanup
  media_service.py     requirements, voiceover, image, stock, asset CRUD, regeneration
  schemas.py           API request/result schemas
  providers/
    base.py            BaseMediaProvider, capabilities, availability
    tts/               base + mock (+ optional edge_tts)
    images/            base + mock
    stock/             base + mock (+ optional pexels)
    factory.py         get_media_provider(media_type, name, cfg)
app/models/media.py    MediaAsset table (workspace/script ownership, provenance)
alembic/versions/0007_media_assets.py
app/api/v1/routes/media.py   /api/v1/media/* routes
app/workers/dispatcher.py      dispatch_media_generation (local + Celery)
app/workers/tasks.py           media_generation_task
app/workers/celery_app.py      media queue route
apps/web/app/ai/media/page.tsx Media Studio UI
apps/web/lib/api.ts            media types
```

Every media generation job creates a persisted `AgentRun` (budget gates, usage/cost
accounting, stale-run recovery apply uniformly). Assets are immutable files on
configurable filesystem storage; regeneration creates a new row + file and never
overwrites. Providers are never silently substituted; mock adapters are
test-only and disabled in production.


## Phase 6 additions

```
apps/api/app/ai/video/
  renderer.py      FFmpeg CLI pipeline: timeline, xfade/cut transitions, motion
                   effects (zoom/pan/static), SRT/ASS subtitles, audio mixing,
                   background music, intro/outro cards, cancellable renders
  service.py       render jobs, idempotency, ownership, progress, cancel/retry,
                   delete, file storage, execute_render worker entrypoint
  schemas.py       CreateRenderRequest, VideoRenderItem, presets
app/models/video.py   VideoRender table (workspace/script ownership, output path,
                      progress, preset, error fields)
alembic/versions/0008_video_renders.py
app/api/v1/routes/video.py   /api/v1/video/* routes (presets, render, timeline,
                             renders list/get/cancel/retry/delete, file download)
app/workers/dispatcher.py   dispatch_video_render (local + Celery)
app/workers/tasks.py        video_render_task
app/workers/celery_app.py   video queue route
apps/web/app/ai/video/page.tsx Video Studio UI
apps/web/lib/api.ts           video types
apps/api/Dockerfile           installs ffmpeg + fonts-dejavu-core
```

Render jobs create a persisted `VideoRender` row; outputs are MP4 files on
configurable filesystem storage (never DB BLOBs). Rendering never re-invokes media
providers — it consumes existing local MediaAsset files. `ffmpeg`/`ffprobe` are
detected explicitly and never auto-downloaded. Mock renderers are used in tests;
real FFmpeg renders are verified against Edge-TTS audio + Pollinations images.


## Phase 7 additions

```
apps/api/app/ai/video/qa.py      QA engine: copyright & provenance checks,
                                  content verification (claims vs research),
                                  age-appropriateness, video technical QA
                                  (black frames, silence, clipping, resolution,
                                  aspect ratio, corruption), report generation
app/models/video.py              VideoQAReport table (per-render QA report,
                                  overall status, checks JSON, evidence)
alembic/versions/0009_video_qa_reports.py
app/api/v1/routes/video.py       /api/v1/video/renders/{id}/qa endpoints
                                  (get, run, recheck)
apps/web/app/ai/video/page.tsx   QA report section in Video Studio UI
apps/web/lib/api.ts               QA types (QACheckResult, QAReport)
```

QA runs automatically after every successful render and can be triggered on
demand or rechecked after corrections. Reports use PASS/WARNING/FAIL with
severity, evidence and suggested fixes. Unknown licences are never treated as
permission. Failed videos are never silently approved.


## Phase 8 additions

```
apps/api/app/ai/video/approval_service.py  Approval state machine
                                             (pending -> approved|rejected|
                                             changes_requested), QA gate,
                                             resubmission, invalidation on new
                                             render/content change
app/models/video.py                        VideoApproval table (workspace/
                                             render/script ownership, decision,
                                             reviewer, comments, bound
                                             render/script revision/version,
                                             timestamps)
alembic/versions/0010_video_approvals.py
app/api/v1/routes/video.py                 /api/v1/video/renders/{id}/approval
                                             endpoints (create, get, decide,
                                             resubmit) and
                                             /api/v1/video/approvals
                                             (dashboard listing, filters)
apps/web/app/ai/approval/page.tsx          Approval Centre UI: dashboard,
                                             per-asset approval cards with QA
                                             report, decide/resubmit actions,
                                             decision history
apps/web/lib/api.ts                        Approval types (ApprovalItem,
                                           ApprovalDecision)
```

The approval state machine is database-backed with atomic transitions:
pending -> approved | rejected | changes_requested. A new render or script
content change invalidates prior pending approvals for the same script.
Approval is blocked when QA status is FAIL; WARNING is allowed with explicit
review. All transitions enforce workspace ownership.

Every Content Studio LLM call executes via `AgentRun` + `llm_service.generate()` so budget
gates, daily free-tier limits, free-only fallback chains, and `provider_usage` records apply uniformly.

## Architectural rules (Phase 1)

1. Business logic lives in services, not route handlers.
2. All external providers behind provider interfaces (planned Phase 5+).
3. Long-running work in background jobs (planned Phase 2+ with Celery).
4. Errors use structured APIError shape: `{"error": {"code": ..., "message": ..., "details": ...}}`.
5. Secrets via environment variables; never in source control.

## Phase 1 deviation (accepted)

- Database for tests: SQLite in-memory (via dependency override); production default is PostgreSQL.
- Auth: JWT via OAuth2 password flow (Bearer).
