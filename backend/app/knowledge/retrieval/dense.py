"""Dense vector retrieval backed by PostgreSQL pgvector cosine distance.

On PostgreSQL, cosine distance (`<=>`) runs natively inside SQL and uses the
HNSW index (`vector_cosine_ops`) when beneficial. On SQLite (used exclusively
for isolated CI integration tests), exact Python cosine similarity is computed
and transparently tagged via `backend_info["dialect"]`.
"""

from __future__ import annotations

import math
import time
from typing import Any

from sqlalchemy import ColumnElement, select, text
from sqlalchemy.orm import Session

from app.knowledge.embeddings.base import BaseEmbeddingProvider, validate_embedding_vector
from app.knowledge.retrieval.schemas import (
    ChunkProvenance,
    RankedChunkHit,
    RetrievalFilters,
    RetrievalResponseData,
)
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.intelligence import DocumentEntity, Event, EventDocument
from app.models.knowledge import DocumentChunk


def build_retrieval_conditions(filters: RetrievalFilters) -> list[ColumnElement[bool]]:
    """Build SQL filter conditions for company, event, source, publisher, and date."""
    conditions: list[ColumnElement[bool]] = []
    if filters.source_names:
        normalized_sources = [name.strip().lower() for name in filters.source_names if name.strip()]
        if normalized_sources:
            conditions.append(DataSource.name.in_(normalized_sources))
    if filters.publishers:
        conditions.append(Document.publisher.in_(filters.publishers))
    if filters.since is not None:
        conditions.append(Document.published_at >= filters.since)
    if filters.until is not None:
        conditions.append(Document.published_at <= filters.until)
    if filters.content_types:
        conditions.append(DocumentChunk.content_type.in_(filters.content_types))
    if filters.company_ids:
        company_subq = (
            select(DocumentEntity.document_id)
            .where(
                DocumentEntity.company_id.in_(filters.company_ids),
                DocumentEntity.resolution_status == "resolved",
            )
            .scalar_subquery()
        )
        conditions.append(Document.id.in_(company_subq))
    if filters.event_types:
        normalized_events = [et.strip().lower() for et in filters.event_types if et.strip()]
        if normalized_events:
            event_subq = (
                select(EventDocument.document_id)
                .join(Event, EventDocument.event_id == Event.id)
                .where(Event.event_type.in_(normalized_events))
                .scalar_subquery()
            )
            conditions.append(Document.id.in_(event_subq))

    return conditions


def _build_provenance(
    chunk: DocumentChunk,
    doc: Document,
    source_name: str,
) -> ChunkProvenance:
    return ChunkProvenance(
        chunk_id=chunk.id,
        document_id=doc.id,
        chunk_index=chunk.chunk_index,
        chunking_version=chunk.chunking_version,
        chunk_text=chunk.chunk_text,
        content_type=chunk.content_type,
        content_start_offset=chunk.content_start_offset,
        content_end_offset=chunk.content_end_offset,
        title=doc.title,
        publisher=doc.publisher,
        source_name=source_name,
        original_url=doc.original_url,
        published_at=doc.published_at,
        ingested_at=doc.ingested_at,
    )


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    dot = 0.0
    norm_l = 0.0
    norm_r = 0.0
    for a, b in zip(left, right, strict=True):
        dot += a * b
        norm_l += a * a
        norm_r += b * b
    if norm_l == 0.0 or norm_r == 0.0:
        return 0.0
    return dot / (math.sqrt(norm_l) * math.sqrt(norm_r))


