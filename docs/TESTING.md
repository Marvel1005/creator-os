# CreatorOS — Testing

## Backend

```bash
cd apps/api
python -m pytest
```

Current coverage (109 tests collected; **109 passed** against live Docker PostgreSQL with `REQUIRE_PG_TESTS=1`, or **103 passed, 6 skipped** when PostgreSQL is offline):

- Phase 1: health, auth, workspace/niche CRUD + ownership/IDOR & cascade deletion.
- AI provider tests: Ollama, Gemini (paid + free tier), Groq/OpenRouter/Cerebras OpenAI-compatible adapters, key redaction, mock.
- Agent & worker recovery tests: idea generation, markdown fence stripping, context-preserving correction, token accumulation, free fallback chain, daily quota guard, expired lease recovery, rate limiting.
- Cost tests: local zero cost, configurable pricing, unknown pricing, budget gates, current-month workspace-scoped `monthly_spend()`.
- Phase 3 discovery & research tests: Wikipedia/external/mock providers, source normalization/dedup, topic discovery, research report execution/retry, ownership isolation, API validation.
- Phase 4 Content Studio tests: strategy/hooks/script generation, research grounding & unsupported claim warnings, section-level edit & targeted regeneration, storyboard & metadata generation, immutable versioning/compare/restore, optimistic revision conflicts, concurrent SQLite WAL version saves, Lite Mode dispatch & restart persistence, Celery `studio_script_task`, and workspace ownership isolation.
- PostgreSQL integration tests (`test_postgres_integration.py`, `test_postgres_discovery.py`, `test_postgres_studio.py`): skip cleanly unless PostgreSQL is reachable on `localhost:5432` (or set `REQUIRE_PG_TESTS=1`).

Run with the D-drive venv:

```bash
& "D:\creator-os\.venv\Scripts\python.exe" -m pytest tests -q
```

## Frontend

```bash
cd apps/web
npm run typecheck
npm run build
```

## Notes

- Mock providers allowed only for tests, clearly labelled (Phase 5+).
- No test changes to make broken code pass; tests written against the contract.
