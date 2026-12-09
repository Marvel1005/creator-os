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

## Architectural rules (Phase 1)

1. Business logic lives in services, not route handlers.
2. All external providers behind provider interfaces (planned Phase 5+).
3. Long-running work in background jobs (planned Phase 2+ with Celery).
4. Errors use structured APIError shape: `{"error": {"code": ..., "message": ..., "details": ...}}`.
5. Secrets via environment variables; never in source control.

## Phase 1 deviation (accepted)

- Database for tests: SQLite in-memory (via dependency override); production default is PostgreSQL.
- Auth: JWT via OAuth2 password flow (Bearer).
