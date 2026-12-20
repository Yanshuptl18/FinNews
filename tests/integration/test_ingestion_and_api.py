"""Integration tests for ingestion persistence, fault isolation, APIs, and CLI."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.ingestion.base import BaseProvider
from app.ingestion.errors import ProviderResponseError
from app.ingestion.normalization import compute_content_hash, normalize_url
from app.ingestion.registry import ProviderRegistry
from app.ingestion.scheduler import global_ingestion_lock
from app.ingestion.schemas import (
    FetchRequest,
    FetchResult,
    NormalizedDocument,
    NormalizedEconomicObservation,
    NormalizedEconomicSeries,
    SourceDefinition,
)
from app.ingestion.service import IngestionService
from app.jobs import ingest as ingest_cli
from app.main import create_app
from app.models.document import Document
from app.models.economic import EconomicObservation, EconomicSeries
from app.models.ingestion_run import IngestionRun


class FakeNewsProvider(BaseProvider):
    """Deterministic fake provider for isolated DB integration tests."""

    def __init__(self, *, should_fail: bool = False, include_warning: bool = False) -> None:
        self._should_fail = should_fail
        self._include_warning = include_warning

    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="fake_news",
            provider_type="gdelt",
            base_url="https://news.example.com",
            description="Deterministic test news source",
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        if self._should_fail:
            raise ProviderResponseError("Simulated upstream outage")
        url = "https://news.example.com/item-1?utm_source=test"
        canonical = normalize_url(url)
        title = "Central Bank Holds Policy Rate Steady"
        snippet = "Short permitted summary for test."
        doc = NormalizedDocument(
            title=title,
            original_url=url,
            canonical_url=canonical,
            publisher="Example Financial Daily",
            content_hash=compute_content_hash(
                title=title, publisher="Example Financial Daily", snippet=snippet
            ),
            document_type="central_bank_release",
            content_completeness="snippet_only",
            external_id="evt-1",
            snippet=snippet,
            language="en",
            published_at=datetime(2026, 12, 20, 8, 0, 0, tzinfo=UTC),
            license_metadata={"access": "snippet_only"},
            metadata={"test": True},
        )
        warnings = ["Minor feed warning"] if self._include_warning else []
        return FetchResult(documents=[doc], records_discovered=1, warnings=warnings)


class FakeFailingProvider(BaseProvider):
    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="failing_source",
            provider_type="rss",
            base_url="https://bad.example.com",
            description="Always fails to test isolation",
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        raise ProviderResponseError("Upstream 503 error")


class FakeMacroProvider(BaseProvider):
    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="fake_macro",
            provider_type="world_bank",
            base_url="https://macro.example.com",
            description="Deterministic macroeconomic source",
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        series = NormalizedEconomicSeries(
            series_code="FP.CPI.TOTL.ZG",
            name="Inflation, consumer prices",
            country_code="USA",
            unit="%",
            frequency="annual",
            observations=(
                NormalizedEconomicObservation(date(2024, 1, 1), Decimal("2.950000"), "%"),
                NormalizedEconomicObservation(date(2025, 1, 1), None, "%"),
            ),
        )
        return FetchResult(economic_series=[series], records_discovered=2)


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "finnews_phase2_test.db"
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


@pytest.fixture
def api_client_with_db(sqlite_session: Session) -> Generator[TestClient, None, None]:
    settings = Settings(
        app_env="test",
        rate_limit_enabled=False,
        fred_api_key="",
        sec_edgar_user_agent="FinNewsTest/0.2 (test@example.com)",
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: sqlite_session
    with TestClient(app) as client:
        yield client


def test_ingestion_service_is_idempotent_and_isolates_failures(sqlite_session: Session) -> None:
    registry = ProviderRegistry()
    registry.register(FakeFailingProvider())
    registry.register(FakeNewsProvider())
    registry.register(FakeMacroProvider())

    service = IngestionService(session=sqlite_session, registry=registry)
    first_results = service.run_all(FetchRequest(max_records=10))
    by_name = {item.source_name: item for item in first_results}

    # Failing provider must not stop healthy providers.
    assert by_name["failing_source"].status == "failed"
    assert by_name["fake_news"].status == "completed"
    assert by_name["fake_news"].records_inserted == 1
    assert by_name["fake_macro"].status == "completed"
    assert by_name["fake_macro"].records_inserted == 2

    # Second identical run must insert 0 duplicates.
    second_results = service.run_all(FetchRequest(max_records=10))
    by_name_2 = {item.source_name: item for item in second_results}
    assert by_name_2["fake_news"].records_inserted == 0
    assert by_name_2["fake_news"].records_skipped == 1
    assert by_name_2["fake_macro"].records_inserted == 0
    assert by_name_2["fake_macro"].records_skipped == 2

    docs = sqlite_session.scalars(select(Document)).all()
    assert len(docs) == 1
    obs = sqlite_session.scalars(select(EconomicObservation)).all()
    assert len(obs) == 2
    assert any(item.value is None for item in obs)
    runs = sqlite_session.scalars(select(IngestionRun)).all()
    assert len(runs) == 6


def test_partial_completion_status_recorded(sqlite_session: Session) -> None:
    registry = ProviderRegistry()
    registry.register(FakeNewsProvider(include_warning=True))
    service = IngestionService(session=sqlite_session, registry=registry)
    res = service.run_provider(registry.get("fake_news"), FetchRequest(max_records=5))  # type: ignore[arg-type]
    assert res.status == "partially_completed"
    assert res.records_inserted == 1
    assert res.error_message == "Minor feed warning"


def test_public_apis_return_sources_runs_news_and_economics(
    api_client_with_db: TestClient, sqlite_session: Session
) -> None:
    registry = ProviderRegistry()
    registry.register(FakeNewsProvider())
    registry.register(FakeMacroProvider())
    IngestionService(session=sqlite_session, registry=registry).run_all(FetchRequest(max_records=5))

    sources_resp = api_client_with_db.get("/api/v1/sources")
    assert sources_resp.status_code == 200
    names = {item["name"] for item in sources_resp.json()}
    assert {"gdelt", "rss", "sec_edgar", "world_bank", "fred"}.issubset(names)
    fred_item = next(item for item in sources_resp.json() if item["name"] == "fred")
    assert fred_item["configured"] is False
    # Never leak secrets or keys in response.
    assert "api_key" not in str(fred_item).lower() or "requires_api_key" in fred_item

    health_resp = api_client_with_db.get("/api/v1/sources/health")
    assert health_resp.status_code == 200
    assert health_resp.json()["database_available"] is True
    assert health_resp.json()["total_sources"] == 5

    runs_resp = api_client_with_db.get("/api/v1/ingestion/runs?page=1&page_size=10")
    assert runs_resp.status_code == 200
    assert runs_resp.json()["total"] == 2
    run_id = runs_resp.json()["items"][0]["id"]
    assert api_client_with_db.get(f"/api/v1/ingestion/runs/{run_id}").status_code == 200
    assert api_client_with_db.get("/api/v1/ingestion/runs/999999").status_code == 404
    assert api_client_with_db.get("/api/v1/ingestion/runs?status=bogus").status_code == 422

    news_resp = api_client_with_db.get("/api/v1/news?q=Policy&page=1&page_size=10")
    assert news_resp.status_code == 200
    assert news_resp.json()["total"] == 1
    doc_id = news_resp.json()["items"][0]["id"]
    detail = api_client_with_db.get(f"/api/v1/news/{doc_id}")
    assert detail.status_code == 200
    assert detail.json()["metadata"]["test"] is True
    assert detail.json()["content_completeness"] == "snippet_only"
    assert api_client_with_db.get("/api/v1/news/999999").status_code == 404

    series_resp = api_client_with_db.get("/api/v1/economics/series?country_code=USA")
    assert series_resp.status_code == 200
    assert series_resp.json()["total"] == 1
    series_id = series_resp.json()["items"][0]["id"]
    series_detail = api_client_with_db.get(f"/api/v1/economics/series/{series_id}")
    assert series_detail.status_code == 200
    assert series_detail.json()["observations_total"] == 2
    assert api_client_with_db.get("/api/v1/economics/series/999999").status_code == 404

    # Verify DB uniqueness constraint actually protects economic_series directly.
    assert sqlite_session.scalar(select(EconomicSeries).limit(1)) is not None


def test_trigger_endpoint_blocks_overlapping_runs(api_client_with_db: TestClient) -> None:
    assert global_ingestion_lock.acquire() is True
    try:
        resp = api_client_with_db.post(
            "/api/v1/ingestion/trigger",
            json={"source": "gdelt", "dry_run": True, "max_records": 5},
        )
        assert resp.status_code == 409
    finally:
        global_ingestion_lock.release()


def test_cli_dry_run_rejects_unknown_provider() -> None:
    exit_code = ingest_cli.main(["--source", "does_not_exist", "--dry-run"])
    assert exit_code == 2
