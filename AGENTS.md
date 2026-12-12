# CreatorOS — Agent Guidelines

Behavioral guidelines for work on this repository (adapted from Andrej Karpathy's LLM coding pitfalls).

## Rules

1. **Think before coding.** Don't assume. Don't hide confusion. Surface tradeoffs.
2. **Simplicity first.** Minimum code that solves the problem. No speculative features.
3. **Surgical changes.** Touch only what is required. Match existing style.
4. **Goal-driven execution.** Define verifiable success criteria; run the validators.

## Engineering invariants (GRAVITAS)

1. Ground before mutating.
2. Stay in declared scope.
3. Completion needs evidence (tests/linters must pass after last change).
4. Never exact-retry a failure without material change.
5. Satisfy the contract.
6. Say what you can't verify.

## Project commands

Backend (from `apps/api`):

```bash
python -m pytest                    # use the D-drive .venv interpreter
python -m uvicorn app.main:app --reload
alembic upgrade head
alembic upgrade head --sql          # offline migration validation
```

Frontend (from `apps/web`):

```bash
npm run typecheck
npm run build
npm run dev
```

Lite / zero-Docker mode (from `apps/api`):

```bash
# Copy .env.lite.example -> apps/api/.env (SQLite WAL + TASK_BACKEND=local)
# Tables are initialized automatically on startup via init_sqlite_db()
python -m uvicorn app.main:app --reload
```

## Hard rules

- No fake/hardcoded data presented as real.
- No publishing without human approval.
- No paid provider calls without budget authorization.
- Unknown states are explicit, not fabricated.
