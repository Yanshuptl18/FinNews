"""Canonical company and identifier ORM models."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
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

from app.db.base import Base


def _utc_now() -> datetime:
    return datetime.now(UTC)


ALLOWED_IDENTIFIER_TYPES = (
    "ticker",
    "cik",
    "isin",
    "alias",
    "legal_name",
    "alternative_name",
)


class Company(Base):
    """Canonical company record populated from authoritative public sources."""

    __tablename__ = "companies"
    __table_args__ = (
        Index("ix_companies_canonical_name", "canonical_name"),
        Index("ix_companies_primary_ticker", "primary_ticker"),
        Index("ix_companies_country_code", "country_code"),
        Index("ix_companies_sector", "sector"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    canonical_name: Mapped[str] = mapped_column(String(255), nullable=False)
    legal_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    primary_ticker: Mapped[str | None] = mapped_column(String(32), nullable=True)
    exchange: Mapped[str | None] = mapped_column(String(64), nullable=True)
    country_code: Mapped[str | None] = mapped_column(String(16), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(128), nullable=True)
    sector: Mapped[str | None] = mapped_column(String(128), nullable=True)
    cik: Mapped[str | None] = mapped_column(String(16), nullable=True, unique=True)
    isin: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    identifiers: Mapped[list[CompanyIdentifier]] = relationship(
        back_populates="company",
        cascade="all, delete-orphan",
    )


class CompanyIdentifier(Base):
    """Alternative identifiers, tickers, CIKs, ISINs, and aliases for a company."""

    __tablename__ = "company_identifiers"
    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "identifier_type",
            "normalized_value",
            name="uq_company_identifiers_company_type_norm",
        ),
        Index("ix_company_identifiers_type_norm", "identifier_type", "normalized_value"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    identifier_type: Mapped[str] = mapped_column(String(32), nullable=False)
    identifier_value: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_value: Mapped[str] = mapped_column(String(255), nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )

    company: Mapped[Company] = relationship(back_populates="identifiers")
