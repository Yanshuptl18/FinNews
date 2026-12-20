"""Unit tests for Phase 7 research engine helpers, compatibility checks, and macro rules."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.base import Base
from app.models.company import Company, CompanyIdentifier
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.economic import EconomicObservation, EconomicSeries
from app.models.intelligence import SentimentResult
from app.research.common import (
    extract_financial_metrics_from_documents,
    resolve_company_query,
    resolve_time_window,
    summarize_sentiment_rows,
)
from app.research.competitor_intelligence.service import _check_metric_compatibility
from app.research.macro_intelligence.service import analyze_macro_indicators
from app.research.risk_opportunity.service import _classify_confidence


def _make_session(tmp_path: Path) -> Session:
    db_path = tmp_path / "unit_research.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine, expire_on_commit=False)()


def test_resolve_time_window_named_and_custom() -> None:
    ref = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    w24 = resolve_time_window("last_24_hours", reference_now=ref)
    assert w24.period_label == "last_24_hours"
    assert w24.since == ref - timedelta(hours=24)
    assert w24.until == ref

    w90 = resolve_time_window("last_90_days", reference_now=ref)
    assert w90.since == ref - timedelta(days=90)

    custom = resolve_time_window(
        since=datetime(2026, 10, 1, tzinfo=UTC),
        until=datetime(2026, 11, 1, tzinfo=UTC),
    )
    assert custom.period_label == "custom"

    with pytest.raises(ValueError, match="must not be after"):
        resolve_time_window(
            since=datetime(2026, 12, 1, tzinfo=UTC),
            until=datetime(2026, 11, 1, tzinfo=UTC),
        )


def test_resolve_company_query_handles_ambiguity_and_exchange(tmp_path: Path) -> None:
    db = _make_session(tmp_path)
    c1 = Company(
        canonical_name="Acme Global Inc.",
        primary_ticker="ACME",
        exchange="NASDAQ",
        cik="0001000001",
        sector="Technology",
    )
    c2 = Company(
        canonical_name="Acme Industrial Corp.",
        primary_ticker="ACME",
        exchange="NYSE",
        cik="0001000002",
        sector="Industrials",
    )
    db.add_all([c1, c2])
    db.flush()
    db.add_all(
        [
            CompanyIdentifier(
                company_id=c1.id,
                identifier_type="ticker",
                identifier_value="ACME",
                normalized_value="acme",
                source="sec",
            ),
            CompanyIdentifier(
                company_id=c2.id,
                identifier_type="ticker",
                identifier_value="ACME",
                normalized_value="acme",
                source="sec",
            ),
        ]
    )
    db.commit()

    amb = resolve_company_query(db, query="ACME")
    assert amb.status == "ambiguous"
    assert len(amb.candidates) == 2

    narrowed = resolve_company_query(db, query="ACME", exchange="NYSE")
    assert narrowed.status == "resolved"
    assert narrowed.company is not None and narrowed.company.id == c2.id

    by_cik = resolve_company_query(db, cik="1000001")
    assert by_cik.status == "resolved"
    assert by_cik.company is not None and by_cik.company.id == c1.id

    missing = resolve_company_query(db, query="NonexistentXYZ")
    assert missing.status == "not_found"


def test_extract_financial_metrics_preserves_currency_unit_period_and_basis() -> None:
    now = datetime(2026, 12, 15, tzinfo=UTC)
    doc = Document(
        id=1,
        source_id=1,
        document_type="news_article",
        title="Alpha Corp reports Q3 2026 revenue of $12.5 billion and net income of $2.1 billion",
        snippet="For Q4 2026 management expects revenue guidance of $13.0 billion.",
        original_url="https://example.com/alpha-q3",
        canonical_url="https://example.com/alpha-q3",
        publisher="WireA",
        content_completeness="snippet_only",
        content_hash="a" * 64,
        published_at=now,
        ingested_at=now,
    )
    metrics = extract_financial_metrics_from_documents([doc], {1: "ev-1"})
    by_name = {m.metric_name: m for m in metrics}

    assert "revenue" in by_name
    rev = by_name["revenue"]
    assert rev.currency == "USD"
    assert rev.unit == "billion"
    assert rev.reporting_period == "Q32026"
    assert rev.value_basis == "actual"

    assert "guidance" in by_name
    assert by_name["guidance"].value_basis == "guidance"


def test_metric_compatibility_rejects_different_currency_and_period() -> None:
    now = datetime(2026, 12, 15, tzinfo=UTC)
    doc_a = Document(
        id=1,
        source_id=1,
        document_type="news_article",
        title="Firm A posted Q3 2026 revenue of $10 billion",
        original_url="https://example.com/a",
        canonical_url="https://example.com/a",
        publisher="PubA",
        content_completeness="metadata_only",
        content_hash="1" * 64,
        published_at=now,
        ingested_at=now,
    )
    doc_b = Document(
        id=2,
        source_id=1,
        document_type="news_article",
        title="Firm B posted Q2 2026 revenue of €9 billion",
        original_url="https://example.com/b",
        canonical_url="https://example.com/b",
        publisher="PubB",
        content_completeness="metadata_only",
        content_hash="2" * 64,
        published_at=now,
        ingested_at=now,
    )
    ma = extract_financial_metrics_from_documents([doc_a], {1: "ev-1"})[0]
    mb = extract_financial_metrics_from_documents([doc_b], {2: "ev-2"})[0]
    compat, reason = _check_metric_compatibility({"Firm A": ma, "Firm B": mb})
    assert compat is False
    assert "periods differ" in reason
    assert "currencies differ" in reason

    # Compatible pair
    doc_c = Document(
        id=3,
        source_id=1,
        document_type="news_article",
        title="Firm C posted Q3 2026 revenue of $11 billion",
        original_url="https://example.com/c",
        canonical_url="https://example.com/c",
        publisher="PubC",
        content_completeness="metadata_only",
        content_hash="3" * 64,
        published_at=now,
        ingested_at=now,
    )
    mc = extract_financial_metrics_from_documents([doc_c], {3: "ev-3"})[0]
    compat_ok, _ = _check_metric_compatibility({"Firm A": ma, "Firm C": mc})
    assert compat_ok is True


def test_sentiment_snapshot_and_confidence_categories() -> None:
    empty = summarize_sentiment_rows([])
    assert empty.total == 0
    assert empty.recent_trend == "insufficient_data"

    t0 = datetime(2026, 12, 1, tzinfo=UTC)
    rows = [
        SentimentResult(
            document_id=1,
            company_id=1,
            sentiment_label="negative",
            positive_score=0.1,
            negative_score=0.7,
            neutral_score=0.2,
            confidence=0.7,
            analysis_method="financial_lexicon",
            model_version="v1",
            analyzed_at=t0,
        ),
        SentimentResult(
            document_id=2,
            company_id=1,
            sentiment_label="positive",
            positive_score=0.8,
            negative_score=0.05,
            neutral_score=0.15,
            confidence=0.8,
            analysis_method="financial_lexicon",
            model_version="v1",
            analyzed_at=t0 + timedelta(days=5),
        ),
    ]
    snap = summarize_sentiment_rows(rows)
    assert snap.recent_trend == "improving"
    assert snap.positive_ratio == 0.5

    assert (
        _classify_confidence(
            independent_sources=2,
            has_event_link=True,
            has_contradiction=False,
            has_non_metadata=True,
        )[0]
        == "strong_evidence"
    )
    assert (
        _classify_confidence(
            independent_sources=2,
            has_event_link=True,
            has_contradiction=True,
            has_non_metadata=True,
        )[0]
        == "moderate_evidence"
    )
    assert (
        _classify_confidence(
            independent_sources=1,
            has_event_link=False,
            has_contradiction=False,
            has_non_metadata=True,
        )[0]
        == "limited_evidence"
    )
    assert (
        _classify_confidence(
            independent_sources=0,
            has_event_link=False,
            has_contradiction=False,
            has_non_metadata=False,
        )[0]
        == "unverified"
    )


def test_macro_preserves_null_observations_and_detects_unit_mismatch(tmp_path: Path) -> None:
    db = _make_session(tmp_path)
    src = DataSource(name="fred", provider_type="economic", base_url="https://api.stlouisfed.org")
    db.add(src)
    db.flush()
    s1 = EconomicSeries(
        source_id=src.id,
        series_code="CPIAUCSL",
        name="Consumer Price Index",
        country_code="USA",
        unit="index",
        frequency="monthly",
    )
    s2 = EconomicSeries(
        source_id=src.id,
        series_code="MIXEDUNIT",
        name="Mixed Unit Series",
        country_code="USA",
        unit="percent",
        frequency="annual",
    )
    db.add_all([s1, s2])
    db.flush()
    ret = datetime(2026, 12, 18, tzinfo=UTC)
    db.add_all(
        [
            EconomicObservation(
                series_id=s1.id,
                observation_date=date(2026, 9, 1),
                value=Decimal("310.0"),
                unit="index",
                retrieved_at=ret,
            ),
            EconomicObservation(
                series_id=s1.id,
                observation_date=date(2026, 10, 1),
                value=None,
                unit="index",
                retrieved_at=ret,
            ),
            EconomicObservation(
                series_id=s1.id,
                observation_date=date(2026, 11, 1),
                value=Decimal("316.2"),
                unit="index",
                retrieved_at=ret,
            ),
            EconomicObservation(
                series_id=s2.id,
                observation_date=date(2025, 1, 1),
                value=Decimal("2.5"),
                unit="percent",
                retrieved_at=ret,
            ),
            EconomicObservation(
                series_id=s2.id,
                observation_date=date(2026, 1, 1),
                value=Decimal("250"),
                unit="bps",
                retrieved_at=ret,
            ),
        ]
    )
    db.commit()

    res = analyze_macro_indicators(
        db,
        series_ids=["CPIAUCSL", "MIXEDUNIT", "NO_SUCH_SERIES"],
        reference_now=datetime(2026, 12, 20, tzinfo=UTC),
    )
    assert res.not_found_series_ids == ["NO_SUCH_SERIES"]
    by_code = {i.series_code: i for i in res.indicators}

    cpi = by_code["CPIAUCSL"]
    assert cpi.missing_observation_count == 1
    assert cpi.latest_value == 316.2
    assert cpi.previous_value == 310.0
    assert cpi.period_change_pct == pytest.approx(2.0, abs=0.01)
    assert cpi.trend == "rising"
    assert cpi.freshness_days == 49
    assert any(o["value"] is None for o in cpi.observations)

    mixed = by_code["MIXEDUNIT"]
    assert mixed.period_change_abs is None
    assert "Unit mismatch" in mixed.change_validity_note
