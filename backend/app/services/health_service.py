"""Health and readiness probe service."""

from datetime import UTC, datetime

from app.core.config import Settings
from app.db.session import check_database_health
from app.schemas.health import (
    DependencyCheck,
    HealthSummaryResponse,
    LivenessResponse,
    ReadinessResponse,
)


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def build_liveness_response(settings: Settings) -> LivenessResponse:
    """Return process liveness metadata without hitting external services."""
    return LivenessResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=_utc_now_iso(),
    )


def build_readiness_response(settings: Settings) -> tuple[ReadinessResponse, bool]:
    """Probe database connectivity and return (response, is_ready)."""
    db_ok, latency_ms, detail = check_database_health()
    response = ReadinessResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=_utc_now_iso(),
        checks={
            "database": DependencyCheck(
                status="ok" if db_ok else "unavailable",
                latency_ms=latency_ms,
                detail=detail,
            )
        },
    )
    return response, db_ok


def build_health_summary(settings: Settings) -> HealthSummaryResponse:
    """Return combined service status for the frontend shell."""
    readiness, _ = build_readiness_response(settings)
    return HealthSummaryResponse(
        **readiness.model_dump(),
        phase=settings.app_phase,
    )
