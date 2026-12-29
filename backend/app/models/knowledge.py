"""Knowledge base, embedding cache, and SQL-backed BM25 inverted index ORM models."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

DEFAULT_EMBEDDING_DIMENSIONS = 768

# Native pgvector `vector(768)` base type (exposes `cosine_distance` comparator);
# portable JSON float array variant for isolated SQLite tests.
VECTOR_TYPE: Any = Vector(DEFAULT_EMBEDDING_DIMENSIONS).with_variant(JSON(), "sqlite")


def _utc_now() -> datetime:
    return datetime.now(UTC)


ALLOWED_EMBEDDING_STATUSES = ("pending", "completed", "failed", "skipped")


class DocumentChunk(Base):
    """Provenance-preserving text chunk linked to a Phase 2 Document."""

    __tablename__ = "document_chunks"
    __table_args__ = (
        CheckConstraint(
            "embedding_status IN ('pending', 'completed', 'failed', 'skipped')",
            name="embedding_status_valid",
        ),
        CheckConstraint(
            "content_type IN ('metadata_only', 'snippet_only', 'permitted_full_text')",
            name="content_type_valid",
        ),
        UniqueConstraint(
            "document_id",
            "chunking_version",
            "chunk_index",
            name="uq_doc_chunks_doc_ver_idx",
        ),
        Index("ix_document_chunks_document_id", "document_id"),
        Index("ix_document_chunks_chunk_hash", "chunk_hash"),
        Index("ix_document_chunks_embedding_status", "embedding_status"),
        Index("ix_document_chunks_chunk_index", "chunk_index"),
        Index(
            "ix_document_chunks_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunking_version: Mapped[str] = mapped_column(String(32), nullable=False, default="chunk-v1")
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False)
    character_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(32), nullable=False)
    content_start_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    content_end_offset: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embedding: Mapped[list[float] | None] = mapped_column(VECTOR_TYPE, nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(128), nullable=True)
    embedding_dimensions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    embedding_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    embedding_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class EmbeddingCache(Base):
    """Reusable embedding cache preventing redundant cloud API quota consumption."""

    __tablename__ = "embedding_cache"
    __table_args__ = (
        UniqueConstraint(
            "content_hash",
            "embedding_model",
            "dimensions",
            name="uq_embedding_cache_hash_model_dims",
        ),
        Index("ix_embedding_cache_last_used_at", "last_used_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    embedding_model: Mapped[str] = mapped_column(String(128), nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(VECTOR_TYPE, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    last_used_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class Bm25Term(Base):
    """Corpus-level document frequency table powering genuine SQL-backed Okapi BM25."""

    __tablename__ = "bm25_terms"

    term: Mapped[str] = mapped_column(String(128), primary_key=True)
    doc_freq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class Bm25Posting(Base):
    """Per-chunk term frequency posting powering genuine SQL-backed Okapi BM25."""

    __tablename__ = "bm25_postings"
    __table_args__ = (Index("ix_bm25_postings_chunk_id", "chunk_id"),)

    term: Mapped[str] = mapped_column(
        ForeignKey("bm25_terms.term", ondelete="CASCADE"), primary_key=True
    )
    chunk_id: Mapped[int] = mapped_column(
        ForeignKey("document_chunks.id", ondelete="CASCADE"), primary_key=True
    )
    term_freq: Mapped[int] = mapped_column(Integer, nullable=False)
