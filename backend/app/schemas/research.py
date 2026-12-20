"""Pydantic v2 request and response schemas for Phase 7 research engine endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.llm.models import AnswerStyle
from app.research.common import ResearchPeriod
from app.research.orchestrator.service import ResearchType
from app.research.reports.service import ReportType


class CompanyCompareRequest(BaseModel):
    """Payload for POST /api/v1/research/companies/compare."""

    companies: list[str] = Field(min_length=2, max_length=5)
    dimensions: list[str] = Field(default_factory=list, max_length=15)
    period: ResearchPeriod | None = "last_30_days"
    since: datetime | None = None
    until: datetime | None = None
    include_sector_candidates: bool = False
    answer_style: AnswerStyle = "comparison"
    use_llm: bool = False


class EventAnalyzeRequest(BaseModel):
    """Optional options for POST /api/v1/research/events/{event_id}/analyze."""

    use_llm: bool = False
    answer_style: AnswerStyle = "detailed"


class FindingsExtractRequest(BaseModel):
    """Filter window for risk or opportunity extraction."""

    period: ResearchPeriod | None = "last_90_days"
    since: datetime | None = None
    until: datetime | None = None
    max_documents: int = Field(default=50, ge=5, le=200)


class MacroAnalyzeRequest(BaseModel):
    """Payload for POST /api/v1/research/macro/analyze."""

    series_ids: list[str] = Field(default_factory=list, max_length=10)
    since: datetime | None = None
    until: datetime | None = None
    period: ResearchPeriod | None = "last_90_days"
    research_question: str | None = Field(default=None, max_length=400)
    sector_context: str | None = Field(default=None, max_length=128)
    use_llm: bool = False
    answer_style: AnswerStyle = "detailed"


class ReportGenerateRequest(BaseModel):
    """Payload for POST /api/v1/research/reports/generate."""

    report_type: ReportType
    company: str | None = Field(default=None, max_length=200)
    company_id: int | None = Field(default=None, ge=1)
    companies: list[str] = Field(default_factory=list, max_length=5)
    event_id: int | None = Field(default=None, ge=1)
    sector: str | None = Field(default=None, max_length=128)
    series_ids: list[str] = Field(default_factory=list, max_length=10)
    research_question: str | None = Field(default=None, max_length=400)
    period: ResearchPeriod | None = "last_30_days"
    since: datetime | None = None
    until: datetime | None = None
    use_llm: bool = False
    answer_style: AnswerStyle = "executive_brief"
    persist: bool = True


class ReportSummaryRead(BaseModel):
    """Compact metadata row returned by GET /api/v1/research/reports."""

    id: int
    report_uid: str
    report_type: str
    title: str
    subject_label: str
    primary_company_id: int | None = None
    event_id: int | None = None
    sector: str | None = None
    period_label: str | None = None
    status: str
    evidence_count: int
    citation_count: int
    source_count: int
    llm_used: bool
    model_name: str | None = None
    executive_summary: str
    size_bytes: int
    generated_at: datetime


class ReportDetailRead(ReportSummaryRead):
    """Full persisted structured JSON report payload."""

    payload: dict[str, Any]


class ResearchExecuteRequest(BaseModel):
    """Unified payload for POST /api/v1/research/execute."""

    research_type: ResearchType
    query: str | None = Field(default=None, max_length=500)
    company: str | None = Field(default=None, max_length=200)
    company_id: int | None = Field(default=None, ge=1)
    companies: list[str] = Field(default_factory=list, max_length=5)
    event_id: int | None = Field(default=None, ge=1)
    sector: str | None = Field(default=None, max_length=128)
    series_ids: list[str] = Field(default_factory=list, max_length=10)
    period: ResearchPeriod | None = "last_30_days"
    since: datetime | None = None
    until: datetime | None = None
    dimensions: list[str] = Field(default_factory=list, max_length=15)
    report_type: ReportType | None = None
    answer_style: AnswerStyle = "detailed"
    use_llm: bool = False


class ResearchExecuteResponse(BaseModel):
    """Typed envelope returned by POST /api/v1/research/execute."""

    status: Literal[
        "completed",
        "completed_with_limitations",
        "ambiguous_company",
        "not_found",
        "insufficient_evidence",
    ]
    research_type: ResearchType
    plan: dict[str, Any]
    data: dict[str, Any]
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    llm_synthesis: dict[str, Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    disclaimer: str
