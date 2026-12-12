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
