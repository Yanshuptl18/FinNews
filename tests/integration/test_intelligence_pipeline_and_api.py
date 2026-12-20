"""Integration tests for Phase 3 pipeline, entity resolution, clustering, and APIs."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.ingestion.normalization import compute_content_hash
from app.intelligence.companies import CompanySeedRecord, upsert_company_records
from app.intelligence.entities import CompanyEntityIndex, extract_and_resolve_entities
from app.intelligence.pipeline import IntelligencePipeline, global_processing_lock
from app.main import create_app
from app.models.company import Company, CompanyIdentifier
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.intelligence import (
    DocumentEntity,
    DocumentProcessingState,
    Event,
    EventDocument,
    SentimentResult,
)


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "finnews_phase3_test.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _seed_companies_and_source(session: Session) -> tuple[DataSource, list[Company]]:
    records = [
        CompanySeedRecord(
            canonical_name="Acme Technologies Inc.",
            legal_name="Acme Technologies Inc.",
            primary_ticker="ACME",
            exchange="NASDAQ",
            country_code="USA",
            cik="0000100001",
            aliases=("Acme Technologies", "Acme Tech"),
        ),
        CompanySeedRecord(
            canonical_name="Zenith Motors Corp.",
            legal_name="Zenith Motors Corp.",
            primary_ticker="ZNTH",
            exchange="NYSE",
            country_code="USA",
            cik="0000200002",
            aliases=("Zenith Motors",),
        ),
        # Deliberate ticker collision for ambiguity test.
        CompanySeedRecord(
            canonical_name="Orion Energy PLC",
            legal_name="Orion Energy PLC",
            primary_ticker="ORN",
            exchange="LSE",
            country_code="GBR",
            cik="0000300003",
        ),
        CompanySeedRecord(
            canonical_name="Orion Bio Inc.",
            legal_name="Orion Bio Inc.",
            primary_ticker="ORN",
            exchange="NASDAQ",
            country_code="USA",
            cik="0000400004",
        ),
    ]
    upsert_company_records(session, records)
    source = DataSource(
        name="test_feed",
        provider_type="rss",
        base_url="https://example.com/rss",
        description="Test RSS source",
        is_enabled=True,
    )
    session.add(source)
    session.commit()
    companies = list(session.scalars(select(Company).order_by(Company.id)).all())
    return source, companies


def _add_doc(
    session: Session,
    source_id: int,
    *,
    url: str,
    title: str,
    snippet: str,
    publisher: str,
    published_at: datetime,
) -> Document:
    doc = Document(
        source_id=source_id,
        document_type="news_article",
        title=title,
        snippet=snippet,
        original_url=url,
        canonical_url=url,
        publisher=publisher,
        language="en",
        published_at=published_at,
        content_hash=compute_content_hash(title=title, publisher=publisher, snippet=snippet),
        content_completeness="snippet_only",
    )
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return doc


def test_company_upsert_is_idempotent_and_resolves_ambiguity(sqlite_session: Session) -> None:
    _source, companies = _seed_companies_and_source(sqlite_session)
    assert len(companies) == 4

    # Repeating upsert must not create duplicates.
    ins, _upd, idents = upsert_company_records(
        sqlite_session,
        [
            CompanySeedRecord(
                canonical_name="Acme Technologies Inc.",
                primary_ticker="ACME",
                cik="0000100001",
                aliases=("Acme Tech",),
            )
        ],
    )
    assert ins == 0
    assert idents == 0
    assert len(sqlite_session.scalars(select(CompanyIdentifier)).all()) >= 8

    index = CompanyEntityIndex(sqlite_session)
    # Bare $ORN collides across two companies -> must be flagged ambiguous, not guessed.
    ambig = extract_and_resolve_entities(
        title="$ORN announces quarterly dividend update",
        body="Shareholders await confirmation.",
        index=index,
    )
    assert any(e.entity_text == "ORN" and e.resolution_status == "ambiguous" for e in ambig)

    # Exchange-qualified NASDAQ:ORN resolves uniquely to Orion Bio Inc.
    disambiguated = extract_and_resolve_entities(
        title="NASDAQ:ORN announces quarterly dividend update",
        body="Shareholders await confirmation.",
        index=index,
    )
    assert any(
        e.entity_text == "ORN" and e.resolution_status == "resolved" and e.company_id is not None
        for e in disambiguated
    )


def test_pipeline_clusters_same_event_separates_others_and_is_idempotent(
    sqlite_session: Session,
) -> None:
    source, _companies = _seed_companies_and_source(sqlite_session)
    base_time = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)

    # Two independent publishers reporting the SAME Acme quarterly earnings event.
    _add_doc(
        sqlite_session,
        source.id,
        url="https://pub-a.example.com/acme-q4",
        title="Acme Technologies beats Q4 earnings estimates with strong revenue growth",
        snippet="Acme Technologies ($ACME) reported strong quarterly earnings and profit growth.",
        publisher="Publisher A",
        published_at=base_time,
    )
    _add_doc(
        sqlite_session,
        source.id,
        url="https://pub-b.example.com/acme-results",
        title="Acme Technologies Q4 earnings beat estimates on strong growth",
        snippet="Acme Tech posted solid quarterly earnings results and beat analyst views.",
        publisher="Publisher B",
        published_at=datetime(2026, 12, 20, 11, 0, tzinfo=UTC),
    )
    # Unrelated company & different event -> must NOT cluster with Acme earnings.
    _add_doc(
        sqlite_session,
        source.id,
        url="https://pub-c.example.com/zenith-layoffs",
        title="Zenith Motors announces major layoffs amid demand slowdown",
        snippet="Zenith Motors Corp. plans workforce reduction following weak sales.",
        publisher="Publisher C",
        published_at=datetime(2026, 12, 20, 12, 0, tzinfo=UTC),
    )

    pipeline = IntelligencePipeline(processing_version="phase3-v1")
    stats1 = pipeline.process_batch(sqlite_session, batch_size=20)
    assert stats1.documents_processed == 3
    assert stats1.documents_failed == 0
    assert stats1.events_clustered >= 1

    # Verify both Acme publishers remain attached to the same canonical earnings event.
    earnings_events = sqlite_session.scalars(
        select(Event).where(Event.event_type == "earnings_announcement")
    ).all()
    assert len(earnings_events) == 1
    linked = sqlite_session.scalars(
        select(EventDocument).where(EventDocument.event_id == earnings_events[0].id)
    ).all()
    assert len(linked) == 2

    # Verify Zenith layoffs is a separate event.
    layoff_events = sqlite_session.scalars(select(Event).where(Event.event_type == "layoffs")).all()
    assert len(layoff_events) == 1

    # Verify sentiment scores saved for both document-level and company-specific records.
    sentiments = sqlite_session.scalars(select(SentimentResult)).all()
    assert any(s.company_id is None and s.sentiment_label == "positive" for s in sentiments)
    assert any(s.company_id is None and s.sentiment_label == "negative" for s in sentiments)
    assert any(s.company_id is not None for s in sentiments)

    # Idempotency: second pass should select 0 documents and not duplicate records.
    stats2 = pipeline.process_batch(sqlite_session, batch_size=20)
    assert stats2.documents_selected == 0
    assert stats2.documents_processed == 0
    assert len(sqlite_session.scalars(select(DocumentEntity)).all()) >= 3


def test_pipeline_partial_failure_isolation_and_retry(sqlite_session: Session) -> None:
    source, _companies = _seed_companies_and_source(sqlite_session)
    bad_doc = _add_doc(
        sqlite_session,
        source.id,
        url="https://example.com/bad-doc",
        title="Acme Technologies dividend update",
        snippet="Quarterly dividend declared.",
        publisher="Example News",
        published_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )

    class FlakyAnalyzer:
        analysis_method = "flaky_test"
        model_version = "v0"

        def __init__(self) -> None:
            self.fail = True

        def analyze(self, text: str):
            if self.fail:
                raise RuntimeError("Transient sentiment failure")
            from app.intelligence.sentiment import LexiconFinancialSentimentAnalyzer

            return LexiconFinancialSentimentAnalyzer().analyze(text)

    flaky = FlakyAnalyzer()
    pipeline = IntelligencePipeline(sentiment_analyzer=flaky)
    s1 = pipeline.process_batch(sqlite_session, batch_size=10)
    assert s1.documents_failed == 1
    state = sqlite_session.scalar(
        select(DocumentProcessingState).where(DocumentProcessingState.document_id == bad_doc.id)
    )
    assert state is not None and state.status == "failed"

    # Retry succeeds once underlying failure resolves.
    flaky.fail = False
    s2 = pipeline.process_batch(sqlite_session, batch_size=10, retry_failed=True)
    assert s2.documents_processed == 1
    sqlite_session.refresh(state)
    assert state.status == "completed"
    assert state.attempt_count == 2


def test_phase3_public_apis_and_overlap_guard(sqlite_session: Session) -> None:
    source, companies = _seed_companies_and_source(sqlite_session)
    acme = companies[0]
    _add_doc(
        sqlite_session,
        source.id,
        url="https://pub-a.example.com/acme-buyback",
        title="Acme Technologies unveils share buyback program and strong earnings",
        snippet="Acme Technologies ($ACME) announced a major stock buyback and profit growth.",
        publisher="Market Wire",
        published_at=datetime(2026, 12, 20, 15, 0, tzinfo=UTC),
    )

    settings = Settings(app_env="test", rate_limit_enabled=False)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: sqlite_session

    with TestClient(app) as client:
        # Process via API endpoint.
        proc = client.post("/api/v1/intelligence/process", json={"batch_size": 10})
        assert proc.status_code == 200
        assert proc.json()["documents_processed"] == 1

        status_resp = client.get("/api/v1/intelligence/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["documents_completed"] == 1
        assert status_resp.json()["companies_total"] == 4

        comp_list = client.get("/api/v1/companies?q=Acme")
        assert comp_list.status_code == 200
        assert comp_list.json()["total"] == 1

        assert client.get(f"/api/v1/companies/{acme.id}").status_code == 200
        assert client.get("/api/v1/companies/999999").status_code == 404

        comp_news = client.get(f"/api/v1/companies/{acme.id}/news")
        assert comp_news.status_code == 200
        assert comp_news.json()["total"] == 1
        assert comp_news.json()["items"][0]["summary_text"] is not None

        comp_events = client.get(f"/api/v1/companies/{acme.id}/events")
        assert comp_events.status_code == 200
        assert comp_events.json()["total"] >= 1
        event_id = comp_events.json()["items"][0]["id"]

        comp_sent = client.get(f"/api/v1/companies/{acme.id}/sentiment")
        assert comp_sent.status_code == 200
        assert comp_sent.json()["total"] == 1
        assert "not a" in comp_sent.json()["disclaimer"].lower()

        events_resp = client.get("/api/v1/events?sort=importance")
        assert events_resp.status_code == 200
        assert events_resp.json()["total"] >= 1

        event_detail = client.get(f"/api/v1/events/{event_id}")
        assert event_detail.status_code == 200
        assert event_detail.json()["document_count"] == 1
        assert client.get("/api/v1/events/999999").status_code == 404

        overview = client.get("/api/v1/sentiment/overview")
        assert overview.status_code == 200
        assert overview.json()["total"] == 1

        # Verify overlap lock returns 409 Conflict.
        with global_processing_lock.try_acquire() as acquired:
            assert acquired is True
            blocked = client.post("/api/v1/intelligence/process", json={"batch_size": 5})
            assert blocked.status_code == 409
