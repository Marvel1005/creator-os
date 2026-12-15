# CreatorOS — Roadmap

## Phase 1 — Core foundation ✅ (in progress)
- Project structure, Docker Compose, PostgreSQL, Redis, FastAPI, Next.js, SQLAlchemy, Alembic, health checks, basic auth, workspace CRUD, niche CRUD, error handling, initial tests.

## Phase 2 — AI foundation ✅
- LLM provider abstraction, Ollama, optional Gemini, LangGraph orchestration, agent run tracking, structured outputs, cost tracking.

## Phase 3 — Discovery and research ✅
- Topic discovery, Wikipedia + optional external research providers, source normalization/dedup, LangGraph claim extraction/scoring, research reports, `/ai/discovery` UI.

## Phase 4 — Content studio ✅
- Research-grounded content strategy, multi-hook generation, structured scripts, section editing/regeneration, immutable script versioning/compare/restore, storyboard scenes, platform metadata, `/ai/studio` UI.

## Phase 5 — Media Generation Engine ✅
- Media provider interfaces (TTS, images, stock) + deterministic mock adapters.
- MediaAsset registry (filesystem storage, content-addressed dedup, provenance/license tracking).
- Voiceover, image, stock search/download, asset library, scene-to-asset linking.
- Per-asset regeneration, deletion, idempotency, usage/cost accounting, Lite + Celery.
- Media Studio UI (`/ai/media`). Real adapters live-tested: Edge-TTS (voice) and Pollinations (images) both produce real usable assets at $0 cost; Pexels stock is implemented but not live-tested (no `PEXELS_API_KEY` configured). Never silently fall back to paid.

## Phase 6 — Video Production Engine ✅
- FFmpeg CLI rendering pipeline (no MoviePy): script/storyboard → timeline, scene sequencing & duration, voiceover sync, image/downloaded-video integration, crossfade/fade/cut transitions, zoom/pan motion effects, SRT + ASS subtitles (configurable font/position/color), intro/outro cards, text overlays, background music mixing, volume controls.
- Export presets: 9:16 (Reels/Shorts/TikTok), 16:9 (YouTube), 1:1 (square); configurable resolution/FPS/bitrate/quality (draft/balanced/high).
- Persistent render jobs: status/progress, idempotency, ownership, safe temp files + cleanup, bounded retries/timeouts, cancellation, restart recovery, file storage on filesystem (not DB BLOBs).
- Video Studio UI (`/ai/video`): timeline/asset readiness preview, export config, start/monitor/cancel/retry/delete renders, inline preview + MP4 download.
- Lite Mode (SQLite + local worker) and Celery (media/video queues) support. `ffmpeg` detected explicitly; never auto-downloaded. Dockerfile installs ffmpeg + fonts-dejavu-core.
- Real renders verified: all 3 presets produce valid MP4 (h264 + AAC) using Edge-TTS audio + Pollinations images at $0 cost.

## Phase 7 — Copyright and Quality Assurance ✅
- Copyright & provenance tracking: asset source, creator, provider, license, attribution and usage restrictions; unknown/incompatible licensing flagged; provenance preserved through rendering.
- Content verification: factual script claims verified against Phase 3 sources; unsupported/conflicting claims detected; fictional content checked for story continuity; age-appropriateness checks for children's content.
- Video QA via ffprobe/ffmpeg: black frames, frozen frames, audio silence/clipping, duration/resolution/aspect-ratio, subtitle overflow, corrupted exports.
- QA reports: PASS/WARNING/FAIL with severity, evidence and suggested fixes; rechecking after corrections supported; failed videos never silently approved.
- QA integrated into video production workflow and exposed in the Video Studio UI.

## Phase 8 — Approval centre ✅
- Human-in-the-loop approval workflow: approve, reject, or request changes with reviewer comments.
- Approval dashboard listing videos awaiting review, with filters by decision.
- Video preview with script, storyboard, assets, and QA report (PASS/WARNING/FAIL).
- Approvals bound to exact script version, render, and workspace; new renders or content changes invalidate prior approvals.
- QA gate: blocks approval when QA has FAIL status; allows warnings with explicit review.
- Resubmission after revisions; database-backed audit history with reviewer, timestamp, and decision.
- Approval Centre UI (`/ai/approval`) integrated with Video Studio.
- Workspace ownership enforcement; no auto-approval or publishing.

## Phase 8 — Approval centre ✅
- Human-in-the-loop approval workflow: approve, reject, or request changes with reviewer comments.
- Approval dashboard listing videos awaiting review, with filters by decision.
- Video preview with script, storyboard, assets, and QA report (PASS/WARNING/FAIL).
- Approvals bound to exact script version, render, and workspace; new renders or content changes invalidate prior approvals.
- QA gate: blocks approval when QA has FAIL status; allows warnings with explicit review.
- Resubmission after revisions; database-backed audit history with reviewer, timestamp, and decision.
- Approval Centre UI (`/ai/approval`) integrated with Video Studio.
- Workspace ownership enforcement; no auto-approval or publishing.

## Phase 9 — AI Video Generation Providers ✅
- Video provider interfaces (TTS, images, stock, video) + deterministic mock adapters.
- Video generation from text prompts and optional reference images (image-to-video).
- Hugging Face Inference API adapter (`HUGGINGFACE_API_KEY`): Wan2.2 I2V/T2V models.
- Higgsfield REST API adapter (`HIGGSFIELD_API_KEY`): Seedance/Kling/Wan models with async job polling.
- Video assets persisted as MediaAsset records linked to storyboard scenes; feed directly into Phase 6 FFmpeg renderer.
- Cost controls: `allow_paid_video_providers` flag, per-job and per-day budget limits; never silently spend credits.
- Async generation with bounded retries and timeouts; cancellation supported.
- Mock providers for deterministic testing; real adapters opt-in, never silently substituted.

## Phase 10 — Social publishing
- YouTube/Instagram OAuth + upload/schedule.

## Phase 10 — Engagement and analytics
- Comments, replies, metrics, strategy.

## Phase 11 — Hardening and release
- Security review, backups, monitoring, docs, release checklist.
