"""Pydantic schemas for Phase 4 knowledge-base indexing and hybrid retrieval APIs."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DocumentChunkRead(BaseModel):
    """Public metadata for a single document chunk (excludes raw float vectors)."""

    id: int
    document_id: int
    chunk_index: int
    chunking_version: str
    chunk_text: str
    chunk_hash: str
    token_count: int
    character_count: int
    content_type: str
    content_start_offset: int
    content_end_offset: int
    embedding_model: str | None = None
    embedding_dimensions: int | None = None
    embedding_status: str
    embedding_error: str | None = None
    updated_at: datetime


class KnowledgeIndexRequest(BaseModel):
    """Parameters for triggering bounded knowledge-base indexing."""

    batch_size: int = Field(default=15, ge=1, le=50)
    document_ids: list[int] = Field(default_factory=list, max_length=50)
    retry_failed: bool = False
    force: bool = False
    dry_run: bool = False
    embed: bool = True


class KnowledgeIndexResponse(BaseModel):
    """Execution stats returned by POST /api/v1/knowledge/index."""

    dry_run: bool
    chunking_version: str
    embedding_model: str
    embedding_dimensions: int
    documents_selected: int
    documents_processed: int
    documents_skipped: int
    chunks_created: int
    chunks_updated: int
    cache_hits: int
    embeddings_generated: int
    embeddings_failed: int
    bm25_terms_indexed: int
    errors: list[str] = Field(default_factory=list)


class KnowledgeStatusResponse(BaseModel):
    """Aggregate knowledge-base index, cache, BM25, and embedding provider status."""

    chunking_version: str
    embedding_provider: str
    embedding_model: str
    embedding_dimensions: int
    embedding_configured: bool
    embedding_status_detail: str
    is_indexing: bool
    chunks_total: int
    chunks_embedded: int
    chunks_pending: int
    chunks_failed: int
    embedding_cache_entries: int
    bm25_unique_terms: int
    bm25_postings_total: int


class RetrievalRequest(BaseModel):
    """Validated query payload shared by dense, sparse BM25, and hybrid endpoints."""

    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=10, ge=1, le=50)
    dense_candidates: int = Field(default=25, ge=1, le=100)
    sparse_candidates: int = Field(default=25, ge=1, le=100)
    rrf_k: int | None = Field(default=None, ge=1, le=500)
    company_ids: list[int] = Field(default_factory=list, max_length=20)
    event_types: list[str] = Field(default_factory=list, max_length=20)
    source_names: list[str] = Field(default_factory=list, max_length=20)
    publishers: list[str] = Field(default_factory=list, max_length=20)
    content_types: list[str] = Field(default_factory=list, max_length=5)
    since: datetime | None = None
    until: datetime | None = None
    infer_company_filter: bool = False


class RetrievalHitRead(BaseModel):
    """Single ranked chunk hit preserving provenance and exact component scores."""

    chunk_id: int
    document_id: int
    chunk_index: int
    chunking_version: str
    chunk_text: str
    content_type: str
    content_start_offset: int
    content_end_offset: int
    title: str
    publisher: str
    source_name: str
    original_url: str
    published_at: datetime | None = None
    ingested_at: datetime
    score: float
    dense_score: float | None = None
    dense_rank: int | None = None
    sparse_score: float | None = None
    sparse_rank: int | None = None
    matched_terms: list[str] = Field(default_factory=list)


class PreparedQueryMeta(BaseModel):
    """Deterministic query analysis output (no LLM rewriting)."""

    resolved_company_ids: list[int] = Field(default_factory=list)
    ambiguous_entities: list[str] = Field(default_factory=list)
    detected_event_types: list[str] = Field(default_factory=list)
    source_hints: list[str] = Field(default_factory=list)
    inferred_since: datetime | None = None
    inferred_until: datetime | None = None


class RetrievalResponse(BaseModel):
    """Public response envelope for dense, sparse BM25, and hybrid retrieval."""

    query: str
    mode: str
    total_returned: int
    latency_ms: float
    degraded: bool = False
    degraded_reason: str | None = None
    query_analysis: PreparedQueryMeta
    backend_info: dict[str, Any] = Field(default_factory=dict)
    hits: list[RetrievalHitRead] = Field(default_factory=list)
