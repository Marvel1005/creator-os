# CreatorOS — Phase 4 Report: Content Studio & Script Intelligence

## Objective

Evolve CreatorOS from **Research -> Idea generation** into **Research -> Content strategy -> Hooks -> Research-grounded structured script -> Section-level editing & regeneration -> Storyboard -> Platform metadata -> Immutable versioning**, working across both **Lite Mode** (SQLite WAL + local in-process runner) and **Full Mode** (PostgreSQL + Redis + Celery).

## Architecture Decisions

1. **Reuse Phase 2/2.5/3 Infrastructure**: All Content Studio LLM calls go through `AgentRun` + `llm_service.generate()`, inheriting budget gates, daily free-tier quotas, free-only fallback chains, bounded retries, secret redaction, and `provider_usage` persistence.
2. **Deterministic Grounding & Metrics**: Python-side `evaluate_script_grounding()` strips hallucinated `claim_id`/`source_id` references, computes word count and speaking duration (~145 wpm) deterministically, flags factual/numeric sections lacking supported claims (`needs_review=True`), and computes `youtube_long` chapters from cumulative section durations (`compute_chapters_from_sections()`).
3. **Concurrent-Safe Immutable Versioning**: `Script` holds an optimistic `revision` counter (`409 VERSION_CONFLICT` on stale edits) while `ScriptVersion` enforces `UniqueConstraint("script_id", "version_number")` with IntegrityError retry handling; restoration always creates a new version without deleting history.
4. **SQLite Lite Mode Initialization**: `init_sqlite_db()` creates tables cleanly via `Base.metadata.create_all` on SQLite startup (preserving untouched `0001_initial.py` for PostgreSQL `alembic upgrade head`).

## Database Models & Migration (`0006_content_studio.py`)

- `content_strategies` (`ContentStrategy`)
- `scripts` (`Script`)
- `script_versions` (`ScriptVersion`)
- `storyboard_scenes` (`StoryboardScene`)
- `content_metadata` (`ContentMetadata`)

## API Endpoints (`/api/v1/studio`)

- `GET /studio/platforms`, `GET /studio/researched-topics`, `GET /studio/research/{report_id}`
- `POST /studio/strategies`, `GET /studio/strategies/{id}`, `POST /studio/strategies/{id}/regenerate`
- `POST /studio/strategies/{id}/hooks`, `POST /studio/strategies/{id}/hooks/regenerate`, `POST /studio/strategies/{id}/hooks/select`
- `POST /studio/scripts`, `GET /studio/scripts`, `GET /studio/scripts/{id}`, `POST /studio/scripts/{id}/retry`
- `PATCH /studio/scripts/{id}`, `PATCH /studio/scripts/{id}/sections/{section_id}`, `POST /studio/scripts/{id}/sections/{section_id}/regenerate`
- `POST /studio/scripts/{id}/storyboard`, `PUT /studio/scripts/{id}/storyboard/reorder`, `PATCH /studio/scripts/{id}/storyboard/{scene_id}`, `POST /studio/scripts/{id}/storyboard/{scene_id}/regenerate`
- `POST /studio/scripts/{id}/metadata`, `PATCH /studio/scripts/{id}/metadata`
- `POST /studio/scripts/{id}/versions`, `GET /studio/scripts/{id}/versions`, `GET /studio/scripts/{id}/versions/compare`, `GET /studio/scripts/{id}/versions/{version_number}`, `POST /studio/scripts/{id}/versions/{version_number}/restore`

## Frontend Routes & Components

- `/ai/studio` ([page.tsx](file:///d:/creator-os/apps/web/app/ai/studio/page.tsx)) + [page.tsx](file:///d:/creator-os/apps/web/app/page.tsx) home link + typed API models in [api.ts](file:///d:/creator-os/apps/web/lib/api.ts)
- Components under `apps/web/components/studio/`: `ResearchInspector.tsx`, `ScriptEditor.tsx`, `StoryboardEditor.tsx`, `MetadataEditor.tsx`, `VersionHistoryPanel.tsx`

## Verification Evidence

- **Backend & PostgreSQL `pytest -v`** (`REQUIRE_PG_TESTS=1` against live Docker PostgreSQL): **109 passed, 0 failed, 0 skipped**.
- **PostgreSQL migrations**: `alembic upgrade head` migrated both `creatoros` and `creatoros_test` cleanly to `0006 (head)`.
- **Offline Alembic DDL**: `alembic upgrade head --sql` exited `0` (`0001` -> `0006`).
- **Docker Compose validation**: `docker compose config --quiet` and `docker compose -f docker-compose.lite.yml config --quiet` both exited `0`.
- **Frontend**: `npm run typecheck` (`tsc --noEmit`) and `npx next build --webpack` exited `0`, building `/`, `/_not-found`, `/ai/discovery`, `/ai/playground`, `/ai/settings`, and `/ai/studio`.

## Remaining Limitations / Scope Boundaries

- No live paid or external LLM API calls (Groq/Gemini/OpenRouter) or live Ollama runs were executed in tests; all AI generation tests used deterministic `MockLLMProvider`.
- Full Mode Celery worker execution was verified at the task function (`studio_script_task`) and dispatcher level; live multi-container Celery worker execution of `creatoros.studio_script` was not triggered against a rebuilt worker container.
- Media generation, TTS, FFmpeg rendering, copyright registry, OAuth/publishing, and analytics remain excluded per Phase 4 scope.
