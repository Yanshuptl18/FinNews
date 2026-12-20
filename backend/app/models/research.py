"""Persisted structured research report metadata and JSON payload ORM model."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import CheckConstraint, Date, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import JSON_TYPE, Base

ALLOWED_REPORT_TYPES = (
    "company_intelligence",
    "company_financial_news",
    "competitor_comparison",
    "financial_event_analysis",
    "risk_and_opportunity",
    "macroeconomic_intelligence",
    "sector_intelligence",
)

ALLOWED_REPORT_STATUSES = (
    "completed",
    "completed_with_limitations",
    "insufficient_evidence",
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ResearchReport(Base):
    """Stores generated structured FinNews research reports without duplicating article bodies.

    Retention note: keep payloads compact (enforced max serialized size at write time)
    to respect zero-cost PostgreSQL storage limits (e.g., Neon Free Tier 1 GB cap).
    """

    __tablename__ = "research_reports"
    __table_args__ = (
        CheckConstraint(
            "report_type IN ("
            "'company_intelligence', 'company_financial_news', 'competitor_comparison', "
            "'financial_event_analysis', 'risk_and_opportunity', "
            "'macroeconomic_intelligence', 'sector_intelligence'"
            ")",
            name="report_type_valid",
        ),
        CheckConstraint(
            "status IN ('completed', 'completed_with_limitations', 'insufficient_evidence')",
            name="status_valid",
        ),
        CheckConstraint("llm_used IN (0, 1)", name="llm_used_bool"),
        CheckConstraint("size_bytes >= 0", name="size_bytes_nonneg"),
        Index("ix_research_reports_report_type", "report_type"),
        Index("ix_research_reports_primary_company_id", "primary_company_id"),
        Index("ix_research_reports_event_id", "event_id"),
        Index("ix_research_reports_generated_at", "generated_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    report_uid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(400), nullable=False)
    subject_label: Mapped[str] = mapped_column(String(255), nullable=False)
    primary_company_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    sector: Mapped[str | None] = mapped_column(String(128), nullable=True)
    period_label: Mapped[str | None] = mapped_column(String(64), nullable=True)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="completed")
    evidence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    citation_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    llm_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # Structured JSON report payload with validated citation metadata and evidence IDs only.
    payload: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
