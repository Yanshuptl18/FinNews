"""Pydantic schemas for data sources, ingestion runs, news, and economics APIs."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    """Generic offset-paginated response envelope."""

    items: list[T]
    total: int
    page: int
    page_size: int
    has_next: bool


class DataSourceRead(BaseModel):
    """Public metadata for a registered data source (never contains credentials)."""

    id: int | None = None
    name: str
    provider_type: str
    base_url: str
    description: str | None = None
    is_enabled: bool
    polling_interval_minutes: int
    configured: bool
    configuration_note: str | None = None
    requires_api_key: bool = False
    license_notes: str = ""
    last_success_at: datetime | None = None
    last_attempt_at: datetime | None = None


class SourceHealthItem(BaseModel):
    """Operational health snapshot for a single provider."""

    name: str
    provider_type: str
    is_enabled: bool
    configured: bool
    configuration_note: str | None = None
    last_status: str | None = None
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    last_error: str | None = None


class SourcesHealthResponse(BaseModel):
    """Aggregate health report for all registered financial data sources."""

    total_sources: int
    configured_sources: int
    database_available: bool
    schedule: dict[str, Any]
    sources: list[SourceHealthItem]


class IngestionRunRead(BaseModel):
    """Public representation of an ingestion execution audit record."""

    id: int
    source_id: int
    source_name: str
    status: str
    started_at: datetime
    completed_at: datetime | None = None
    records_discovered: int
    records_inserted: int
    records_updated: int
    records_skipped: int
    records_failed: int
    error_message: str | None = None
    execution_metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentSummary(BaseModel):
    """Summary representation of a normalized news article or regulatory filing."""

    id: int
    source_id: int
    source_name: str
    external_id: str | None = None
    document_type: str
    title: str
    description: str | None = None
    snippet: str | None = None
    original_url: str
    canonical_url: str
    publisher: str
    language: str | None = None
    published_at: datetime | None = None
    ingested_at: datetime
    content_completeness: str
    content_hash: str


class DocumentDetail(DocumentSummary):
    """Full stored metadata and permitted content for a single document."""

    permitted_content: str | None = None
    license_metadata: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime
    created_at: datetime


class EconomicObservationRead(BaseModel):
    """Single dated observation for an economic indicator."""

    id: int
    observation_date: date
    value: Decimal | None = None
    unit: str | None = None
    retrieved_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class EconomicSeriesRead(BaseModel):
    """Metadata summary for an economic indicator series."""

    id: int
    source_id: int
    source_name: str
    series_code: str
    name: str
    description: str | None = None
    country_code: str
    unit: str | None = None
    frequency: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    updated_at: datetime


class EconomicSeriesDetail(EconomicSeriesRead):
    """Series metadata together with paginated observations."""

    observations: list[EconomicObservationRead]
    observations_total: int
    observations_page: int
    observations_page_size: int


class IngestionTriggerRequest(BaseModel):
    """Parameters for manually triggering an ingestion run."""

    source: str = Field(default="all", min_length=1, max_length=64)
    queries: list[str] = Field(default_factory=list, max_length=10)
    max_records: int = Field(default=15, ge=1, le=50)
    dry_run: bool = False


class IngestionTriggerItem(BaseModel):
    """Per-provider execution outcome returned by the manual trigger endpoint."""

    source_name: str
    provider_type: str
    status: str
    run_id: int | None = None
    dry_run: bool
    records_discovered: int
    records_inserted: int
    records_updated: int
    records_skipped: int
    records_failed: int
    error_message: str | None = None
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class IngestionTriggerResponse(BaseModel):
    """Response returned by POST /api/v1/ingestion/trigger."""

    dry_run: bool
    results: list[IngestionTriggerItem]
