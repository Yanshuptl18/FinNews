"""Typed application settings loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the FinNews FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "FinNews"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    app_version: str = "0.1.0"
    app_phase: str = "phase-1-foundation"
    debug: bool = False
    log_level: str = "INFO"
    api_v1_prefix: str = "/api/v1"

    # Comma-separated browser origins permitted by CORS.
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Public API abuse protection (no login / no user accounts).
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = Field(default=60, ge=1, le=10000)
    trusted_proxy_count: int = Field(default=0, ge=0, le=5)

    # PostgreSQL + pgvector connection string.
    database_url: str = "postgresql+psycopg://finnews:finnews@localhost:5432/finnews"
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=5, ge=0, le=50)
    database_connect_timeout_seconds: int = Field(default=5, ge=1, le=60)

    # Planned cloud LLM settings (Phase 6 — cloud APIs only, no Ollama).
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = Field(default=768, ge=128, le=3072)
    groq_api_key: str = ""
    groq_model: str = ""

    # Planned data source settings (Phase 2).
    sec_edgar_user_agent: str = "FinNewsResearch/0.1 (contact@example.com)"
    fred_api_key: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        """Return parsed, non-empty CORS origins."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        """Return True when running in production mode."""
        return self.app_env == "production"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
