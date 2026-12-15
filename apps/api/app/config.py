from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_SECRET_KEYS = {"", "change-me-in-production", "dev-secret-change-me"}


class Settings(BaseSettings):
    app_name: str = "CreatorOS"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "change-me-in-production"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/creatoros"
    redis_url: str = "redis://localhost:6379/0"

    default_timezone: str = "Asia/Kolkata"

    # Phase 2 — AI foundation + free/limited cloud providers
    llm_provider: str = "ollama"
    llm_fallback_providers: str = ""
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash-lite"
    gemini_free_tier: bool = False
    groq_api_key: str = ""
    groq_model: str = "llama-3.1-8b-instant"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    openrouter_api_key: str = ""
    openrouter_model: str = "meta-llama/llama-3.3-70b-instruct:free"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    cerebras_api_key: str = ""
    cerebras_model: str = "llama3.1-8b"
    cerebras_base_url: str = "https://api.cerebras.ai/v1"
    openai_compat_api_key: str = ""
    openai_compat_model: str = ""
    openai_compat_base_url: str = ""

    llm_timeout_seconds: int = 60
    # Local CPU inference for a full structured script routinely exceeds the
    # cloud timeout on slower machines, so Ollama gets its own budget.
    ollama_timeout_seconds: int = 180
    llm_max_correction_attempts: int = 1
    llm_provider_retries: int = 1
    llm_max_prompt_chars: int = 8000
    allow_paid_providers: bool = False
    monthly_budget: float = 0.0
    max_cost_per_run: float = 0.0
    free_tier_daily_run_limit: int = 50

    # Phase 2.5 — background workers and rate limiting
    # task_backend: "local" (zero-Redis in-process background runner) or "celery"
    task_backend: str = "local"
    local_worker_threads: int = 2
    celery_broker_url: str = "redis://localhost:6379/2"
    celery_result_backend: str = "redis://localhost:6379/3"
    worker_task_time_limit: int = 180
    worker_soft_time_limit: int = 150
    idempotency_window_seconds: int = 3600
    rate_limit_enabled: bool = True
    # Rate-limit fail-open must be disabled by default in production: a missing
    # Redis must block requests rather than silently bypass rate limits.
    rate_limit_fail_open: bool = False
    rate_limit_per_minute: int = 60
    rate_limit_window_seconds: int = 60
    # Proxies whose X-Forwarded-For client IP is trusted. When empty (default),
    # X-Forwarded-For is never trusted and the direct client IP is used, which
    # prevents IP spoofing through forged headers.
    trusted_proxies: str = ""
    gemini_input_price_per_mtok: float = 1.5
    gemini_output_price_per_mtok: float = 7.5
    pricing_verified_at: str = "2026-12-10"
    pricing_source_url: str = "https://ai.google.dev/gemini-api/docs/pricing"

    # Phase 3 — Discovery & Research
    research_provider: str = "wikipedia"
    research_external_search_url: str = ""
    research_external_search_key: str = ""
    research_max_results: int = 10
    research_timeout_seconds: int = 30

    # Phase 5 — Media Generation Engine
    media_storage_path: str = "./storage/media"
    media_base_url: str = "/media"
    tts_provider: str = "mock"
    tts_model: str = "mock-tts"
    tts_voice: str = "en-US-AriaNeural"
    image_provider: str = "mock"
    image_model: str = "mock-image"
    pollinations_base_url: str = "https://image.pollinations.ai"
    stock_provider: str = "mock"
    pexels_api_key: str = ""
    pexels_base_url: str = "https://api.pexels.com/v1"
    pixabay_api_key: str = ""
    pixabay_base_url: str = "https://pixabay.com/api"
    media_timeout_seconds: int = 120
    media_max_retries: int = 2
    allow_paid_media_providers: bool = False

    # Phase 6 — Video Production Engine
    video_storage_path: str = "./storage/video"
    video_base_url: str = "/video"
    ffmpeg_binary: str = "ffmpeg"
    ffprobe_binary: str = "ffprobe"
    video_render_timeout_seconds: int = 900
    video_max_retries: int = 2
    video_default_fps: int = 25
    video_transition_duration_seconds: float = 1.0
    # Export presets: name -> (width, height, fps, bitrate)
    video_presets: str = (
        "9:16:1080:1920:25:2500k,"
        "16:9:1920:1080:25:4000k,"
        "1:1:1080:1080:25:3000k"
    )
    video_crf: int = 23
    video_encoder_preset: str = "fast"

    # Phase 7 — Copyright and Quality Assurance
    qa_default_threshold: float = 0.8
    qa_black_frame_threshold: float = 0.98
    qa_black_frame_min_duration: float = 0.5
    qa_silence_threshold_db: float = -50.0
    qa_silence_min_duration: float = 1.0
    qa_duration_tolerance_seconds: float = 2.0
    qa_max_clipping_percent: float = 1.0
    qa_child_safe_keywords: str = "kid,children,kids,child,baby,toddler,nursery,rhyme,lullaby,cartoon"
    qa_enable_copyright_checks: bool = True
    qa_enable_claim_verification: bool = True
    qa_enable_technical_checks: bool = True

    # Phase 8 — Human Approval Centre
    approval_require_qa_pass: bool = True  # Block approval when QA has FAIL status
    approval_allow_warnings: bool = True   # Allow approval when QA has WARNING status

    # Phase 9 — AI Video Generation Providers
    video_provider: str = "mock"
    video_model: str = "mock-video"
    huggingface_api_key: str = ""
    huggingface_base_url: str = "https://api-inference.huggingface.co"
    higgsfield_api_key: str = ""
    higgsfield_base_url: str = "https://api.higgsfield.ai"
    krea_api_key: str = ""
    krea_base_url: str = "https://api.krea.ai"
    agnes_api_key: str = ""
    agnes_base_url: str = "https://platform.agnes-ai.com/api/v1"
    video_timeout_seconds: int = 300
    video_max_retries: int = 2
    allow_paid_video_providers: bool = False
    max_video_cost_per_job: float = 0.0
    max_video_cost_per_day: float = 0.0
    # Wan2.2 local inference (requires GPU with 24GB+ VRAM for TI2V-5B, 80GB+ for A14B)
    wan22_local_model: str | None = None  # e.g. "Wan-AI/Wan2.2-TI2V-5B"
    wan22_local_device: str = "cuda"
    wan22_local_offload: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def fallback_provider_list(self) -> list[str]:
        return [p.strip().lower() for p in self.llm_fallback_providers.split(",") if p.strip()]

    def trusted_proxy_list(self) -> list[str]:
        return [p.strip() for p in self.trusted_proxies.split(",") if p.strip()]

    def validate_runtime(self) -> None:
        if self.app_env == "production" and (
            self.secret_key in _WEAK_SECRET_KEYS or len(self.secret_key) < 32
        ):
            raise RuntimeError(
                "Refusing to start in production with a default or short SECRET_KEY (< 32 chars)"
            )


settings = Settings()
