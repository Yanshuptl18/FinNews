"""Schemas for service health and readiness endpoints."""

from typing import Literal

from pydantic import BaseModel


class DependencyCheck(BaseModel):
    """Status report for a single backend dependency."""

    status: Literal["ok", "unavailable"]
    latency_ms: float | None = None
    detail: str


class LivenessResponse(BaseModel):
    """Response returned by /api/v1/health/live."""

    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: str


class ReadinessResponse(BaseModel):
    """Response returned by /api/v1/health/ready."""

    status: Literal["ok", "degraded"]
    service: str
    version: str
    environment: str
    timestamp: str
    checks: dict[str, DependencyCheck]


class HealthSummaryResponse(ReadinessResponse):
    """Response returned by /api/v1/health for UI status indicators."""

    phase: str


class RootResponse(BaseModel):
    """Response returned by the API root endpoint."""

    service: str
    version: str
    environment: str
    docs: str
    health: str
