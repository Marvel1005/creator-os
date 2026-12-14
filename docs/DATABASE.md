# CreatorOS — Database Design

## Engine

PostgreSQL 16 via SQLAlchemy 2.0 + Alembic migrations.

Phase 1 tables:

- `users`: id (UUID/36), email (unique), hashed_password, is_active, timestamps.
- `workspaces`: id, name, description, owner_id FK → users.id, timestamps; unique (owner_id, name).
- `niches`: id, workspace_id FK → workspaces.id, name, description, config (JSONB on PG / JSON on SQLite), is_active, timestamps.

Phase 2 tables (migration `0002`, extended in `0003` & `0004`):

- `agent_runs`: workspace_id/niche_id FKs, agent_name, provider, model, status,
  input_payload/output_payload (JSONB), error fields, token counts, estimated/actual
  cost, duration, timestamps, attempt, retry_of_id, `idempotency_key`, `celery_task_id`, `lease_expires_at`.
- `provider_usage`: provider, model, request_id, agent_run_id FK, token counts,
  estimated/actual cost, duration, status, timestamp.

Phase 3 tables (migration `0005`):

- `discovered_topics`: workspace_id/niche_id FKs, title, description, content_angle,
  suggested_format, target_audience, potential_hook, why_relevant, `research_status`,
  `topic_status`, `opportunity_score`, `score_factors`, `source_keywords`, `input_payload`,
  `idempotency_key`, timestamps.
- `research_reports`: workspace_id/niche_id/topic_id FKs, provider, model,
  research_question, topic_overview, key_findings, knowledge_gaps,
  conflicting_information, research_confidence, coverage_limitation, payloads, status,
  tokens/cost, `attempt`, `retry_of_id`, `idempotency_key`, `celery_task_id`, `lease_expires_at`.
- `research_sources`: workspace_id/research_report_id FKs (cascade delete), url, title,
  publisher, published_at, retrieved_at, retrieved_from, access_status, content_excerpt, source_metadata.
- `research_claims`: workspace_id/research_report_id FKs (cascade delete), claim_text,
  claim_type, confidence, source_summary, evidence_excerpt, verification_note, claim_metadata.

Phase 4 tables (migration `0006`):

- `content_strategies`: workspace/niche/topic/research_report FKs, platform, format, audience, duration, tone, language, objective, strategy fields, `hooks_payload`, `selected_hook`, run/status fields.
- `scripts`: workspace/niche/topic/research_report/strategy FKs, title, platform, format, `current_version_number`, `revision` (optimistic concurrency lock), `latest_edit_source`, `active_sections` (JSONB/JSON), `quality_metadata`, `source_warnings`, `chosen_hook`, run/lease fields.
- `script_versions`: workspace/script FKs (cascade delete), `version_number` with `UniqueConstraint("script_id", "version_number")`, title, sections, `quality_metadata`, `change_summary`, `edit_source`, `restored_from_version`, `changed_section_ids`.
- `storyboard_scenes`: workspace/script FKs (cascade delete), `scene_number`, `section_id`, visual/shot/camera/transition/duration fields, `stock_keywords`, `image_prompt`, `edit_source`.
- `content_metadata`: workspace/script FKs (cascade delete), platform, `title_options`, description, captions, chapters, hashtags, keywords, `cta_text`, `pinned_comment`, `edit_source`.

## Phase 5 tables (migration `0007`):

- `media_assets`: workspace/script FKs (cascade delete), optional `section_id`/`scene_id`, `asset_type` (tts|image|stock), provider/model, filesystem `storage_path`/`storage_url`, mime type, size/dimensions/duration, cost, `generation_settings`, status, error fields, source URL/creator/license/provenance, `idempotency_key`, `celery_task_id`, timestamps.

## Phase 6 tables (migration `0008`):

- `video_renders`: workspace/script FKs (cascade delete on script), `status` (queued|running|succeeded|failed|cancelled), `progress` (0–100), export `preset`/`width`/`height`/`fps`/`bitrate`, filesystem `output_path`/`output_url`, mime type, size/duration, `settings` JSON snapshot, error fields, `idempotency_key`, `celery_task_id`, `attempt`/`retry_of_id`/`lease_expires_at` for retry recovery, `render_duration_ms`, `agent_run_id`, started/completed/created/updated timestamps.

## Phase 7 tables (migration `0009`):

- `video_qa_reports`: workspace/render/script FKs (cascade delete), `overall_status` (pass|warning|fail), `checks` JSON (per-check results), `report` JSON (full aggregated report), `checked_by`, created_at timestamps.

## Phase 8 tables (migration `0010`):

- `video_approvals`: workspace/render/script FKs (cascade delete), `decision`
  (pending|approved|rejected|changes_requested), `reviewer_id`/`reviewer_name`,
  `comments`, `decision_at`, `bound_render_id`, `bound_script_revision`,
  `bound_script_version` (to invalidate on new render/content change),
  created_at/updated_at timestamps.

## Conventions

- UUID primary keys.
- UTC timestamps (timezone-aware).
- Foreign keys + indexes on frequently queried fields.
- JSONB for flexible metadata (JSONB on PostgreSQL, JSON on other dialects).
- Alembic migrations in `apps/api/alembic/versions/` (`0001`–`0008`) remain the source of truth for PostgreSQL Full Mode.

## Lite Mode (SQLite WAL) Upgrade Strategy

- Lite Mode configures SQLite with `PRAGMA journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, and `foreign_keys=ON`.
- Existing migration `0001_initial.py` contains an un-batched `create_unique_constraint` that SQLite cannot execute directly (and applied migrations are never modified).
- On startup, `init_sqlite_db()` calls `Base.metadata.create_all()` (creating any new tables) and then executes `run_sqlite_migrations()` (`apps/api/app/sqlite_migrations.py`), an idempotent, versioned migration runner backed by `lite_schema_migrations` and `PRAGMA user_version` (`1`–`5`) that safely adds missing columns and indexes to persistent older SQLite databases without data loss.
- `alembic/env.py` also sets `render_as_batch=True` for SQLite dialects so future migrations (`0007+`) written with `batch_alter_table` can execute directly on SQLite.

## ER overview (Phase 1)

```
users 1───n workspaces 1───n niches
```

Full ER diagram to be added as agents/jobs modules land (Phase 2+).
