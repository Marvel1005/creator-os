# CreatorOS — Deployment

## Target

- Local Windows PC with Docker Desktop.
- Backend: FastAPI in Docker; frontend: Next.js in Docker; PostgreSQL + Redis in Docker.

## Quick start

```bash
cp .env.example .env
docker compose up -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose up -d api web
```

Frontend: http://localhost:3000 · API: http://localhost:8000 · Docs: http://localhost:8000/docs

## Ollama

Runs natively on Windows; containers use `host.docker.internal` (OLLAMA_BASE_URL).

## Notes

- Local storage mounted at `./storage`.
- n8n optional via compose profile (not yet added — planned).
