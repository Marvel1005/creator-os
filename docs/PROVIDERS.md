# CreatorOS — Providers

## LLM providers

- **Ollama** (`LLM_PROVIDER=ollama`): native `/api/chat` + `/api/tags`; disabled if
  not reachable; reports honest `disconnected` status. No model downloads.
- **Groq / Cerebras / OpenRouter (`:free`) / OpenAI-compatible** (`OpenAICompatibleProvider`):
  zero-local-RAM cloud inference using `httpx`. OpenRouter models without `:free`
  require `ALLOW_PAID_PROVIDERS=true`.
- **Gemini** (`LLM_PROVIDER=gemini`): official `google-genai` SDK (`google.genai`),
  structured output via `response_json_schema`; disabled unless `GEMINI_API_KEY` is
  set **and** either `GEMINI_FREE_TIER=true` (AI Studio free tier) or
  `ALLOW_PAID_PROVIDERS=true` with a non-zero monthly budget.
- **Mock** (`LLM_PROVIDER=mock`): deterministic, network-free, explicit selection
  only; disabled in production.

## Research providers (Phase 3)

- **Wikipedia** (`RESEARCH_PROVIDER=wikipedia`): default zero-cost MediaWiki Action API
  adapter (`en.wikipedia.org/w/api.php`). Coverage limitation is recorded explicitly on reports.
- **External** (`RESEARCH_PROVIDER=external`): optional credential-gated external search
  adapter (`RESEARCH_EXTERNAL_SEARCH_URL` + `RESEARCH_EXTERNAL_SEARCH_KEY`).
- **Mock** (`RESEARCH_PROVIDER=mock`): deterministic test provider; disabled in production.

Unknown pricing is reported as `None` (unknown), never as free.

## Rule

Provider interfaces are designed so a provider being unavailable never silently substitutes another paid provider. An unconfigured provider returns an honest unavailable status.

## Media providers (Phase 5)

- **TTS** (`TTS_PROVIDER`):
  - `mock`: deterministic, network-free, generates WAV audio; test-only, disabled in production.
  - `edge_tts`: Microsoft Edge online TTS (free, no API key); lazy-imported, selected only when `TTS_PROVIDER=edge_tts` and `edge-tts` is installed.
- **Images** (`IMAGE_PROVIDER`):
  - `mock`: deterministic PNG visuals; test-only, disabled in production.
- **Stock media** (`STOCK_PROVIDER`):
  - `mock`: deterministic search results; test-only, disabled in production.
  - `pexels`: Pexels API search; credential-gated (`PEXELS_API_KEY`), downloads require explicit authorization; license/creator recorded as provenance, never assumed to be commercial-use.

Mock providers generate real files but deterministic content. Real adapters are opt-in and never silently substituted. Unknown licence is never treated as permission (see COPYRIGHT_POLICY).
