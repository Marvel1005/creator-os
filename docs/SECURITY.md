# CreatorOS — Security

## Phase 1 implemented

- JWT bearer authentication (`/api/v1/auth/*`).
- Structured error responses (no stack traces in responses).
- CORS middleware enabled.
- Rate limiting (`/api/v1/auth/*` and all API routes) with per-identity,
  per-endpoint fixed-window counters backed by Redis.
- X-Forwarded-For only honored from configured trusted proxies
  (`TRUSTED_PROXIES`), preventing IP spoofing and rate-limit evasion.
- Rate-limit fail-open disabled by default (`RATE_LIMIT_FAIL_OPEN=false`):
  a missing Redis blocks requests rather than silently bypassing limits.
- Login/register endpoints are rate limited to protect against brute-force
  password guessing.
- Secrets via environment variables (`SECRET_KEY`, DB credentials) — not in
  source control (`.env` gitignored, `.env.example` committed).

## Phase 9+

- Encrypted OAuth tokens/refresh tokens at rest (Phase 9).
- RBAC workspace membership (Phase 1+ refinement).
- Prompt injection resistance for agent inputs (Phase 2+).
- Secure media URLs, retention policies (Phase 9+).

## Hard rules (permanent)

- No auto-publishing without valid approval.
- No scraping / password-based Instagram automation.
- No fabricated success responses.
- Secrets never logged.
- Rate limits never silently bypassed: `RATE_LIMIT_FAIL_OPEN` defaults to
  `false`, so a missing Redis blocks requests rather than allowing them.
