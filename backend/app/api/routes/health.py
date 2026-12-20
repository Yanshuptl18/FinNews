"""Health and readiness endpoints."""

from fastapi import APIRouter, Depends, Response, status

from app.core.config import Settings, get_settings
from app.schemas.health import (
    HealthSummaryResponse,
    LivenessResponse,
    ReadinessResponse,
)
from app.services.health_service import (
    build_health_summary,
    build_liveness_response,
    build_readiness_response,
)

router = APIRouter(prefix="/health", tags=["Health"])


@router.get("/live", response_model=LivenessResponse, summary="Liveness probe")
def health_live(settings: Settings = Depends(get_settings)) -> LivenessResponse:
    """Verify that the FastAPI process is alive."""
    return build_liveness_response(settings)


@router.get("/ready", response_model=ReadinessResponse, summary="Readiness probe")
def health_ready(
    response: Response, settings: Settings = Depends(get_settings)
) -> ReadinessResponse:
    """Verify database connectivity and report 503 if unavailable."""
    payload, is_ready = build_readiness_response(settings)
    if not is_ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return payload


@router.get("", response_model=HealthSummaryResponse, summary="Service health summary")
def health_summary(settings: Settings = Depends(get_settings)) -> HealthSummaryResponse:
    """Return service metadata and dependency status for UI monitoring."""
    return build_health_summary(settings)
