"""Create Phase 4 knowledge base, pgvector embeddings, cache, and BM25 tables.

Revision ID: 0003_create_knowledge_base_schema
Revises: 0002_create_intelligence_schema
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

from alembic import op

revision: str = "0003_create_knowledge_base_schema"
down_revision: str | None = "0002_create_intelligence_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EMBEDDING_DIMENSIONS = 768
VECTOR_TYPE = sa.JSON().with_variant(Vector(EMBEDDING_DIMENSIONS), "postgresql")


def upgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    if is_postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column(
            "chunking_version",
            sa.String(length=32),
            nullable=False,
            server_default="chunk-v1",
        ),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("chunk_hash", sa.String(length=64), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("character_count", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(length=32), nullable=False),
        sa.Column("content_start_offset", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("content_end_offset", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("embedding", VECTOR_TYPE, nullable=True),
        sa.Column("embedding_model", sa.String(length=128), nullable=True),
        sa.Column("embedding_dimensions", sa.Integer(), nullable=True),
        sa.Column(
            "embedding_status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("embedding_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "embedding_status IN ('pending', 'completed', 'failed', 'skipped')",
            name=op.f("ck_document_chunks_embedding_status_valid"),
        ),
        sa.CheckConstraint(
            "content_type IN ('metadata_only', 'snippet_only', 'permitted_full_text')",
            name=op.f("ck_document_chunks_content_type_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_chunks_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_chunks")),
        sa.UniqueConstraint(
            "document_id",
            "chunking_version",
            "chunk_index",
            name="uq_doc_chunks_doc_ver_idx",
        ),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])
    op.create_index("ix_document_chunks_chunk_hash", "document_chunks", ["chunk_hash"])
    op.create_index("ix_document_chunks_embedding_status", "document_chunks", ["embedding_status"])
    op.create_index("ix_document_chunks_chunk_index", "document_chunks", ["chunk_index"])

    if is_postgres:
        op.create_index(
            "ix_document_chunks_embedding_hnsw",
            "document_chunks",
            ["embedding"],
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
            postgresql_with={"m": 16, "ef_construction": 64},
        )

    op.create_table(
        "embedding_cache",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("embedding_model", sa.String(length=128), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column("embedding", VECTOR_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_embedding_cache")),
        sa.UniqueConstraint(
            "content_hash",
            "embedding_model",
            "dimensions",
            name="uq_embedding_cache_hash_model_dims",
        ),
    )
    op.create_index("ix_embedding_cache_last_used_at", "embedding_cache", ["last_used_at"])

    op.create_table(
        "bm25_terms",
        sa.Column("term", sa.String(length=128), nullable=False),
        sa.Column("doc_freq", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("term", name=op.f("pk_bm25_terms")),
    )

    op.create_table(
        "bm25_postings",
        sa.Column("term", sa.String(length=128), nullable=False),
        sa.Column("chunk_id", sa.Integer(), nullable=False),
        sa.Column("term_freq", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["term"],
            ["bm25_terms.term"],
            name=op.f("fk_bm25_postings_term_bm25_terms"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["document_chunks.id"],
            name=op.f("fk_bm25_postings_chunk_id_document_chunks"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("term", "chunk_id", name=op.f("pk_bm25_postings")),
    )
    op.create_index("ix_bm25_postings_chunk_id", "bm25_postings", ["chunk_id"])


def downgrade() -> None:
    bind = op.get_bind()
    is_postgres = bind.dialect.name == "postgresql"

    op.drop_index("ix_bm25_postings_chunk_id", table_name="bm25_postings")
    op.drop_table("bm25_postings")
    op.drop_table("bm25_terms")
    op.drop_index("ix_embedding_cache_last_used_at", table_name="embedding_cache")
    op.drop_table("embedding_cache")
    if is_postgres:
        op.drop_index("ix_document_chunks_embedding_hnsw", table_name="document_chunks")
    op.drop_index("ix_document_chunks_chunk_index", table_name="document_chunks")
    op.drop_index("ix_document_chunks_embedding_status", table_name="document_chunks")
    op.drop_index("ix_document_chunks_chunk_hash", table_name="document_chunks")
    op.drop_index("ix_document_chunks_document_id", table_name="document_chunks")
    op.drop_table("document_chunks")
