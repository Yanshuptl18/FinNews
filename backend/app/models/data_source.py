"""Data source registry ORM model."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(UTC)


class DataSource(Base):
    """Registered external financial data provider."""

    __tablename__ = "data_sources"
    __table_args__ = (
        Index("ix_data_sources_provider_type", "provider_type"),
        Index("ix_data_sources_is_enabled", "is_enabled"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    provider_type: Mapped[str] = mapped_column(String(64), nullable=False)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    polling_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    last_success_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    ingestion_runs: Mapped[list[IngestionRun]] = relationship(back_populates="source")
    documents: Mapped[list[Document]] = relationship(back_populates="source")
    economic_series: Mapped[list[EconomicSeries]] = relationship(back_populates="source")


from app.models.document import Document  # noqa: E402, F401
from app.models.economic import EconomicSeries  # noqa: E402, F401
from app.models.ingestion_run import IngestionRun  # noqa: E402, F401
