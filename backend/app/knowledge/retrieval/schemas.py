"""Shared typed schemas for dense, sparse BM25, and hybrid RRF retrieval."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class RetrievalFilters:
    """Optional provenance, entity, event, and time filters applied to retrieval."""

    company_ids: tuple[int, ...] = ()
    event_types: tuple[str, ...] = ()
    source_names: tuple[str, ...] = ()
    publishers: tuple[str, ...] = ()
    since: datetime | None = None
    until: datetime | None = None
    content_types: tuple[str, ...] = ()


@dataclass(frozen=True)
class ChunkProvenance:
    """Full source provenance preserved on every retrieved chunk."""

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
    published_at: datetime | None
    ingested_at: datetime


@dataclass(frozen=True)
class RankedChunkHit:
    """Single retrieved chunk with explainable component scores and ranks."""

    provenance: ChunkProvenance
    score: float
    dense_score: float | None = None
    dense_rank: int | None = None
    sparse_score: float | None = None
    sparse_rank: int | None = None
    matched_terms: tuple[str, ...] = ()


@dataclass
class RetrievalResponseData:
    """Output container carrying hits, timing, mode, and degraded-mode status."""

    query: str
    mode: str
    hits: list[RankedChunkHit] = field(default_factory=list)
    latency_ms: float = 0.0
    degraded: bool = False
    degraded_reason: str | None = None
    backend_info: dict[str, Any] = field(default_factory=dict)
