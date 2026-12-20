"""Pydantic schemas for Phase 5 Advanced RAG, evidence, contradictions, and citations."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RagQueryRequest(BaseModel):
    """Validated query payload for Phase 5 RAG endpoints."""

    query: str = Field(min_length=1, max_length=500)
    candidate_k: int = Field(default=25, ge=1, le=50)
    evidence_limit: int = Field(default=8, ge=1, le=20)
    max_chunks_per_document: int = Field(default=2, ge=1, le=5)
    rrf_k: int | None = Field(default=None, ge=1, le=500)
    company_ids: list[int] = Field(default_factory=list, max_length=20)
    event_types: list[str] = Field(default_factory=list, max_length=20)
    source_names: list[str] = Field(default_factory=list, max_length=20)
    publishers: list[str] = Field(default_factory=list, max_length=20)
    content_types: list[str] = Field(default_factory=list, max_length=5)
    since: datetime | None = None
    until: datetime | None = None
    infer_company_filter: bool = False


class SubQueryRead(BaseModel):
    subquery_id: str
    query_text: str
    parent_query: str
    company_id: int | None = None
    company_label: str | None = None
    aspect: str | None = None


class PreparedAdvancedQueryRead(BaseModel):
    original_query: str
    normalized_query: str
    primary_intent: str
    secondary_intents: list[str] = Field(default_factory=list)
    matched_signals: list[str] = Field(default_factory=list)
    resolved_company_ids: list[int] = Field(default_factory=list)
    resolved_tickers: list[str] = Field(default_factory=list)
    ambiguous_entities: list[str] = Field(default_factory=list)
    detected_event_types: list[str] = Field(default_factory=list)
    source_hints: list[str] = Field(default_factory=list)
    temporal_period_label: str | None = None
    since: datetime | None = None
    until: datetime | None = None
    subqueries: list[SubQueryRead] = Field(default_factory=list)


class SelectedEvidenceRead(BaseModel):
    evidence_id: str
    document_id: int
    chunk_id: int
    chunk_index: int
    title: str
    chunk_text: str
    company_ids: list[int] = Field(default_factory=list)
    event_ids: list[int] = Field(default_factory=list)
    publisher: str
    source_name: str
    original_url: str
    published_at: datetime | None = None
    ingested_at: datetime
    content_type: str
    source_completeness: str
    retrieval_score: float
    dense_score: float | None = None
    dense_rank: int | None = None
    sparse_score: float | None = None
    sparse_rank: int | None = None
    rerank_score: float
    rerank_components: dict[str, float] = Field(default_factory=dict)
    relevance_explanation: str
    preserves_contradiction: bool = False


class EventCorroborationGroupRead(BaseModel):
    event_id: int
    publishers: list[str]
    document_ids: list[int]
    has_possible_syndication: bool


class CorroborationRead(BaseModel):
    label: str
    total_documents: int
    distinct_publishers: int
    independent_source_estimate: int
    syndicated_count: int
    event_groups: list[EventCorroborationGroupRead] = Field(default_factory=list)
    explanation: str


class ContradictionCandidateRead(BaseModel):
    label: str
    metric_or_topic: str
    claim_a_document_id: int
    claim_a_chunk_id: int
    claim_a_publisher: str
    claim_a_published_at: datetime | None = None
    claim_a_excerpt: str
    claim_b_document_id: int
    claim_b_chunk_id: int
    claim_b_publisher: str
    claim_b_published_at: datetime | None = None
    claim_b_excerpt: str
    strength: float | None = None
    explanation: str


class ValidatedCitationRead(BaseModel):
    citation_id: str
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


class CitationValidationItemRead(BaseModel):
    citation_id: str
    document_id: int
    chunk_id: int
    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    citation: ValidatedCitationRead | None = None


class CitationValidationResponse(BaseModel):
    total_checked: int
    valid_count: int
    invalid_count: int
    validity_rate: float
    results: list[CitationValidationItemRead] = Field(default_factory=list)


class CitationInputSchema(BaseModel):
    citation_id: str = Field(min_length=1, max_length=64)
    document_id: int = Field(ge=1)
    chunk_id: int = Field(ge=1)
    source_url: str | None = Field(default=None, max_length=2048)
    content_type: str | None = Field(default=None, max_length=32)


class CitationsValidateRequest(BaseModel):
    citations: list[CitationInputSchema] = Field(min_length=1, max_length=50)


class ContradictionClaimInput(BaseModel):
    document_id: int = Field(ge=1)
    chunk_id: int = Field(ge=1)
    publisher: str = Field(min_length=1, max_length=255)
    published_at: datetime | None = None
    text: str = Field(min_length=1, max_length=4000)
    company_ids: list[int] = Field(default_factory=list, max_length=10)


class ContradictionsDetectRequest(BaseModel):
    claims: list[ContradictionClaimInput] = Field(min_length=2, max_length=20)
    relative_tolerance: float = Field(default=0.05, ge=0.0, le=0.5)


class SufficiencyRead(BaseModel):
    status: str
    score: float
    explanation: str
    missing_information: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class StageTimingsRead(BaseModel):
    query_preparation_ms: float
    dense_retrieval_ms: float
    sparse_retrieval_ms: float
    fusion_ms: float
    reranking_ms: float
    evidence_selection_ms: float
    citation_validation_ms: float
    contradiction_detection_ms: float
    total_ms: float


class RagPipelineResponse(BaseModel):
    """Structured evidence & citation response (NO LLM-generated answers)."""

    note: str = (
        "Phase 5 returns verified evidence, citations, contradictions, and sufficiency only. "
        "Cloud LLM answer synthesis is planned for Phase 6."
    )
    query_understanding: PreparedAdvancedQueryRead
    retrieval_mode: str
    degraded: bool
    degraded_reason: str | None = None
    candidate_count: int
    evidence: list[SelectedEvidenceRead] = Field(default_factory=list)
    corroboration: CorroborationRead
    contradictions: list[ContradictionCandidateRead] = Field(default_factory=list)
    citation_validation: CitationValidationResponse
    sufficiency: SufficiencyRead
    timings: StageTimingsRead


class RagStatusResponse(BaseModel):
    """Operational metrics and readiness snapshot for Phase 5 RAG pipeline."""

    phase: str
    llm_answer_generation_enabled: bool
    embedding_configured: bool
    embedding_status_detail: str
    metrics: dict[str, Any]
    rerank_weights: dict[str, float]
