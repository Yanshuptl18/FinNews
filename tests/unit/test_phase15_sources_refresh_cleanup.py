"""Phase 15 tests: source catalog, RSS HTTP 304, manual refresh limits, cleanup & APIs."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.ingestion.manual_refresh import (
    get_refresh_status,
    hash_client_ip,
    reserve_manual_refresh,
)
from app.ingestion.providers.rss import RssProvider, _infer_document_type
from app.ingestion.schemas import FetchRequest
from app.ingestion.source_catalog import SOURCE_CATALOG, enabled_rss_feed_urls
from app.jobs.cleanup_expired_data import run_retention_cleanup
from app.knowledge.bm25_index import index_chunk_bm25_postings
from app.knowledge.retrieval.sparse import search_sparse_bm25
from app.main import create_app
from app.models.company import Company
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.economic import EconomicObservation, EconomicSeries
from app.models.ingestion_run import IngestionRun
from app.models.intelligence import (
    DocumentEntity,
    DocumentProcessingState,
    Event,
    EventDocument,
    SentimentResult,
)
from app.models.knowledge import Bm25Posting, Bm25Term, DocumentChunk
from app.models.lifecycle import CleanupRun, ManualRefreshRequest
from app.models.research import ResearchReport


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    engine = create_engine(f"sqlite:///{tmp_path / 'phase15.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _make_settings() -> Settings:
    return Settings(
        app_env="test",
        rate_limit_enabled=False,
        gemini_api_key="",
        manual_refresh_global_limit_per_hour=5,
        manual_refresh_per_ip_limit_per_hour=5,
        manual_refresh_lock_timeout_minutes=15,
    )


def _make_client(session: Session, settings: Settings) -> TestClient:
    app = create_app(settings=settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: session
    return TestClient(app)


# --- 1. Source Catalog & Licensing ---


def test_source_catalog_only_enables_verified_permitted_sources() -> None:
    for entry in SOURCE_CATALOG:
        if entry.enabled:
            assert entry.licensing_status == "verified_permitted", entry.source_id
            assert entry.feed_verified is True, entry.source_id
        if entry.licensing_status in ("restricted", "permission_required"):
            assert entry.enabled is False, entry.source_id

    settings = _make_settings()
    enabled_urls = set(enabled_rss_feed_urls())
    assert enabled_urls == set(settings.rss_feed_list)
    assert any("sebi.gov.in" in u for u in enabled_urls)
    assert any("rbi.org.in" in u for u in enabled_urls)
    assert any("bis.org" in u for u in enabled_urls)
    assert len(enabled_urls) >= 10


def test_infer_document_type_handles_indian_official_sources() -> None:
    assert _infer_document_type("https://rbi.org.in/pressreleases_rss.xml", "RBI") == (
        "central_bank_release"
    )
    assert _infer_document_type("https://www.sebi.gov.in/sebirss.xml", "SEBI") == (
        "regulatory_filing"
    )
    assert _infer_document_type("https://www.bis.org/doclist/cbspeeches.rss", "BIS") == (
        "central_bank_release"
    )


# --- 2. RSS Conditional HTTP 304 & Size Cap ---


def test_rss_provider_sends_conditional_headers_and_handles_304() -> None:
    xml_body = b"""<?xml version="1.0"?>
    <rss version="2.0"><channel><title>RBI Press</title>
    <item><title>Monetary Policy Update</title>
    <link>https://rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=1</link>
    <description>Repo rate unchanged at current level.</description></item>
    </channel></rss>"""
    seen_headers: list[dict[str, str]] = []
    call_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_count
        call_count += 1
        seen_headers.append(dict(request.headers))
        if call_count == 1:
            return httpx.Response(
                200,
                content=xml_body,
                headers={"ETag": '"rbi-v1"', "Last-Modified": "Mon, 28 Dec 2026 02:00:00 GMT"},
            )
        return httpx.Response(304)

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = RssProvider(
        feed_urls=["https://rbi.org.in/pressreleases_rss.xml"],
        http_client=http_client,
    )
    try:
        first = provider.fetch(FetchRequest(max_records=5))
        assert len(first.documents) == 1
        assert first.documents[0].document_type == "central_bank_release"
        assert first.metadata["not_modified_count"] == 0

        second = provider.fetch(FetchRequest(max_records=5))
        assert len(second.documents) == 0
        assert second.metadata["not_modified_count"] == 1
        assert seen_headers[1].get("if-none-match") == '"rbi-v1"'
        assert seen_headers[1].get("if-modified-since") == "Mon, 28 Dec 2026 02:00:00 GMT"
    finally:
        provider.close()


def test_rss_provider_rejects_oversized_response() -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"<rss>" + (b"x" * 2048) + b"</rss>")

    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = RssProvider(
        feed_urls=["https://example.com/big.xml"],
        max_response_bytes=512,
        http_client=http_client,
    )
    try:
        with pytest.raises(Exception, match="exceeded max size"):
            provider.fetch(FetchRequest(max_records=5))
    finally:
        provider.close()


# --- 3. Manual Refresh Atomic Global 5/hr Limit, Conflict & Stale Lock Recovery ---


def test_manual_refresh_enforces_global_five_per_hour_across_distinct_ips(
    sqlite_session: Session,
) -> None:
    settings = _make_settings()
    base = datetime(2026, 12, 29, 8, 0, tzinfo=UTC)

    for idx in range(5):
        outcome, row, snap = reserve_manual_refresh(
            sqlite_session,
            settings=settings,
            client_ip=f"198.51.100.{idx + 1}",
            now=base + timedelta(minutes=idx),
        )
        assert outcome == "accepted"
        assert row is not None
        assert row.client_ip_hash == hash_client_ip(f"198.51.100.{idx + 1}")
        assert f"198.51.100.{idx + 1}" not in (row.client_ip_hash or "")
        assert snap["used_last_hour"] == idx + 1
        assert snap["remaining_last_hour"] == 5 - (idx + 1)
        # Mark completed so next slot tests quota rather than active-run lock.
        row.status = "completed"
        row.completed_at = base + timedelta(minutes=idx, seconds=10)
        row.lock_expires_at = None
        sqlite_session.commit()

    # 6th request from a brand-new IP must be blocked globally.
    outcome6, row6, snap6 = reserve_manual_refresh(
        sqlite_session,
        settings=settings,
        client_ip="203.0.113.99",
        now=base + timedelta(minutes=10),
    )
    assert outcome6 == "global_limit"
    assert row6 is None
    assert snap6["state"] == "rate_limited"
    assert snap6["remaining_last_hour"] == 0
    assert snap6["quota_reset_at"] is not None

    # After rolling 1-hour window passes for the earliest request, 1 slot reopens.
    outcome7, row7, snap7 = reserve_manual_refresh(
        sqlite_session,
        settings=settings,
        client_ip="203.0.113.99",
        now=base + timedelta(hours=1, minutes=1),
    )
    assert outcome7 == "accepted"
    assert row7 is not None
    assert snap7["remaining_last_hour"] == 0


def test_manual_refresh_blocks_concurrent_run_and_recovers_stale_lock(
    sqlite_session: Session,
) -> None:
    settings = _make_settings()
    base = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)

    outcome1, row1, _ = reserve_manual_refresh(
        sqlite_session, settings=settings, client_ip="10.0.0.1", now=base
    )
    assert outcome1 == "accepted"
    assert row1 is not None

    # Concurrent attempt within lock window returns conflict.
    outcome2, _, snap2 = reserve_manual_refresh(
        sqlite_session,
        settings=settings,
        client_ip="10.0.0.2",
        now=base + timedelta(minutes=2),
    )
    assert outcome2 == "conflict"
    assert snap2["is_running"] is True

    # After lock timeout, stale run is recovered automatically.
    status_after = get_refresh_status(
        sqlite_session, settings=settings, now=base + timedelta(minutes=20)
    )
    assert status_after["is_running"] is False
    refreshed = sqlite_session.get(ManualRefreshRequest, row1.id)
    assert refreshed is not None
    assert refreshed.status == "stale_recovered"


def test_manual_refresh_and_catalog_and_storage_api_routes(sqlite_session: Session) -> None:
    settings = _make_settings()
    client = _make_client(sqlite_session, settings)

    # 1. Catalog
    cat_resp = client.get("/api/v1/sources/catalog")
    assert cat_resp.status_code == 200
    cat_body = cat_resp.json()
    assert cat_body["summary"]["indian_enabled_sources"] >= 4
    assert cat_body["summary"]["restricted_or_license_required"] >= 4

    # 2. Refresh status
    st_resp = client.get("/api/v1/sources/refresh/status")
    assert st_resp.status_code == 200
    assert st_resp.json()["remaining_last_hour"] == 5

    # 3. Extra unexpected payload rejected strictly
    bad_resp = client.post("/api/v1/sources/refresh", json={"max_records": 99999})
    assert bad_resp.status_code == 422

    # 4. Accepted trigger returns 202 and calls background launcher once
    with patch("app.api.routes.sources.launch_manual_refresh_thread") as mock_launch:
        ok_resp = client.post("/api/v1/sources/refresh", json={})
        assert ok_resp.status_code == 202
        body = ok_resp.json()
        assert body["accepted"] is True
        mock_launch.assert_called_once()

        # 5. Immediate duplicate while active returns 409
        conflict_resp = client.post("/api/v1/sources/refresh", json={})
        assert conflict_resp.status_code == 409
        assert conflict_resp.json()["reason"] == "already_running"

    # 6. Storage status returns honest null size on SQLite + policy + age buckets
    storage_resp = client.get("/api/v1/sources/storage-status")
    assert storage_resp.status_code == 200
    storage = storage_resp.json()
    assert storage["database_size_bytes"] is None
    assert storage["retention_policy_days"]["general_news"] == 90
    assert storage["retention_policy_days"]["sec_edgar"] == 730
    assert storage["retention_policy_days"]["macro_observations"] == "preserved"


# --- 4. Safe Automated Retention Cleanup & Post-Cleanup RAG Regression ---


def _seed_retention_fixture(session: Session, now: datetime) -> dict[str, int]:
    rss_src = DataSource(
        name="rss", provider_type="rss", base_url="https://rbi.org.in", description="RSS"
    )
    sec_src = DataSource(
        name="sec_edgar",
        provider_type="sec_edgar",
        base_url="https://data.sec.gov",
        description="SEC",
    )
    session.add_all([rss_src, sec_src])
    session.flush()

    company = Company(canonical_name="Reserve Test Corp", primary_ticker="RTC")
    series = EconomicSeries(
        source_id=rss_src.id,
        series_code="FP.CPI.TOTL.ZG:IND",
        name="India CPI",
        country_code="IND",
        frequency="annual",
    )
    session.add_all([company, series])
    session.flush()
    session.add(
        EconomicObservation(
            series_id=series.id,
            observation_date=now.date() - timedelta(days=900),
            value=5.2,
        )
    )

    def _add_doc(
        source: DataSource,
        slug: str,
        age_days: int,
        text_body: str,
    ) -> tuple[Document, DocumentChunk]:
        ts = now - timedelta(days=age_days)
        doc = Document(
            source_id=source.id,
            document_type="news_article" if source.provider_type == "rss" else "annual_filing",
            title=f"Title {slug}",
            original_url=f"https://example.com/{slug}",
            canonical_url=f"https://example.com/{slug}",
            publisher="TestPub",
            published_at=ts,
            ingested_at=ts,
            content_hash=f"hash-{slug}",
            content_completeness="snippet_only",
            snippet=text_body,
        )
        session.add(doc)
        session.flush()
        session.add(
            DocumentProcessingState(
                document_id=doc.id,
                content_hash=f"hash-{slug}",
                processing_version="phase3-v1",
                status="completed",
            )
        )
        session.add(
            SentimentResult(
                document_id=doc.id,
                sentiment_label="neutral",
                positive_score=0.1,
                negative_score=0.1,
                neutral_score=0.8,
                confidence=0.8,
                analysis_method="lexicon",
                model_version="phase3-v1",
            )
        )
        session.add(
            DocumentEntity(
                document_id=doc.id,
                company_id=company.id,
                entity_text="RTC",
                entity_type="company",
                extraction_method="rule",
                confidence=0.9,
                relevance_score=0.9,
            )
        )
        chunk = DocumentChunk(
            document_id=doc.id,
            chunk_index=0,
            chunk_text=text_body,
            chunk_hash=f"ch-{slug}",
            token_count=len(text_body.split()),
            character_count=len(text_body),
            content_type="snippet_only",
            embedding_status="completed",
            embedding=[0.01] * 768,
            embedding_model="gemini-embedding-001",
            embedding_dimensions=768,
        )
        session.add(chunk)
        session.flush()
        index_chunk_bm25_postings(session, chunk_id=chunk.id, chunk_text=text_body)
        return doc, chunk

    old_news, _ = _add_doc(rss_src, "old-news", 120, "obsoleteuniquealpha inflation news")
    protected_news, _ = _add_doc(
        rss_src, "protected-news", 150, "protecteduniquezeta central bank report"
    )
    fresh_news, _ = _add_doc(rss_src, "fresh-news", 15, "sharedinflation fresh liquidity policy")
    recent_sec, _ = _add_doc(sec_src, "recent-sec", 400, "sharedinflation annual filing tenk")
    old_sec, _ = _add_doc(sec_src, "old-sec", 800, "expiredsecgamma old filing archive")

    # Events: one expired & unlinked, one expired & linked to report, one recent.
    old_event = Event(
        event_type="rate_decision",
        title="Old Rate Event",
        event_date=(now - timedelta(days=200)).date(),
        first_reported_at=now - timedelta(days=200),
        last_updated_at=now - timedelta(days=200),
        confidence=0.8,
        importance_score=0.7,
    )
    protected_event = Event(
        event_type="earnings_release",
        title="Protected Report Event",
        event_date=(now - timedelta(days=220)).date(),
        first_reported_at=now - timedelta(days=220),
        last_updated_at=now - timedelta(days=220),
        confidence=0.8,
        importance_score=0.7,
    )
    fresh_event = Event(
        event_type="policy_statement",
        title="Fresh Policy Event",
        event_date=(now - timedelta(days=5)).date(),
        first_reported_at=now - timedelta(days=5),
        last_updated_at=now - timedelta(days=5),
        confidence=0.8,
        importance_score=0.7,
    )
    session.add_all([old_event, protected_event, fresh_event])
    session.flush()
    session.add(
        EventDocument(event_id=old_event.id, document_id=old_news.id, relationship_type="primary")
    )
    session.add(
        EventDocument(
            event_id=fresh_event.id, document_id=fresh_news.id, relationship_type="primary"
        )
    )

    report = ResearchReport(
        report_uid="rep-protect-1",
        report_type="company_intelligence",
        title="Saved Protected Report",
        subject_label="RTC",
        event_id=protected_event.id,
        payload={"citations": [{"document_id": protected_news.id}]},
        size_bytes=64,
    )
    session.add(report)

    old_run = IngestionRun(
        source_id=rss_src.id,
        status="completed",
        started_at=now - timedelta(days=45),
        completed_at=now - timedelta(days=45),
    )
    running_old_run = IngestionRun(
        source_id=rss_src.id,
        status="running",
        started_at=now - timedelta(days=45),
    )
    fresh_run = IngestionRun(
        source_id=rss_src.id,
        status="completed",
        started_at=now - timedelta(days=5),
        completed_at=now - timedelta(days=5),
    )
    session.add_all([old_run, running_old_run, fresh_run])
    session.commit()

    return {
        "old_news": old_news.id,
        "protected_news": protected_news.id,
        "fresh_news": fresh_news.id,
        "recent_sec": recent_sec.id,
        "old_sec": old_sec.id,
        "old_event": old_event.id,
        "protected_event": protected_event.id,
        "fresh_event": fresh_event.id,
        "old_run": old_run.id,
        "running_old_run": running_old_run.id,
        "fresh_run": fresh_run.id,
    }


def test_retention_cleanup_dry_run_execute_and_rag_regression(sqlite_session: Session) -> None:
    now = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)
    ids = _seed_retention_fixture(sqlite_session, now)

    # Dry-run MUST NOT delete anything or insert CleanupRun rows.
    dry = run_retention_cleanup(sqlite_session, execute=False, now=now)
    assert dry["mode"] == "dry_run"
    assert dry["expired_news_docs"] == 1
    assert dry["expired_sec_docs"] == 1
    assert dry["protected_docs_skipped"] == 1
    assert dry["events_deleted"] == 1
    assert dry["ingestion_runs_deleted"] == 1
    assert sqlite_session.scalar(select(func.count(Document.id))) == 5
    assert sqlite_session.scalar(select(func.count(CleanupRun.id))) == 0

    # Execute removes only expired unreferenced items and orphan BM25 terms.
    done = run_retention_cleanup(sqlite_session, execute=True, now=now)
    assert done["mode"] == "execute"
    assert done["status"] == "completed"
    assert done["expired_news_docs"] == 1
    assert done["expired_sec_docs"] == 1
    assert done["protected_docs_skipped"] == 1
    assert done["chunks_deleted"] == 2
    assert done["embeddings_deleted"] == 2
    assert done["bm25_terms_deleted"] >= 2
    assert done["events_deleted"] == 1
    assert done["ingestion_runs_deleted"] == 1

    # Verify survivors & deleted IDs.
    assert sqlite_session.get(Document, ids["old_news"]) is None
    assert sqlite_session.get(Document, ids["old_sec"]) is None
    assert sqlite_session.get(Document, ids["protected_news"]) is not None
    assert sqlite_session.get(Document, ids["fresh_news"]) is not None
    assert sqlite_session.get(Document, ids["recent_sec"]) is not None
    assert sqlite_session.get(Event, ids["old_event"]) is None
    assert sqlite_session.get(Event, ids["protected_event"]) is not None
    assert sqlite_session.get(Event, ids["fresh_event"]) is not None
    assert sqlite_session.get(IngestionRun, ids["old_run"]) is None
    assert sqlite_session.get(IngestionRun, ids["running_old_run"]) is not None
    assert sqlite_session.get(IngestionRun, ids["fresh_run"]) is not None

    # Permanent entities preserved.
    assert sqlite_session.scalar(select(func.count(Company.id))) == 1
    assert sqlite_session.scalar(select(func.count(EconomicSeries.id))) == 1
    assert sqlite_session.scalar(select(func.count(EconomicObservation.id))) == 1
    assert sqlite_session.scalar(select(func.count(ResearchReport.id))) == 1

    # Orphan BM25 terms removed; shared term still indexed; RAG BM25 retrieval works.
    assert sqlite_session.get(Bm25Term, "obsoleteuniquealpha") is None
    assert sqlite_session.get(Bm25Term, "expiredsecgamma") is None
    assert sqlite_session.get(Bm25Term, "sharedinflation") is not None
    assert sqlite_session.scalar(select(func.count(Bm25Posting.chunk_id))) > 0

    result = search_sparse_bm25(sqlite_session, query="sharedinflation liquidity", top_k=5)
    assert len(result.hits) >= 1
    assert any(h.provenance.document_id == ids["fresh_news"] for h in result.hits)

    # Second run is completely idempotent.
    second = run_retention_cleanup(sqlite_session, execute=True, now=now)
    assert second["expired_news_docs"] == 0
    assert second["expired_sec_docs"] == 0
    assert second["events_deleted"] == 0
    assert second["ingestion_runs_deleted"] == 0
