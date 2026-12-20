"""Shared Pytest fixtures for FinNews backend tests."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app


@pytest.fixture
def test_settings() -> Settings:
    """Provide isolated test settings without requiring external services."""
    return Settings(
        app_env="test",
        debug=False,
        log_level="WARNING",
        cors_origins="http://localhost:5173, https://example.com",
        rate_limit_enabled=False,
        rate_limit_requests_per_minute=60,
        database_url="postgresql+psycopg://finnews:finnews@127.0.0.1:1/finnews_test",
    )


@pytest.fixture
def client(test_settings: Settings) -> TestClient:
    """Provide a FastAPI TestClient wired to isolated test settings."""
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
