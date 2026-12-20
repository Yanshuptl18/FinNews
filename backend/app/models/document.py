"""Normalized financial document ORM model."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import JSON_TYPE, Base

if TYPE_CHECKING:
    from app.models.data_source import DataSource


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Document(Base):
    """Normalized financial news article, announcement, or regulatory filing."""

    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint(
            "content_completeness IN ('metadata_only', 'snippet_only', 'permitted_full_text')",
            name="completeness_valid",
        ),
        UniqueConstraint("source_id", "canonical_url", name="uq_documents_source_canonical_url"),
        Index("ix_documents_canonical_url", "canonical_url"),
        Index("ix_documents_content_hash", "content_hash"),
        Index("ix_documents_published_at", "published_at"),
        Index("ix_documents_document_type", "document_type"),
        Index("ix_documents_publisher", "publisher"),
        Index("ix_documents_source_external_id", "source_id", "external_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    external_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    document_type: Mapped[str] = mapped_column(String(64), nullable=False, default="news_article")
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    original_url: Mapped[str] = mapped_column(Text, nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    publisher: Mapped[str] = mapped_column(String(255), nullable=False)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    content_completeness: Mapped[str] = mapped_column(
        String(32), nullable=False, default="metadata_only"
    )
    permitted_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    license_metadata: Mapped[dict[str, Any]] = mapped_column(
        JSON_TYPE, nullable=False, default=dict
    )
    # Mapped to SQL column "metadata" because `metadata` is reserved on SQLAlchemy Base.
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON_TYPE, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    source: Mapped[DataSource] = relationship(back_populates="documents")
