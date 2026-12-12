# CreatorOS — Phase 3 Report

## Objective

Implement the **Discovery & Research** subsystem (Phase 3): niche topic discovery,
source-backed research reports with claim extraction and explainable scoring,
zero-cost Wikipedia search adapter, background execution support (both local
lite mode and Celery), and frontend `/ai/discovery` workspace UI.

## What Was Built & Fixed

### 1. Database & Models (`0005_discovery_research.py`)
- Resolved migration conflict (`0004_lightweight_durability.py` vs `0004_discovery_research.py`) and removed duplicate `0005_lease_expires_at.py`.
- Consolidated Phase 3 schema into `0005_discovery_research.py` (`down_revision = "0004"`):
  - `discovered_topics`
  - `research_reports` (including `lease_expires_at` for crash recovery)
  - `research_sources` (cascade delete on report)
  - `research_claims` (cascade delete on report)
- Updated `workspace_service.delete_workspace` to clean up Phase 3 reports, sources, claims, and topics before deleting niches/workspaces.

### 2. Research Providers & Normalizer
- `app/ai/research/providers/base.py`: `BaseResearchProvider`, capabilities, availability.
- `app/ai/research/providers/wikipedia.py`: zero-cost MediaWiki Action API provider, single shared `httpx.Client` per search, `research_timeout_seconds`, and per-page extract fallback to search snippets.
- `app/ai/research/providers/external.py`: optional credential-gated external search adapter with sanitized error reporting.
- `app/ai/research/providers/mock.py` & `factory.py`: deterministic test adapter and configurable factory.
- `app/ai/research/utils/source_normalizer.py`: excerpt trimming and case-insensitive URL deduplication.

### 3. LangGraph Research Workflow & Services
- `app/ai/research/graphs/research_graph.py`:
  `validate_input -> retrieve_sources -> normalize_sources -> extract_claims -> match_claims -> identify_issues -> calculate_scores -> build_report -> persist`
  - Strips markdown code fences from claim extraction JSON and reports actual source provider coverage limitations.
- `app/ai/research/services/discovery_service.py`: LLM topic discovery with prompt-injection `<user_data>` delimiters, fence stripping, `llm_service.check_budget` gate, and workspace ownership checks.
- `app/ai/research/services/research_service.py`: separated `research_provider` (search) from `provider` (LLM), enforced `llm_service.check_budget`, added `lease_expires_at` expiry recovery, and fixed `mark_failed_run`.

### 4. API Routes & Task Dispatching
- `app/api/v1/routes/discovery.py`:
  - `POST /api/v1/discovery/topics`, `GET /api/v1/discovery/topics`, `GET /api/v1/discovery/topics/{topic_id}`
  - `PATCH /api/v1/discovery/topics/{topic_id}/status` (strict `saved|researched|approved|rejected` validation via query param or JSON body)
  - `POST /api/v1/discovery/research`, `GET /api/v1/discovery/research`, `GET /api/v1/discovery/research/{report_id}`, `POST /api/v1/discovery/research/{report_id}/retry`
- `app/workers/dispatcher.py` & `tasks.py`: supports both `TASK_BACKEND=local` (bounded thread pool) and `TASK_BACKEND=celery` (`creatoros.research_topic`).

### 5. Frontend (`/ai/discovery`)
- Fixed `apps/web/app/ai/discovery/page.tsx`: moved discovery trigger from auto-firing `useQuery` to explicit `useMutation`, wired persisted topics listing (`GET /discovery/topics`), fixed status update mutation, and added **Run research** + live report polling/retry UI.
- Added `/ai/discovery` link to `apps/web/app/page.tsx` and typed research models in `apps/web/lib/api.ts`.

## Verification Evidence

- **Backend `pytest`**: `93 passed, 5 skipped` (the 5 PostgreSQL integration tests in `test_postgres_integration.py` and `test_postgres_discovery.py` skipped cleanly because Docker PostgreSQL on `localhost:5432` was offline).
- **Offline Alembic check**: `alembic upgrade head --sql` exited `0`, emitting DDL cleanly from `0001` through `0005`.
- **Frontend**: `npm run typecheck` exited `0`; `npx next build --webpack` exited `0`, building `/`, `/_not-found`, `/ai/discovery`, `/ai/playground`, and `/ai/settings`.

## Remaining Operational Items (Not Verified Here)

- **Docker PostgreSQL live migration**: Docker Desktop daemon was not running in this environment, so `alembic upgrade head` against a live PostgreSQL instance and the 5 skipped PostgreSQL integration tests were not run live.
- **Live Ollama verification**: Ollama service (`http://127.0.0.1:11434`) was offline during verification.
