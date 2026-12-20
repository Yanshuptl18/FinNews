"""Normalized domain schemas shared by all ingestion providers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

ContentCompleteness = Literal["metadata_only", "snippet_only", "permitted_full_text"]
DocumentType = Literal[
    "news_article",
    "press_release",
    "regulatory_filing",
    "central_bank_release",
    "announcement",
    "other",
]
IngestionStatus = Literal[
    "pending",
    "running",
    "completed",
    "partially_completed",
    "failed",
]


@dataclass(frozen=True)
class SourceDefinition:
    """Static metadata describing a financial data provider."""

    name: str
    provider_type: str
    base_url: str
    description: str
    polling_interval_minutes: int = 60
    requires_api_key: bool = False
    license_notes: str = ""


@dataclass(frozen=True)
class FetchRequest:
    """Parameters passed into a provider fetch operation."""

    queries: tuple[str, ...] = ()
    max_records: int = 25
    since: datetime | None = None
    until: datetime | None = None


@dataclass(frozen=True)
class NormalizedDocument:
    """Canonical representation of a news article, release, or regulatory filing."""

    title: str
    original_url: str
    canonical_url: str
    publisher: str
    content_hash: str
    document_type: DocumentType = "news_article"
    content_completeness: ContentCompleteness = "metadata_only"
    external_id: str | None = None
    description: str | None = None
    snippet: str | None = None
    language: str | None = None
    published_at: datetime | None = None
    permitted_content: str | None = None
    license_metadata: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedEconomicObservation:
    """Single economic indicator observation with nullable numeric value."""

    observation_date: date
    value: Decimal | None
    unit: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class NormalizedEconomicSeries:
    """Macroeconomic indicator definition with its fetched observations."""

    series_code: str
    name: str
    country_code: str = ""
    description: str | None = None
    unit: str | None = None
    frequency: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
    observations: tuple[NormalizedEconomicObservation, ...] = ()


@dataclass
class FetchResult:
    """Output returned from a single provider execution."""

    documents: list[NormalizedDocument] = field(default_factory=list)
    economic_series: list[NormalizedEconomicSeries] = field(default_factory=list)
    records_discovered: int = 0
    records_failed: int = 0
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestionRunResult:
    """Summary of an orchestrated ingestion run for a single provider."""

    source_name: str
    provider_type: str
    status: IngestionStatus
    run_id: int | None
    dry_run: bool
    records_discovered: int = 0
    records_inserted: int = 0
    records_updated: int = 0
    records_skipped: int = 0
    records_failed: int = 0
    error_message: str | None = None
    warnings: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
