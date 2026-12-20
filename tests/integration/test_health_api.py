"""Integration tests for root and health endpoints."""

from fastapi.testclient import TestClient

from app.services import health_service


def test_root_endpoint(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "FinNews API"
    assert body["docs"] == "/docs"
    assert body["health"] == "/api/v1/health"


def test_liveness_endpoint_returns_200(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "FinNews"
    assert body["environment"] == "test"
    assert "timestamp" in body


def test_readiness_endpoint_returns_503_when_db_unavailable(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(
        health_service,
        "check_database_health",
        lambda: (False, None, "Database connection unavailable."),
    )
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"]["status"] == "unavailable"


def test_readiness_endpoint_returns_200_when_db_available(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(
        health_service,
        "check_database_health",
        lambda: (True, 3.4, "PostgreSQL connection verified."),
    )
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"]["status"] == "ok"
    assert body["checks"]["database"]["latency_ms"] == 3.4


def test_health_summary_reports_phase_and_degraded_state(
    client: TestClient, monkeypatch
) -> None:
    monkeypatch.setattr(
        health_service,
        "check_database_health",
        lambda: (False, None, "Database connection unavailable."),
    )
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["phase"] == "phase-7-research-engine"
    assert body["checks"]["database"]["status"] == "unavailable"


def test_unknown_route_returns_standard_error_envelope(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["status_code"] == 404
