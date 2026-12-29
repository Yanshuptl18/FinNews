"""Pydantic schemas for companies, events, sentiment, and intelligence processing APIs."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class CompanyIdentifierRead(BaseModel):
    """Provenance-backed company identifier or alias."""

    id: int
    identifier_type: str
    identifier_value: str
    source: str
    confidence: float


class CompanyRead(BaseModel):
    """Summary representation of a canonical company."""

    id: int
    canonical_name: str
    legal_name: str | None = None
    primary_ticker: str | None = None
    exchange: str | None = None
    country_code: str | None = None
    industry: str | None = None
    sector: str | None = None
    cik: str | None = None
    isin: str | None = None
    website: str | None = None
    description: str | None = None
    updated_at: datetime


class CompanyDetail(CompanyRead):
    """Canonical company profile with resolved identifiers and aliases."""

    identifiers: list[CompanyIdentifierRead] = Field(default_factory=list)


class CompanyNewsItem(BaseModel):
    """Company-linked news document with entity extraction metadata."""

    document_id: int
    title: str
    publisher: str
    original_url: str
    published_at: datetime | None = None
    content_completeness: str
    relevance_score: float
    confidence: float
    is_primary_company: bool
    summary_text: str | None = None
    summary_type: str | None = None


class EventDocumentRead(BaseModel):
    """Source document linked to a canonical financial event."""

    document_id: int
    title: str
    publisher: str
    original_url: str
    published_at: datetime | None = None
    content_completeness: str
    relationship_type: str
    relevance_score: float


class EventRead(BaseModel):
    """Summary representation of a canonical financial event."""

    id: int
    event_type: str
    title: str
    description: str | None = None
    primary_company_id: int | None = None
    event_date: date | None = None
    first_reported_at: datetime
    last_updated_at: datetime
    confidence: float
    importance_score: float
    status: str
    document_count: int = 0


class EventDetail(EventRead):
    """Canonical event detail with all corroborating/syndicated source documents."""

    metadata: dict[str, Any] = Field(default_factory=dict)
    documents: list[EventDocumentRead] = Field(default_factory=list)


class SentimentBucket(BaseModel):
    """Daily sentiment distribution bucket."""

    date: str
    positive: int
    negative: int
    neutral: int


class SentimentDistribution(BaseModel):
    """Aggregate sentiment counts and averages with explicit disclaimer."""

    total: int
    positive: int
    negative: int
    neutral: int
    average_positive_score: float
    average_negative_score: float
    average_neutral_score: float
    analysis_method: str
    model_version: str
    disclaimer: str
    timeline: list[SentimentBucket] = Field(default_factory=list)


class IntelligenceProcessRequest(BaseModel):
    """Parameters for triggering bounded intelligence processing."""

    batch_size: int = Field(default=20, ge=1, le=50)
    document_ids: list[int] = Field(default_factory=list, max_length=50)
    retry_failed: bool = False
    force: bool = False


class IntelligenceProcessResponse(BaseModel):
    """Result returned by POST /api/v1/intelligence/process."""

    processing_version: str
    sentiment_backend: str
    documents_selected: int
    documents_processed: int
    documents_skipped: int
    documents_failed: int
    entities_saved: int
    events_created: int
    events_clustered: int
    sentiments_saved: int
    errors: list[str] = Field(default_factory=list)


class CompanySeedRequest(BaseModel):
    """Parameters for bounded SEC EDGAR canonical company seeding."""

    ciks: list[str] = Field(default_factory=list, max_length=100)
    max_records: int = Field(default=50, ge=1, le=500)


class CompanySeedResponse(BaseModel):
    """Summary returned by POST /api/v1/intelligence/companies/seed."""

    source: str = "sec_company_tickers"
    loaded: int
    companies_inserted: int
    companies_updated: int
    identifiers_inserted: int


class IntelligenceStatusResponse(BaseModel):
    """System-wide counts and configuration snapshot for Phase 3 processing."""

    processing_version: str
    sentiment_backend: str
    is_processing: bool
    documents_total: int
    documents_completed: int
    documents_failed: int
    documents_pending: int
    companies_total: int
    events_total: int
    sentiment_results_total: int
    disclaimer: str
