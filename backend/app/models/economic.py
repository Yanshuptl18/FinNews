"""Macroeconomic indicator series and observation ORM models."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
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


class EconomicSeries(Base):
    """Metadata definition for a macroeconomic indicator series."""

    __tablename__ = "economic_series"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "series_code",
            "country_code",
            name="uq_economic_series_source_code_country",
        ),
        Index("ix_economic_series_series_code", "series_code"),
        Index("ix_economic_series_country_code", "country_code"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_id: Mapped[int] = mapped_column(
        ForeignKey("data_sources.id", ondelete="RESTRICT"), nullable=False
    )
    series_code: Mapped[str] = mapped_column(String(128), nullable=False)
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Empty string represents global/non-country-specific series for portable UNIQUE semantics.
    country_code: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    unit: Mapped[str | None] = mapped_column(String(128), nullable=True)
    frequency: Mapped[str | None] = mapped_column(String(64), nullable=True)
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON_TYPE, nullable=False, default=dict
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    source: Mapped[DataSource] = relationship(back_populates="economic_series")
    observations: Mapped[list[EconomicObservation]] = relationship(
        back_populates="series",
        cascade="all, delete-orphan",
    )


class EconomicObservation(Base):
    """Single dated observation for an economic indicator series."""

    __tablename__ = "economic_observations"
    __table_args__ = (
        UniqueConstraint(
            "series_id", "observation_date", name="uq_economic_observations_series_date"
        ),
        Index("ix_economic_observations_date", "observation_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    series_id: Mapped[int] = mapped_column(
        ForeignKey("economic_series.id", ondelete="CASCADE"), nullable=False
    )
    observation_date: Mapped[date] = mapped_column(Date, nullable=False)
    # Nullable so missing provider values are preserved explicitly rather than converted to 0.
    value: Mapped[Decimal | None] = mapped_column(Numeric(24, 6), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(128), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    extra_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSON_TYPE, nullable=False, default=dict
    )

    series: Mapped[EconomicSeries] = relationship(back_populates="observations")
