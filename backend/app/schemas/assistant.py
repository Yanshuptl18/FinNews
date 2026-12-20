"""Pydantic API schemas for Phase 6 grounded research assistant endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.llm.models import (
    AnswerStatus,
    AnswerStyle,
    FinancialMetricItem,
    ServerCitationRecord,
    VerifiedClaimRecord,
)


class AssistantAnswerRequest(BaseModel):
    """Validated query payload for POST /api/v1/assistant/answer."""

    query: str = Field(min_length=1, max_length=500)
    answer_style: AnswerStyle = "detailed"
    candidate_k: int = Field(default=25, ge=1, le=50)
    evidence_limit: int = Field(default=8, ge=1, le=15)
    company_ids: list[int] = Field(default_factory=list, max_length=20)
    event_types: list[str] = Field(default_factory=list, max_length=20)
    source_names: list[str] = Field(default_factory=list, max_length=20)
    publishers: list[str] = Field(default_factory=list, max_length=20)
    content_types: list[str] = Field(default_factory=list, max_length=5)
    since: datetime | None = None
    until: datetime | None = None


class TokenUsageRead(BaseModel):
    """Measured API token counts (null when not returned by the provider)."""

    prompt_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class AssistantAnswerResponse(BaseModel):
    """Structured, citation-verified research answer (or evidence-only fallback)."""

    answer_status: AnswerStatus
    answer_style: AnswerStyle
    provider_name: str
    model_name: str
    prompt_version: str
    cache_hit: bool
    answer: str | None = None
    executive_summary: str | None = None
    key_findings: list[VerifiedClaimRecord] = Field(default_factory=list)
    company_analysis: list[str] = Field(default_factory=list)
    event_analysis: list[str] = Field(default_factory=list)
    financial_metrics: list[FinancialMetricItem] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    opportunities: list[str] = Field(default_factory=list)
    contradictions_summary: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    citations: list[ServerCitationRecord] = Field(default_factory=list)
    evidence_sufficiency: str
    evidence_count: int
    corroboration_label: str
    retrieval_mode: str
    retrieval_degraded: bool
    usage: TokenUsageRead
    warnings: list[str] = Field(default_factory=list)
    generation_latency_ms: float
    end_to_end_latency_ms: float
    disclaimer: str


class AssistantStatusResponse(BaseModel):
    """Safe readiness and observability snapshot for cloud LLM generation."""

    llm: dict[str, Any]
    metrics: dict[str, Any]
    cache_entries: int
    cache_max_entries: int
    cache_ttl_seconds: int


class AssistantQuotaResponse(BaseModel):
    """Safe quota and zero-cost protection snapshot (no API keys)."""

    provider: str
    model: str
    quota: dict[str, Any]
