# CreatorOS — Security

## Phase 1 implemented

- JWT bearer authentication (`/api/v1/auth/*`).
- Structured error responses (no stack traces in responses).
- CORS middleware enabled.
- Secrets via environment variables (`SECRET_KEY`, DB credentials) — not in source control (`.env` gitignored, `.env.example` committed).

## Phase 1 planned / later phases

- Rate limiting (planned Phase 11).
- Encrypted OAuth tokens/refresh tokens at rest (Phase 9).
- RBAC workspace membership (Phase 1+ refinement).
- Prompt injection resistance for agent inputs (Phase 2+).
- Secure media URLs, retention policies (Phase 9+).

## Hard rules (permanent)

- No auto-publishing without valid approval.
- No scraping / password-based Instagram automation.
- No fabricated success responses.
- Secrets never logged.
