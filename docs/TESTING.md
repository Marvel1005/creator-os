# CreatorOS — Testing

## Backend

```bash
cd apps/api
python -m pytest
```

Phase 2 coverage (45 tests total):

- Phase 1: health, auth, workspace/niche CRUD.
- AI provider tests: Ollama parsing/unavailable/timeout/malformed, Gemini
  normalization/credentials/redaction, mock success/failure.
- Agent tests: success, invalid output, ownership, persistence, bounded retry.
- Cost tests: local zero cost, configurable pricing, unknown pricing, budget gates.
- API tests: authentication, workspace isolation, generate/list/detail/retry,
  secret redaction.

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
