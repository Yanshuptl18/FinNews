"""Unit tests for typed application configuration."""

from app.core.config import Settings


def test_default_settings_are_safe() -> None:
    settings = Settings(app_env="development")
    assert settings.app_name == "FinNews"
    assert settings.gemini_api_key == ""
    assert settings.rate_limit_enabled is True
    assert settings.is_production is False


def test_cors_origin_list_trims_and_skips_empty_entries() -> None:
    settings = Settings(cors_origins=" http://localhost:5173 , , https://finnews.example.com ")
    assert settings.cors_origin_list == [
        "http://localhost:5173",
        "https://finnews.example.com",
    ]


def test_production_flag() -> None:
    settings = Settings(app_env="production")
    assert settings.is_production is True
