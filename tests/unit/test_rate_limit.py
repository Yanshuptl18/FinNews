"""Unit and middleware tests for public IP rate limiting."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.rate_limit import RateLimitMiddleware, SlidingWindowLimiter


def test_sliding_window_limiter_enforces_limit_and_recovers() -> None:
    limiter = SlidingWindowLimiter(max_requests=2, window_seconds=60)

    assert limiter.allow("10.0.0.1", now=0.0) == (True, 0)
    assert limiter.allow("10.0.0.1", now=10.0) == (True, 0)

    allowed, retry_after = limiter.allow("10.0.0.1", now=20.0)
    assert allowed is False
    assert retry_after == 40

    # Other client IP is unaffected.
    assert limiter.allow("10.0.0.2", now=20.0) == (True, 0)

    # First hit falls outside window after t=60.
    assert limiter.allow("10.0.0.1", now=60.1) == (True, 0)


def test_rate_limit_middleware_returns_429_and_exempts_liveness() -> None:
    app = FastAPI()
    app.add_middleware(
        RateLimitMiddleware,
        enabled=True,
        requests_per_minute=2,
        exempt_paths={"/api/v1/health/live"},
    )

    @app.get("/api/v1/health/live")
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/ping")
    def ping() -> dict[str, str]:
        return {"status": "pong"}

    with TestClient(app) as client:
        assert client.get("/ping").status_code == 200
        assert client.get("/ping").status_code == 200
        blocked = client.get("/ping")
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
        assert blocked.json()["error"]["code"] == "rate_limit_exceeded"

        # Liveness probe stays accessible even while rate-limited.
        assert client.get("/api/v1/health/live").status_code == 200
