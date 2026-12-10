# CreatorOS

**CreatorOS** is an AI-powered autonomous content operating system: an AI content
department that discovers opportunities, researches, scripts, generates media,
renders videos, checks rights and quality, gets human approval, schedules and
publishes to YouTube and Instagram, then learns from analytics.

## Current status

OS after Phase 2 — AI foundation. The repository is under active incremental development.

Implemented in Phase 1:

- FastAPI backend (`apps/api`) with health checks, JWT authentication, workspace
  and niche CRUD, structured API error handling.
- SQLAlchemy models + Alembic migrations for users, workspaces and niches.
- Next.js frontend skeleton (`apps/web`) with a dark editorial dashboard shell.

Implemented in Phase 2:

- Provider-independent LLM interface with Ollama, optional Gemini and deterministic
  mock adapters; normalized responses, retries, timeouts and secret redaction.
- LangGraph `idea_generation_graph` with strict Pydantic output validation and one
  bounded correction attempt.
- Persisted `agent_runs` and `provider_usage` records (migration `0002`), workspace
  isolation, budget gates, and 6 AI/agent API endpoints.
- Frontend AI settings and playground pages using real backend data.

Not yet implemented (later phases):

- LLM provider integrations, discovery/research/script agents, media generation,
  rendering, rights/QA engines, approval centre, publishing, analytics.

## Quick start (Phase 1)

```bash
# 1. Copy environment file
cp .env.example .env

# 2. Start infrastructure
docker compose up -d postgres redis

# 3. Run database migrations
docker compose run --rm api alembic upgrade head

# 4. Start backend
docker compose up -d api

# 5. Start frontend
docker compose up -d web
```

Local development without Docker:

```bash
cd apps/api
python -m pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head
uvicorn app.main:app --reload

cd apps/web
npm install
npm run dev
```

## Documentation

See `docs/` for the PRD, architecture, database, API, roadmap, decisions, security,
providers, deployment and testing docs.

## Honest limitations

- No real LLM provider is configured yet; `LLM_PROVIDER=none`.
- No video/image/voice provider is configured yet; `VIDEO_PROVIDER=none`.
- No social account (YouTube/Instagram) credentials are configured; publishing is
  not possible until connected.
- No external credentials exist in this repository. Secrets live in environment
  variables only.
