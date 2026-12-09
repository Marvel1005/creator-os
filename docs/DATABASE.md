# CreatorOS — Database Design

## Engine

PostgreSQL 16 via SQLAlchemy 2.0 + Alembic migrations.

Phase 1 tables:

- `users`: id (UUID/36), email (unique), hashed_password, is_active, timestamps.
- `workspaces`: id, name, description, owner_id FK → users.id, timestamps; unique (owner_id, name).
- `niches`: id, workspace_id FK → workspaces.id, name, description, config (JSONB on PG / JSON on SQLite), is_active, timestamps.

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
