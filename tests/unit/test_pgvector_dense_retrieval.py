"""Regression tests for PostgreSQL pgvector dense retrieval, ordering, RRF, and provenance."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from unittest.mock import MagicMock

from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.dialects.postgresql import psycopg as pg_psycopg

from app.knowledge.retrieval.dense import search_dense_by_vector
from app.knowledge.retrieval.hybrid import fuse_rrf, search_hybrid
from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit, RetrievalFilters
from app.knowledge.retrieval.sparse import search_sparse_bm25
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.knowledge import DEFAULT_EMBEDDING_DIMENSIONS, DocumentChunk, EmbeddingCache

DIMS = DEFAULT_EMBEDDING_DIMENSIONS


def _unit_vector(dim_index: int = 0) -> list[float]:
    vec = [0.0] * DIMS
    vec[dim_index] = 1.0
    return vec


def _make_chunk_row(
    *,
    chunk_id: int,
    doc_id: int,
    distance: float,
    source_name: str = "rss",
) -> tuple[DocumentChunk, Document, str, float]:
    now = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
    doc = Document(
        id=doc_id,
        source_id=1,
        document_type="news_article",
        title=f"Financial Report {doc_id}",
        snippet=f"Snippet for document {doc_id}",
        original_url=f"https://example.com/news/{doc_id}",
        canonical_url=f"https://example.com/news/{doc_id}",
        publisher="Example Press",
        language="en",
        published_at=now,
        ingested_at=now,
        content_hash=f"hash-{doc_id}",
        content_completeness="snippet_only",
    )
    chunk = DocumentChunk(
        id=chunk_id,
        document_id=doc_id,
        chunk_index=0,
        chunking_version="chunk-v1",
        chunk_text=f"Chunk text {chunk_id} about quarterly earnings.",
        chunk_hash=f"chash-{chunk_id}",
        token_count=7,
        character_count=42,
        content_type="snippet_only",
        content_start_offset=0,
        content_end_offset=42,
        embedding=_unit_vector(0),
        embedding_model="gemini-embedding-001",
        embedding_dimensions=DIMS,
        embedding_status="completed",
    )
    return (chunk, doc, source_name, distance)


def _mock_pg_session(rows: list[Any]) -> tuple[MagicMock, list[Any]]:
    captured_stmts: list[Any] = []
    session = MagicMock()
    bind = MagicMock()
    bind.dialect.name = "postgresql"
    session.get_bind.return_value = bind

    def _execute(stmt: Any) -> Any:
        captured_stmts.append(stmt)
        result = MagicMock()
        result.all.return_value = rows
        return result

    session.execute.side_effect = _execute
    return session, captured_stmts


def test_vector_column_preserves_pgvector_base_type_and_ddl() -> None:
    for model in (DocumentChunk, EmbeddingCache):
        col_type = model.__table__.c.embedding.type
        assert col_type.compile(dialect=postgresql.dialect()) == f"VECTOR({DIMS})"
        assert col_type.compile(dialect=sqlite.dialect()) == "JSON"

    # Regression check for the Render production crash:
    # `DocumentChunk.embedding.cosine_distance(...)` MUST exist on the base type comparator.
    expr = DocumentChunk.embedding.cosine_distance(_unit_vector(0))  # type: ignore[union-attr]
    compiled = str(expr.compile(dialect=pg_psycopg.dialect()))
    assert "<=>" in compiled
    assert "CAST(" not in compiled.upper()


def test_postgresql_dense_query_construction_ordering_and_filters() -> None:
    session, captured = _mock_pg_session(
        [
            _make_chunk_row(chunk_id=10, doc_id=100, distance=0.05),
            _make_chunk_row(chunk_id=20, doc_id=200, distance=0.25),
        ]
    )
    since_dt = datetime(2026, 12, 1, tzinfo=UTC)
    res = search_dense_by_vector(
        session,
        query="quarterly earnings",
        query_vector=_unit_vector(0),
        expected_dimensions=DIMS,
        top_k=5,
        embedding_model="gemini-embedding-001",
        filters=RetrievalFilters(
            source_names=("rss",),
            publishers=("Example Press",),
            since=since_dt,
            company_ids=(42,),
            event_types=("earnings",),
            content_types=("snippet_only",),
        ),
    )

    # First statement enables pgvector 0.8+ iterative HNSW scan for filtered queries.
    assert len(captured) == 2
    assert "hnsw.iterative_scan" in str(captured[0])
    sql = str(captured[1].compile(dialect=pg_psycopg.dialect()))
    assert "<=>" in sql
    assert "ORDER BY distance ASC, document_chunks.id ASC" in sql
    assert "LIMIT" in sql
    assert "document_chunks.embedding_model =" in sql
    assert "data_sources.name IN" in sql
    assert "documents.publisher IN" in sql
    assert "documents.published_at >=" in sql
    assert "document_entities" in sql
    assert "event_documents" in sql
    assert "document_chunks.content_type IN" in sql
    assert "CAST(document_chunks.embedding" not in sql

    assert res.mode == "dense"
    assert res.degraded is False
    assert res.backend_info["dialect"] == "postgresql"
    assert res.backend_info["index_type"] == "hnsw_cosine"
    assert res.backend_info["dimensions"] == DIMS
    assert [h.provenance.chunk_id for h in res.hits] == [10, 20]
    assert [h.dense_rank for h in res.hits] == [1, 2]
    assert res.hits[0].dense_score == 0.95
    assert res.hits[0].score == 0.95
    assert res.hits[1].dense_score == 0.75


def test_postgresql_dense_similarity_clamping_and_provenance() -> None:
    session, _ = _mock_pg_session(
        [
            _make_chunk_row(chunk_id=1, doc_id=11, distance=-0.01, source_name="sec_edgar"),
            _make_chunk_row(chunk_id=2, doc_id=22, distance=2.5, source_name="gdelt"),
        ]
    )
    res = search_dense_by_vector(
        session,
        query="filing",
        query_vector=_unit_vector(1),
        expected_dimensions=DIMS,
        top_k=5,
    )
    assert res.hits[0].dense_score == 1.0
    assert res.hits[1].dense_score == -1.0

    prov = res.hits[0].provenance
    assert prov.chunk_id == 1
    assert prov.document_id == 11
    assert prov.chunk_index == 0
    assert prov.chunking_version == "chunk-v1"
    assert prov.chunk_text == "Chunk text 1 about quarterly earnings."
    assert prov.content_type == "snippet_only"
    assert prov.content_start_offset == 0
    assert prov.content_end_offset == 42
    assert prov.title == "Financial Report 11"
    assert prov.publisher == "Example Press"
    assert prov.source_name == "sec_edgar"
    assert prov.original_url == "https://example.com/news/11"
    assert prov.published_at == datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
    assert prov.ingested_at == datetime(2026, 12, 29, 10, 0, tzinfo=UTC)


def test_postgresql_dense_empty_results() -> None:
    session, captured = _mock_pg_session([])
    res = search_dense_by_vector(
        session,
        query="no matching chunks",
        query_vector=_unit_vector(0),
        expected_dimensions=DIMS,
        top_k=5,
    )
    assert len(captured) == 1
    assert res.mode == "dense"
    assert res.hits == []
    assert res.degraded is False


def test_hybrid_falls_back_gracefully_on_dense_exception_and_keeps_bm25() -> None:
    session = MagicMock()
    bind = MagicMock()
    bind.dialect.name = "postgresql"
    session.get_bind.return_value = bind

    # Simulate dense query error while BM25 still returns empty cleanly.
    def _exec(stmt: Any) -> Any:
        sql = str(stmt)
        if "document_chunks.embedding <=>" in sql or "<=>" in sql:
            raise RuntimeError("simulated pgvector error")
        res = MagicMock()
        res.one.return_value = (0, 0)
        return res

    session.execute.side_effect = _exec

    hybrid = search_hybrid(
        session,
        query="inflation rates",
        query_vector=_unit_vector(0),
        expected_dimensions=DIMS,
        top_k=5,
    )
    assert hybrid.mode == "sparse_only_fallback"
    assert hybrid.degraded is True
    assert hybrid.degraded_reason is not None
    assert "simulated pgvector error" in hybrid.degraded_reason
    assert hybrid.hits == []

    # Direct BM25 call on empty corpus still works cleanly.
    sparse = search_sparse_bm25(session, query="inflation rates", top_k=5)
    assert sparse.mode == "sparse_bm25"
    assert sparse.hits == []


def test_hybrid_rrf_combines_pg_dense_and_sparse_hits() -> None:
    now = datetime(2026, 12, 29, 10, 0, tzinfo=UTC)
    prov1 = ChunkProvenance(
        chunk_id=1,
        document_id=10,
        chunk_index=0,
        chunking_version="chunk-v1",
        chunk_text="alpha",
        content_type="snippet_only",
        content_start_offset=0,
        content_end_offset=5,
        title="Doc 10",
        publisher="Pub",
        source_name="rss",
        original_url="https://example.com/10",
        published_at=now,
        ingested_at=now,
    )
    prov2 = replace(prov1, chunk_id=2, document_id=20, title="Doc 20")
    dense_hits = [
        RankedChunkHit(provenance=prov1, score=0.92, dense_score=0.92, dense_rank=1),
        RankedChunkHit(provenance=prov2, score=0.81, dense_score=0.81, dense_rank=2),
    ]
    sparse_hits = [
        RankedChunkHit(
            provenance=prov2, score=3.1, sparse_score=3.1, sparse_rank=1, matched_terms=("fed",)
        )
    ]
    fused = fuse_rrf(dense_hits=dense_hits, sparse_hits=sparse_hits, rrf_k=60, top_k=5)
    assert [h.provenance.chunk_id for h in fused] == [2, 1]
    assert fused[0].dense_rank == 2 and fused[0].sparse_rank == 1
    assert fused[1].dense_rank == 1 and fused[1].sparse_rank is None
    # Confirm DataSource table name assumption used in filter SQL stays valid.
    assert DataSource.__tablename__ == "data_sources"
