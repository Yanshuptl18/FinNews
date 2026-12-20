"""Financial intelligence ORM models: entities, events, sentiment, processing state."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import JSON_TYPE, Base


def _utc_now() -> datetime:
    return datetime.now(UTC)


class DocumentEntity(Base):
    """Links a document to an extracted company mention (resolved, ambiguous, or unresolved)."""

    __tablename__ = "document_entities"
    __table_args__ = (
        CheckConstraint(
            "resolution_status IN ('resolved', 'ambiguous', 'unresolved')",
            name="resolution_status_valid",
        ),
        UniqueConstraint(
            "document_id",
            "entity_text",
            "entity_type",
            name="uq_document_entities_doc_text_type",
        ),
        Index("ix_document_entities_company_id", "company_id"),
        Index("ix_document_entities_resolution_status", "resolution_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    entity_text: Mapped[str] = mapped_column(String(255), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(32), nullable=False, default="company")
    extraction_method: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False)
    is_primary_company: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    resolution_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="resolved"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class Event(Base):
    """Canonical clustered financial event linked to one or more source documents."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'updated', 'archived')",
            name="status_valid",
        ),
        Index("ix_events_event_type", "event_type"),
        Index("ix_events_primary_company_id", "primary_company_id"),
        Index("ix_events_event_date", "event_date"),
        Index("ix_events_importance_score", "importance_score"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    primary_company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    first_reported_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    last_updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    importance_score: Mapped[float] = mapped_column(Float, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON_TYPE, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    event_documents: Mapped[list[EventDocument]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
    )


class EventDocument(Base):
    """Many-to-many link connecting source documents to canonical financial events."""

    __tablename__ = "event_documents"
    __table_args__ = (
        UniqueConstraint("event_id", "document_id", name="uq_event_documents_event_doc"),
        Index("ix_event_documents_document_id", "document_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="corroborating_report"
    )
    relevance_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    event: Mapped[Event] = relationship(back_populates="event_documents")


class SentimentResult(Base):
    """Document-level or company-specific financial sentiment score."""

    __tablename__ = "sentiment_results"
    __table_args__ = (
        CheckConstraint(
            "sentiment_label IN ('positive', 'negative', 'neutral')",
            name="label_valid",
        ),
        CheckConstraint(
            "positive_score >= 0.0 AND positive_score <= 1.0",
            name="pos_range",
        ),
        CheckConstraint(
            "negative_score >= 0.0 AND negative_score <= 1.0",
            name="neg_range",
        ),
        CheckConstraint(
            "neutral_score >= 0.0 AND neutral_score <= 1.0",
            name="neu_range",
        ),
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="conf_range",
        ),
        Index("ix_sentiment_results_document_id", "document_id"),
        Index("ix_sentiment_results_company_id", "company_id"),
        Index("ix_sentiment_results_label", "sentiment_label"),
        Index("ix_sentiment_results_analyzed_at", "analyzed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False
    )
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    sentiment_label: Mapped[str] = mapped_column(String(16), nullable=False)
    positive_score: Mapped[float] = mapped_column(Float, nullable=False)
    negative_score: Mapped[float] = mapped_column(Float, nullable=False)
    neutral_score: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    analysis_method: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False)
    analyzed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class DocumentProcessingState(Base):
    """Tracks Phase 3 processing idempotency, retries, and extractive summaries per document."""

    __tablename__ = "document_processing_states"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'completed', 'partially_completed', 'failed', 'skipped')",
            name="status_valid",
        ),
        Index("ix_doc_proc_states_status", "status"),
        Index("ix_doc_proc_states_processed_at", "processed_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    processing_version: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    summary_completeness: Mapped[str | None] = mapped_column(String(32), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