def search_dense_by_vector(
    session: Session,
    *,
    query: str,
    query_vector: list[float],
    expected_dimensions: int,
    top_k: int = 10,
    filters: RetrievalFilters | None = None,
    embedding_model: str | None = None,
) -> RetrievalResponseData:
    """Execute dense cosine similarity retrieval against stored chunk vectors."""
    start = time.perf_counter()
    validated = validate_embedding_vector(
        query_vector,
        expected_dimensions=expected_dimensions,
        normalize_l2=True,
    )
    active_filters = filters or RetrievalFilters()
    bound = session.get_bind()
    dialect = bound.dialect.name if bound is not None else "unknown"

    base_stmt = (
        select(DocumentChunk, Document, DataSource.name)
        .join(Document, DocumentChunk.document_id == Document.id)
        .join(DataSource, Document.source_id == DataSource.id)
        .where(
            DocumentChunk.embedding_status == "completed",
            DocumentChunk.embedding.is_not(None),
            DocumentChunk.embedding_dimensions == expected_dimensions,
        )
    )
    filter_conditions = build_retrieval_conditions(active_filters)
    if embedding_model:
        base_stmt = base_stmt.where(DocumentChunk.embedding_model == embedding_model)
    if filter_conditions:
        base_stmt = base_stmt.where(*filter_conditions)

    hits: list[RankedChunkHit] = []
    if dialect == "postgresql":
        # Enable pgvector 0.8+ iterative HNSW scan when selective WHERE filters are active
        # so filtered queries do not under-recall below default ef_search=40.
        if filter_conditions:
            session.execute(text("SET LOCAL hnsw.iterative_scan = 'relaxed_order'"))
        distance_expr: Any = DocumentChunk.embedding.cosine_distance(validated).label("distance")  # type: ignore[union-attr]
        pg_stmt = (
            select(DocumentChunk, Document, DataSource.name, distance_expr)
            .join(Document, DocumentChunk.document_id == Document.id)
            .join(DataSource, Document.source_id == DataSource.id)
            .where(
                DocumentChunk.embedding_status == "completed",
                DocumentChunk.embedding.is_not(None),
                DocumentChunk.embedding_dimensions == expected_dimensions,
            )
        )
        if embedding_model:
            pg_stmt = pg_stmt.where(DocumentChunk.embedding_model == embedding_model)
        if filter_conditions:
            pg_stmt = pg_stmt.where(*filter_conditions)
        pg_rows: Any = session.execute(
            pg_stmt.order_by(distance_expr.asc(), DocumentChunk.id.asc()).limit(top_k)
        ).all()
        for rank_idx, (chunk, doc, source_name, distance) in enumerate(pg_rows, start=1):
            similarity = round(max(-1.0, min(1.0, 1.0 - float(distance))), 6)
            hits.append(
                RankedChunkHit(
                    provenance=_build_provenance(chunk, doc, source_name),
                    score=similarity,
                    dense_score=similarity,
                    dense_rank=rank_idx,
                )
            )
    else:
        # Isolated SQLite test dialect fallback (exact cosine similarity in Python).
        rows_sqlite = session.execute(base_stmt).all()
        scored: list[tuple[float, int, DocumentChunk, Document, str]] = []
        for chunk, doc, source_name in rows_sqlite:
            if not isinstance(chunk.embedding, list) or len(chunk.embedding) != expected_dimensions:
                continue
            sim = _cosine_similarity(validated, [float(v) for v in chunk.embedding])
            scored.append((sim, chunk.id, chunk, doc, source_name))
        scored.sort(key=lambda item: (-item[0], item[1]))
        for rank_idx, (sim, _cid, chunk, doc, source_name) in enumerate(
            scored[:top_k], start=1
        ):
            rounded = round(sim, 6)
            hits.append(
                RankedChunkHit(
                    provenance=_build_provenance(chunk, doc, source_name),
                    score=rounded,
                    dense_score=rounded,
                    dense_rank=rank_idx,
                )
            )

    latency_ms = round((time.perf_counter() - start) * 1000, 2)
    return RetrievalResponseData(
        query=query,
        mode="dense",
        hits=hits,
        latency_ms=latency_ms,
        backend_info={
            "dialect": dialect,
            "vector_metric": "cosine_similarity",
            "index_type": "hnsw_cosine" if dialect == "postgresql" else "exact_sqlite_test",
            "dimensions": expected_dimensions,
            "embedding_model": embedding_model,
        },
    )


def search_dense(
    session: Session,
    *,
    query: str,
    embedding_provider: BaseEmbeddingProvider,
    top_k: int = 10,
    filters: RetrievalFilters | None = None,
) -> RetrievalResponseData:
    """Embed query via configured cloud provider and run dense similarity retrieval."""
    query_vector = embedding_provider.embed_text(query)
    return search_dense_by_vector(
        session,
        query=query,
        query_vector=query_vector,
        expected_dimensions=embedding_provider.dimensions,
        top_k=top_k,
        filters=filters,
        embedding_model=embedding_provider.model_name,
    )
