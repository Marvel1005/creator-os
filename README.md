# CreatorOS

**CreatorOS** is an AI-powered autonomous content operating system: an AI content
department that discovers opportunities, researches, scripts, generates media,
renders videos, checks rights and quality, gets human approval, then publishes.

## Current status

OS after Phase 8 — Human Approval Centre. The repository is under active
incremental development.

Implemented:

- FastAPI backend (`apps/api`) with health checks, JWT authentication, workspace
  and niche CRUD, structured API error handling.
- SQLAlchemy models + Alembic migrations for users, workspaces, niches,
  discovery/research, content studio, media, video renders, QA reports and
  approvals.
- Next.js frontend (`apps/web`) with discovery, studio, media, video and
  approval-centre pages.
- LLM provider abstraction (Ollama, Groq, OpenRouter, Cerebras, Gemini,
  mock) with structured outputs, retries, timeouts and cost tracking.
- Discovery & research (Wikipedia + optional external), claim extraction and
  scoring, research reports.
- Content Studio: strategy, hooks, scripts, storyboards, metadata, versions.
- Media generation: TTS (Edge-TTS, mock), images (Pollinations, mock),
  stock media (Pexels, mock), content-addressed filesystem storage.
- Video production: FFmpeg CLI rendering pipeline, 9:16/16:9/1:1 presets,
  SRT/ASS subtitles, background music, intro/outro cards.
- Copyright & QA: provenance/license tracking, claim verification against
  research, age-appropriateness, technical QA (black frames, silence,
  clipping, resolution, duration), PASS/WARNING/FAIL reports.
- Human Approval Centre: approve/reject/request-changes with reviewer audit,
  QA gate, resubmission, stale-approval invalidation.

## Quick start

```bash
# 1. Copy environment file
cp .env.example .env
# (edit .env with any provider keys you want to enable)

# 2. Start infrastructure
docker compose up -d postgres redis

# 3. Run database migrations
docker compose run --rm api alembic upgrade head

# 4. Start backend and frontend
docker compose up -d api web
```

Frontend: http://localhost:3000 · API: http://localhost:8000 · Docs: http://localhost:8000/docs

## Lite / zero-Docker mode

```bash
cp .env.lite.example apps/api/.env
cd apps/api
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload
cd ../web
npm install
npm run dev
```

Tables are initialized automatically on startup via `init_sqlite_db()`.

## Documentation

See `docs/` for the PRD, architecture, database, API, roadmap, decisions,
security, providers, deployment and testing docs.

## Honest limitations

- No real LLM provider keys are configured by default; `LLM_PROVIDER=ollama`
  with no Ollama running means LLM calls fail until a key/provider is set.
- No video/image/voice provider keys are configured by default; mock adapters
  are used unless `TTS_PROVIDER=edge_tts`, `IMAGE_PROVIDER=pollinations` or
  `STOCK_PROVIDER=pexels` (with `PEXELS_API_KEY`) are set.
- No social account (YouTube/Instagram) credentials are configured; publishing
  is not possible until connected.
- No external credentials exist in this repository. Secrets live in
  environment variables only (`.env`, never committed).
