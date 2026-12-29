"""Phase 15 operational ORM models: manual refresh quota tracking and cleanup history."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import JSON_TYPE, Base

ALLOWED_REFRESH_STATUSES = (
    "accepted",
    "queued",
    "running",
    "completed",
    "partially_completed",
    "failed",
    "stale_recovered",
)

ALLOWED_CLEANUP_STATUSES = ("running", "completed", "failed")


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ManualRefreshRequest(Base):
    """Atomic DB-backed log enforcing global 5-per-hour manual refresh limit & single run."""

    __tablename__ = "manual_refresh_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('accepted', 'queued', 'running', 'completed', "
            "'partially_completed', 'failed', 'stale_recovered')",
            name="status_valid",
        ),
        Index("ix_manual_refresh_requests_requested_at", "requested_at"),
        Index("ix_manual_refresh_requests_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trigger_source: Mapped[str] = mapped_column(String(32), nullable=False, default="public_manual")
    execution_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="backend_bounded"
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="accepted")
    # Truncated SHA-256 hash only — never stores raw visitor IP addresses.
    client_ip_hash: Mapped[str | None] = mapped_column(String(32), nullable=True)
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lock_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ingestion_run_ids: Mapped[list[int]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)


class CleanupRun(Base):
    """Audit trail for daily data-retention dry-run and execute runs."""

    __tablename__ = "cleanup_runs"
    __table_args__ = (
        CheckConstraint("mode IN ('dry_run', 'execute')", name="mode_valid"),
        CheckConstraint("status IN ('running', 'completed', 'failed')", name="status_valid"),
        Index("ix_cleanup_runs_started_at", "started_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mode: Mapped[str] = mapped_column(String(16), nullable=False, default="dry_run")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expired_news_docs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expired_sec_docs: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    protected_docs_skipped: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunks_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    embeddings_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bm25_postings_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bm25_terms_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    events_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    sentiments_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    entities_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ingestion_runs_deleted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
