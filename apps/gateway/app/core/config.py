"""Gateway configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings for AegisGate."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "AegisGate AI Gateway"
    app_env: str = "dev"
    debug: bool = True

    admin_api_key: str = "aegis_admin_dev_secret"
    master_encryption_key: str = ""

    database_url: str = "sqlite+aiosqlite:///./aegisgate.db"
    redis_url: str = ""

    semantic_cache_threshold: float = 0.92
    cache_ttl_seconds: int = 86400
    injection_block_threshold: float = 0.75
    circuit_breaker_failure_threshold: int = 3
    circuit_breaker_cooldown_seconds: int = 60

    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str = ""
    groq_api_key: str = ""
    enable_mock_fallback: bool = True

    cors_origins: list[str] = [
        "http://localhost",
        "http://127.0.0.1",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings singleton."""
    return Settings()
