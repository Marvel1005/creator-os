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
  - `edge_tts`: Microsoft Edge online TTS (free, no API key). Lazy-imported; selected only when `TTS_PROVIDER=edge_tts` and the optional `edge-tts` package is installed. Live-tested with `qwen`/Edge voices: playable MP3, per-voice/language/speed selection, file persistence, $0 cost. Honors `TTS_VOICE` and per-request voice/speed/language. Commercial-use rights depend on Microsoft's Edge-TTS terms and are recorded per-asset, never assumed.
- **Images** (`IMAGE_PROVIDER`):
  - `mock`: deterministic PNG visuals; test-only, disabled in production.
  - `pollinations`: Pollinations classic image API (`https://image.pollinations.ai/prompt/{prompt}`), free, no API key. Lazy-imported (uses `httpx` only); selected only when `IMAGE_PROVIDER=pollinations`. Live-tested with `flux`: real JPEG images at requested dimensions, $0 cost. Free tier is anonymous and rate-limited (one request at a time, ≥45s apart; `402 Payment Required` beyond limit). No uptime guarantee. Commercial-use rights depend on Pollinations' Terms of Service and are recorded per-asset, never assumed. `IMAGE_MODEL` selects the model (default `flux`).
- **Stock media** (`STOCK_PROVIDER`):
  - `mock`: deterministic search results; test-only, disabled in production.
  - `pexels`: Pexels API search; credential-gated (`PEXELS_API_KEY`), downloads require explicit authorization; downloads now store the asset bytes locally with license/creator provenance. **Not live-tested: no `PEXELS_API_KEY` is configured.** License/creator recorded as provenance, never assumed to be commercial-use.

- **Video** (`VIDEO_PROVIDER`):
  - `mock`: deterministic, network-free, generates MP4 visuals; test-only, disabled in production.
  - `huggingface`: Hugging Face Inference API (`https://api-inference.huggingface.co`), credential-gated (`HUGGINGFACE_API_KEY`). Supports image-to-video (e.g. Wan-AI/Wan2.2-I2V-A14B) and text-to-video (e.g. Wan-AI/Wan2.2-TI2V-5B) models. Model provenance and rights depend on Hugging Face's terms and the specific model's license; recorded per-asset, never assumed.
  - `higgsfield`: Higgsfield REST API (`https://api.higgsfield.ai`), credential-gated (`HIGGSFIELD_API_KEY`). Supports text-to-video and image-to-video models (e.g. Seedance, Kling, Wan) via asynchronous job submission with polling. Pricing is per-second of output; never assume free access. Rights depend on the model's license and Higgsfield's terms; recorded per-asset, never assumed.
  - `krea`: Krea.ai API (`https://api.krea.ai`), credential-gated (`KREA_API_KEY`). Supports text-to-video and image-to-video models (e.g. Seedance 2.5, Kling 3.0/4.0, Gemini Omni Flash, Wan 3.0, MiniMax H3 Max) via asynchronous job submission with polling. Pricing is per-second of output; never assume free access. Rights depend on the model's license and Krea's terms; recorded per-asset, never assumed.

Mock providers generate real files but deterministic content. Real adapters are opt-in and never silently substituted. Unknown licence is never treated as permission (see COPYRIGHT_POLICY).

## Rendering (Phase 6) — not a provider

Video rendering uses the local `ffmpeg`/`ffprobe` CLI binaries (system dependency,
installed via the API Dockerfile — never auto-downloaded at runtime). It is not a
network provider: no API keys, no paid tier, no silent fallback. `ffmpeg` presence is
checked explicitly at render time and a clear error is raised when missing. Subtitles
use the bundled `fonts-dejavu-core` font set.

## Live-test summary (Phase 7)

| Category | Provider | Status | Notes |
|---|---|---|---|
| Render | ffmpeg (local CLI) | Live-tested | h264+AAC MP4, 9:16/16:9/1:1, subtitles+audio sync, $0 |
| Voice | Edge-TTS | Live-tested | Playable MP3, all content styles, $0 |
| AI image | Pollinations (flux) | Live-tested | Real JPEG, 512x512, $0; free-tier rate-limited |
| Stock | Pexels | Blocked | `PEXELS_API_KEY` not configured |
| QA / Copyright | Local (ffprobe + heuristics) | Live-tested | Provenance, claim verification, age-appropriateness, technical QA, $0 |
| Approval Centre | Local (database state machine) | Live-tested | pending|approved|rejected|changes_requested, QA gate, resubmission, invalidation, $0 |
| Video Generation | Mock | Mock-tested | Deterministic MP4 placeholder; test-only, disabled in production. |
| Video Generation | Hugging Face | Not live-tested | `HUGGINGFACE_API_KEY` not configured; Wan2.2 I2V/T2V supported. |
| Video Generation | Higgsfield | Not live-tested | `HIGGSFIELD_API_KEY` not configured; Seedance/Kling/Wan supported; paid, requires budget approval. |
| Video Generation | Krea.ai | Not live-tested | `KREA_API_KEY` not configured; Seedance/Kling/Gemini/Wan supported; paid, requires budget approval. |

