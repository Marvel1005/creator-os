"""Media provider package for Phase 5 Media Generation Engine.

All media providers (TTS, images, stock) sit behind small provider interfaces
so the rest of the application never depends on a specific vendor. Mock
providers are deterministic and test-only; real adapters are opt-in and never
silently substituted.
"""
