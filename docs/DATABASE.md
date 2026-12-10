# CreatorOS — Database Design

## Engine

PostgreSQL 16 via SQLAlchemy 2.0 + Alembic migrations.

Phase 1 tables:

- `users`: id (UUID/36), email (unique), hashed_password, is_active, timestamps.
- `workspaces`: id, name, description, owner_id FK → users.id, timestamps; unique (owner_id, name).
- `niches`: id, workspace_id FK → workspaces.id, name, description, config (JSONB on PG / JSON on SQLite), is_active, timestamps.

Phase 2 tables (migration `0002`):

- `agent_runs`: workspace_id/niche_id FKs, agent_name, provider, model, status,
  input_payload/output_payload (JSONB), error fields, token counts, estimated/actual
  cost, duration, timestamps, attempt, retry_of_id.
- `provider_usage`: provider, model, request_id, agent_run_id FK, token counts,
  estimated/actual cost, duration, status, timestamp.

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
