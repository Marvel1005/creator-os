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

## Conventions

- UUID primary keys.
- UTC timestamps (timezone-aware).
- Foreign keys + indexes on frequently queried fields.
- JSONB for flexible metadata (JSONB on PostgreSQL, JSON on other dialects).
- Alembic migrations in `apps/api/alembic/versions/`.

## ER overview (Phase 1)

```
users 1───n workspaces 1───n niches
```

Full ER diagram to be added as agents/jobs modules land (Phase 2+).
