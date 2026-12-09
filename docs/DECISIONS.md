# CreatorOS — Engineering Decisions

## Decisions

1. **Project root**: `D:/creator-os/` — chosen because the directory already existed (empty) and clearly matches the product name.
2. **Architecture**: modular monolith (backend + web + future workers) — per master prompt, no microservices/Kafka/K8s for MVP.
3. **Database**: PostgreSQL via SQLAlchemy 2.0 + Alembic; JSONB via `JSON().with_variant(JSONB(), "postgresql")` for dialect portability.
4. **Test database**: SQLite in-memory via FastAPI dependency override; production default PostgreSQL.
5. **Auth (Phase 1)**: JWT (HS256) via OAuth2 password flow with `HTTPBearer`; bcrypt password hashing.
6. **API errors**: structured `APIError` with `{error: {code, message, details}}`.
7. **Frontend stack**: Next.js 16, React 19, TypeScript, Tailwind v4 (via `@tailwindcss/postcss`).
8. **Docker**: compose with postgres:16, redis:7, api, web; Ollama runs natively (host.docker.internal).

## Deferred decisions

- Celery/Redis usage details (Phase 2).
- Provider adapters (Phase 5).
- Media delivery for Instagram (Phase 9).
