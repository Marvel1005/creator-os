# CreatorOS — Providers

## Phase 2 status

- **Ollama** (`LLM_PROVIDER=ollama`): native `/api/chat` + `/api/tags`; disabled if
  not reachable; reports honest `disconnected` status. No model downloads.
- **Gemini** (`LLM_PROVIDER=gemini`): official `google-genai` SDK (`google.genai`),
  structured output via `response_json_schema`; disabled unless `GEMINI_API_KEY` is
  set **and** `ALLOW_PAID_PROVIDERS=true` **and** a non-zero monthly budget is set.
  No paid call at startup or in tests. Pricing is configurable and documented as
  estimates verified 2026-12-10 (official Gemini pricing page).
- **Mock** (`LLM_PROVIDER=mock`): deterministic, network-free, explicit selection
  only; disabled in production.

Unknown pricing is reported as `None` (unknown), never as free.

## Rule

Provider interfaces are designed so a provider being unavailable never silently substitutes another paid provider. An unconfigured provider returns an honest unavailable status.
