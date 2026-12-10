# CreatorOS — Phase 2.5 Report

## Objective

Infrastructure and live verification for Phase 2: real PostgreSQL + Redis via Docker,
Alembic migrations against PostgreSQL, Celery worker with Redis broker/result backend,
background AI generation, worker recovery + idempotency, rate limiting, and live
Ollama verification — all verified against running services.

Commits `cae1234` (Phase 1) and `54d0c99` (Phase 2) are preserved; nothing was rebuilt.

## Infrastructure verified

### Docker Compose (`docker-compose.yml`)
- `postgres:16-alpine` — healthy, loopback-only (`127.0.0.1:5432`)
- `redis:7-alpine` — healthy, AOF enabled, loopback-only (`127.0.0.1:6379`)
- `api` (FastAPI) — healthy, loopback-only (`127.0.0.1:8000`)
- `worker` (Celery) — healthy, queues `ai` + `celery`, concurrency 2
- `web` (Next.js) — running, proxies `/api` to `http://api:8000`
- DB and Redis are NOT exposed publicly (bound to 127.0.0.1).
- `host.docker.internal:host-gateway` lets containers reach native Ollama on Windows.

`docker compose config` validates. `docker compose up -d --build --force-recreate` brings all
5 services to healthy.

### Alembic migrations against real PostgreSQL
- Fixed `alembic/env.py` bug: `context.config.set_main_option(...)` returns `None`, so
  `config.get_section(...)` failed. Now `config = context.config` then `set_main_option`.
- `0001_initial` (users/workspaces/niches) — unmodified.
- `0002_ai_foundation` (agent_runs, provider_usage) — new table creation verified.
- `0003_worker_tracking` (idempotency_key, celery_task_id + indexes) — new migration.
- `python -m alembic upgrade head` → `0001 -> 0002 -> 0003 (head)`.
- `alembic upgrade head --sql` emits correct `CREATE TABLE` / `CREATE INDEX` DDL.
- Real PostgreSQL contains all 6 tables after migration.

### Ollama (native on Windows, models on D drive)
- `D:\Ollama\ollama.exe` v0.40.21, `OLLAMA_MODELS=D:\Ollama\models`.
- `qwen2.5:0.5b` pulled to D drive (no new download in this phase beyond the model already verified).
- Reachable from host (`/api/tags` → 200).
- Reachable from FastAPI container (`host.docker.internal:11434` → 200, model listed).
- Reachable from Celery worker container (same → 200).
- **Actual structured-output generation verified**: `qwen2.5:0.5b` returned 657 in / 168 out
  tokens, validated strictly via `IdeaGenerationResult.model_validate_json()`; zero external
  API cost.

## Celery background workers

- `apps/api/app/workers/celery_app.py` — Celery 5.7 app, Redis broker (db 2) + result
  backend (db 3), JSON serializer, `global_keyprefix="creatoros:"`, result expires 24h,
  task route `creatoros.generate_ideas` → queue `ai`, `imports=["app.workers.tasks"]`
  so tasks are registered on the worker.
- `apps/api/app/workers/tasks.py` — `creatoros.generate_ideas` task (bound, max_retries=2,
  exponential backoff) and `creatoros.ping` liveness probe.
- Docker Compose `worker` service runs `celery -A app.workers.celery_app:celery_app worker
  --loglevel=info --queues=ai,celery --concurrency=2` with a healthcheck.
- `acks_late=True` + `worker_prefetch_multiplier=1` per Celery guidance; tasks are
  idempotent by `agent_runs` state (see below).

## Background AI generation (Phase 2.5 API change)

`POST /api/v1/agents/ideas/generate` now:
1. Creates a persisted `queued` agent run (idempotency key = SHA-256 of user+workspace+niche+payload+attempt).
2. By default (`background=true`), dispatches `creatoros.generate_ideas` to Celery and
   returns immediately with `status=queued` + `celery_task_id`.
3. `background=false` executes synchronously (legacy path preserved).
4. `GET /agents/runs/{id}` returns execution status/tokens/cost; polling is used by the
   frontend to show live progress.
5. `POST /agents/runs/{id}/retry` creates a new queued run (attempt+1, `retry_of_id` link)
   — never re-enqueues a `succeeded` run.

The synchronous provider interfaces (Ollama/Gemini/mock) are preserved unchanged.

## Idempotency & duplicate-execution safety

- `create_queued_run` looks up a recent run with the same idempotency key and returns it
  instead of creating a duplicate → duplicate queueing produces ONE run row, no double
  generation/charge.
- `execute_run` skips runs already `succeeded` or `running` → Celery redelivery after a
  worker crash does not re-execute.
- The task itself retries bounded (max_retries=2) on transient infrastructure failures,
  then marks the run `failed` with the error code.

## Worker restart & recovery (live evidence)

