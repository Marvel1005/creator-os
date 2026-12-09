# CreatorOS — Providers

## Phase 1 status

All external AI/media/social providers are **unconfigured**:

- Video: `VIDEO_PROVIDER=none` — no provider integrated yet.
- Image: `IMAGE_PROVIDER=none` — no provider integrated yet.
- Voice: `VOICE_PROVIDER=kokoro` — local provider not yet installed.

Real adapters (Runway, Veo, Kling, ComfyUI, cloud TTS, etc.) will be added after credential verification per phase.

## Rule

Provider interfaces are designed so a provider being unavailable never silently substitutes another paid provider. An unconfigured provider returns an honest unavailable status.
