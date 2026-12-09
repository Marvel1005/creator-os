# CreatorOS — Testing

## Backend

```bash
cd apps/api
python -m pytest
```

Phase 1 coverage: health, auth (register/login/me, validation, duplicates, unauthorized), workspaces CRUD, niches CRUD (using SQLite in-memory via dependency override).

## Frontend

```bash
cd apps/web
npm run typecheck
npm run build
```

## Notes

- Mock providers allowed only for tests, clearly labelled (Phase 5+).
- No test changes to make broken code pass; tests written against the contract.