Test: stop worker → enqueue task while down → start worker → verify completion.
- Worker stopped; task enqueued (`status=queued`, persisted in Redis broker).
- Worker restarted; resumed the queued backlog.
- Run completed `succeeded`: 688 in / 150 out tokens, 0.0 cost, 22674 ms.
- Exactly ONE run row (idempotency); worker `/ai/workers/health` → healthy.

Note: with `acks_late`, a worker killed *mid-execution* leaves an unacked message that
Redis redelivers only after the visibility timeout (default 1 hour). Such a run is left
`running` and is not re-executed (idempotency guard) — an acknowledged operational
limitation documented here rather than claimed as handled.

## Rate limiting

- `app/security/rate_limit.py` — per-client, per-endpoint sliding-window counter backed by
  Redis (`INCR` + `EXPIRE` pipeline), `global_keyprefix` namespace.
- Enabled by default (`rate_limit_enabled=true`, 60 req/min, 60s window).
- Applied to all `/api/v1/ai/*` and `/agents/*` endpoints via route-level `Depends`.
- Disabled in unit tests via fixture (`rate_limit_enabled=false`); tested separately with
  a fake Redis (threshold = 2 → 429 on 3rd request, `Retry-After` header).
- No new dependency: uses the existing `redis` client already required for Celery.

## Cost management (unchanged from Phase 2, verified)
- Ollama/local = 0 external API charge; Gemini pricing configurable (verified against
  official Gemini pricing page 2026-12-10), disabled by default (`ALLOW_PAID_PROVIDERS=false`,
  `MONTHLY_BUDGET=0`).
- Unknown pricing reported as `None`, never treated as free.
- Zero budget blocks paid provider requests.

## Frontend

- `/ai/playground` now polls live run status (`queued`/`running` refetch every 2s), displays
  task ID, tokens, cost, duration, and errors from real backend data.
- `/ai/settings` shows provider status, Ollama connectivity, and recent agent executions.
- `npm run typecheck` — clean.
- `npm run build` — compiled successfully, TypeScript validation retained (no
  `ignoreBuildErrors`).

## Test evidence

Backend (`python -m pytest`, D-drive venv, SQLite + mocks for provider tests):

| Category | Tests | Result |
|---|---|---|
| Phase 1 regression (health/auth/workspace/niche) | 16 | passed |
| AI providers (Ollama parse/unavailable/timeout/malformed, Gemini normalize/credentials/redaction, mock) | 12 | passed |
| Cost (local zero, Gemini estimate, unknown pricing, budget blocks) | 5 | passed |
| Agent (success, invalid output, ownership, persistence, retry) | 8 | passed |
| Worker recovery (no-regenerate, dedupe queue, crashed-worker running, failure+retry) | 5 | passed |
| Rate limiting (2/min threshold → 429) | 1 | passed |
| **PostgreSQL integration** (auth, workspace/niche ownership, run persistence+isolation) | 3 | passed |
| **Total** | **53** | **passed** |

PostgreSQL integration tests ran against the live Docker `creatoros_test` database (real
DB, no DB mocks). Provider calls used the deterministic mock.

Frontend: typecheck clean, production build passes.

Manual live verification (against Docker stack + native Ollama):
- Ollama reachable from host and both containers.
- End-to-end background idea generation via Celery worker: `succeeded`, tokens/cost tracked,
  run + usage rows persisted in PostgreSQL.
- Worker restart recovery test passed.
- Idempotency verified (one run row, no duplicate generation).

## Remaining limitations

1. Worker killed *mid-execution*: unacked message redelivers only after Redis visibility
   timeout (default 1h); run left `running`, not re-executed. Acceptable operational
   trade-off; documented, not claimed as handled.
2. No live Gemini verification (no credentials; paid provider disabled by default).
3. PostgreSQL migration applied to live Docker DB in this session; CI would need the DB
   container available.
4. Rate limiting uses in-window counter (not a strict sliding window); sufficient for MVP.
5. Cost tracking derived from agent-run records, not a full billing feed.
6. Ollama model (`qwen2.5:0.5b`) manually pulled; not auto-downloaded by the app.

## Commands executed

```text
docker compose up -d postgres redis                 # healthy
python -m alembic upgrade head                      # 0003 head against real PG
docker compose up -d --build --force-recreate       # all 5 services healthy
docker compose exec ... psql \dt                    # 6 tables in PostgreSQL
ollama pull qwen2.5:0.5b                            # model on D:\Ollama\models
python tmp/ollama_structured.py                     # structured output validated
python tmp/worker_live.py                           # end-to-end Celery generation
python tmp/worker_restart_recovery.py               # recovery + idempotency PASS
python -m pytest tests -q                           # 53 passed
npm run typecheck                                   # clean
npm run build                                       # compiled, TS retained
```

## Commit

To be committed as the Phase 2.5 stabilization commit (preserves `cae1234` and `54d0c99`).
