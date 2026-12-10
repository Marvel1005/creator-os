from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CreatorOS"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "change-me-in-production"

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/creatoros"
    redis_url: str = "redis://localhost:6379/0"

    default_timezone: str = "Asia/Kolkata"

    # Phase 2 — AI foundation
    llm_provider: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-4-hydrogen"
    llm_timeout_seconds: int = 60
    llm_max_correction_attempts: int = 1
    llm_provider_retries: int = 1
    llm_max_prompt_chars: int = 8000
    allow_paid_providers: bool = False
    monthly_budget: float = 0.0
    max_cost_per_run: float = 0.0

    # Phase 2.5 — background workers and rate limiting
    celery_broker_url: str = "redis://localhost:6379/2"
    celery_result_backend: str = "redis://localhost:6379/3"
    worker_task_time_limit: int = 180
    worker_soft_time_limit: int = 150
    idempotency_window_seconds: int = 3600
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 60
    rate_limit_window_seconds: int = 60
    gemini_input_price_per_mtok: float = 1.5
    gemini_output_price_per_mtok: float = 7.5
    pricing_verified_at: str = "2026-12-10"
    pricing_source_url: str = "https://ai.google.dev/gemini-api/docs/pricing"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
