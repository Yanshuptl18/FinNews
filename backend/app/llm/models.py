"""Typed data contracts for cloud LLM calls and structured grounded research answers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

AnswerStyle = Literal[
    "concise",
    "detailed",
    "technical",
    "executive_brief",
    "comparison",
    "timeline",
    "risk_analysis",
]

ClaimType = Literal[
    "verified_evidence",
    "publisher_reported_claim",
    "model_interpretation",
    "hypothetical_scenario",
    "missing_information",
]

ClaimVerificationStatus = Literal[
    "verified",
    "unsupported",
    "invalid_reference",
]

AnswerStatus = Literal[
    "grounded",
    "grounded_with_limitations",
    "evidence_only_insufficient",
    "evidence_only_unavailable",
    "evidence_only_quota_exceeded",
    "evidence_only_billing_required",
    "evidence_only_provider_error",
    "rejected_unverified_claims",
]


@dataclass(frozen=True)
class TokenUsage:
    """Measured token usage returned by the cloud API (None when omitted by provider)."""

    prompt_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


@dataclass(frozen=True)
class LLMGenerationRequest:
    """Bounded text or structured JSON generation request."""

    system_instruction: str
    user_prompt: str
    temperature: float = 0.1
    max_output_tokens: int = 1200
    response_schema: dict[str, object] | None = None


@dataclass(frozen=True)
class LLMGenerationResponse:
    """Raw text output, finish status, and measured token usage from provider."""

    text: str
    provider_name: str
    model_name: str
    finish_reason: str | None = None
    usage: TokenUsage = field(default_factory=TokenUsage)
    truncated: bool = False


class GroundedClaimDraft(BaseModel):
    """Claim produced by the LLM referencing supplied evidence IDs only."""

    claim_id: str = Field(min_length=1, max_length=32)
    claim_text: str = Field(min_length=1, max_length=1000)
    claim_type: ClaimType
    evidence_ids: list[str] = Field(default_factory=list, max_length=10)


class FinancialMetricItem(BaseModel):
    """Structured financial metric preserving currency, unit, period, and source."""

    metric_name: str = Field(min_length=1, max_length=120)
    value: str = Field(min_length=1, max_length=80)
    currency: str | None = Field(default=None, max_length=24)
    unit: str | None = Field(default=None, max_length=48)
    reporting_period: str | None = Field(default=None, max_length=64)
    evidence_ids: list[str] = Field(default_factory=list, max_length=5)


class ModelStructuredAnswer(BaseModel):
    """Strict schema independently validated with Pydantic after Gemini responds."""

    answer: str = Field(min_length=1, max_length=6000)
    executive_summary: str = Field(min_length=1, max_length=1200)
    key_findings: list[GroundedClaimDraft] = Field(default_factory=list, max_length=12)
    company_analysis: list[str] = Field(default_factory=list, max_length=10)
    event_analysis: list[str] = Field(default_factory=list, max_length=10)
    financial_metrics: list[FinancialMetricItem] = Field(default_factory=list, max_length=15)
    risks: list[str] = Field(default_factory=list, max_length=10)
    opportunities: list[str] = Field(default_factory=list, max_length=10)
    contradictions_summary: list[str] = Field(default_factory=list, max_length=10)
    limitations: list[str] = Field(default_factory=list, max_length=10)


class VerifiedClaimRecord(BaseModel):
    """Server-verified claim mapped exclusively to valid current-request evidence IDs."""

    claim_id: str
    claim_text: str
    claim_type: ClaimType
    evidence_ids: list[str] = Field(default_factory=list)
    verification_status: ClaimVerificationStatus
    validation_explanation: str


class ServerCitationRecord(BaseModel):
    """Server-validated citation built exclusively from persisted DB records."""

    citation_id: str
    evidence_id: str
    document_id: int
    chunk_id: int
    title: str
    publisher: str
    source_url: str
    published_at: datetime | None = None
    retrieved_at: datetime
    content_type: str
    source_completeness: str
    chunk_index: int
