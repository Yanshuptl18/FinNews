"""Phase 14 deterministic tests for incremental pipeline, monitoring, recovery, and workflow."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.ingestion.base import BaseProvider
from app.ingestion.errors import ProviderRateLimitError
from app.ingestion.normalization import compute_content_hash
from app.ingestion.registry import ProviderRegistry
from app.ingestion.scheduler import global_ingestion_lock
from app.ingestion.schemas import (
    FetchRequest,
    FetchResult,
    NormalizedDocument,
    SourceDefinition,
)
from app.jobs.run_pipeline import parse_source_list, run_incremental_pipeline
from app.main import create_app


class _FakeRssProvider(BaseProvider):
    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="rss",
            provider_type="rss",
            base_url="https://example.com/rss",
            description="Fake RSS provider for testing.",
            polling_interval_minutes=60,
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        title = "Federal Reserve holds benchmark rate steady amid inflation moderation"
        snippet = "The Federal Reserve released its monetary policy statement."
        doc = NormalizedDocument(
            title=title,
            original_url="https://example.com/fed-release-1",
            canonical_url="https://example.com/fed-release-1",
            publisher="FRB",
            content_hash=compute_content_hash(title=title, publisher="FRB", snippet=snippet),
            document_type="central_bank_release",
            content_completeness="snippet_only",
            snippet=snippet,
            published_at=datetime(2026, 12, 28, 12, 0, tzinfo=UTC),
        )
        return FetchResult(documents=[doc], records_discovered=1)

    def close(self) -> None:
        return None


class _FailingGdeltProvider(BaseProvider):
    @property
    def source_definition(self) -> SourceDefinition:
        return SourceDefinition(
            name="gdelt",
            provider_type="gdelt",
            base_url="https://api.gdeltproject.org/api/v2/doc/doc",
            description="Fake rate-limited GDELT provider.",
            polling_interval_minutes=30,
        )

    def fetch(self, request: FetchRequest) -> FetchResult:
        raise ProviderRateLimitError("GDELT rate limit exceeded (HTTP 429).")

    def close(self) -> None:
        return None


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    engine = create_engine(f"sqlite:///{tmp_path / 'phase14.db'}")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _registry() -> ProviderRegistry:
    reg = ProviderRegistry()
    reg.register(_FakeRssProvider())
    reg.register(_FailingGdeltProvider())
    return reg


def test_parse_source_list_deduplicates_and_handles_all() -> None:
    assert parse_source_list("rss, sec_edgar, rss") == ["rss", "sec_edgar"]
    assert parse_source_list("all") == ["all"]
    assert parse_source_list("rss,all") == ["all"]
    assert parse_source_list("") == ["all"]


def test_incremental_pipeline_isolates_gdelt_and_is_idempotent(sqlite_session: Session) -> None:
    settings = Settings(app_env="test", gemini_api_key="", rate_limit_enabled=False)
    reg = _registry()

    # Run 1: dry-run writes nothing.
    dry = run_incremental_pipeline(
        settings=settings,
        registry=reg,
        session=None,
        source_spec="rss,gdelt",
        max_records=5,
        dry_run=True,
    )
    assert dry["status"] == "partially_completed"
    assert dry["intelligence_processing"] is None
    assert dry["knowledge_indexing"] is None
    assert dry["paid_fallback_enabled"] is False
    assert dry["local_llm_enabled"] is False

    # Run 2: persisted run — GDELT 429 does NOT stop RSS, processing, BM25, or readiness check.
    run1 = run_incremental_pipeline(
        settings=settings,
        registry=reg,
        session=sqlite_session,
        source_spec="rss,gdelt",
        max_records=5,
        dry_run=False,
        embed=True,  # Unconfigured GEMINI_API_KEY must skip safely (zero failure).
    )
    assert run1["status"] == "partially_completed"
    by_src = {item["source_name"]: item for item in run1["ingestion"]}
    assert by_src["rss"]["status"] == "completed"
    assert by_src["rss"]["records_inserted"] == 1
    assert by_src["gdelt"]["status"] == "failed"
    assert run1["intelligence_processing"]["documents_processed"] == 1
    assert run1["knowledge_indexing"]["embedding_executed"] is False
    assert run1["knowledge_indexing"]["chunks_created"] == 1
    assert run1["knowledge_indexing"]["bm25_terms_indexed"] > 0
    assert run1["retrieval_readiness"]["bm25_probe_ok"] is True
    assert run1["retrieval_readiness"]["documents_awaiting_processing"] == 0

    # Run 3: repeat run is completely incremental/idempotent (0 new docs, 0 new chunks).
    run2 = run_incremental_pipeline(
        settings=settings,
        registry=reg,
        session=sqlite_session,
        source_spec="rss",
        max_records=5,
        dry_run=False,
        embed=False,
    )
    assert run2["status"] == "completed"
    assert run2["ingestion"][0]["records_inserted"] == 0
    assert run2["ingestion"][0]["records_skipped"] == 1
    assert run2["intelligence_processing"]["documents_selected"] == 0
    # Chunk remains pending (retryable once GEMINI_API_KEY is configured),
    # with zero duplicate chunks or new embeddings created.
    assert run2["knowledge_indexing"]["chunks_created"] == 0
    assert run2["knowledge_indexing"]["chunks_updated"] == 0
    assert run2["knowledge_indexing"]["embeddings_generated"] == 0


def test_pipeline_rejects_overlapping_execution(sqlite_session: Session) -> None:
    settings = Settings(app_env="test", gemini_api_key="", rate_limit_enabled=False)
    with global_ingestion_lock.try_acquire() as acquired:
        assert acquired is True
        with pytest.raises(RuntimeError, match="already active"):
            run_incremental_pipeline(
                settings=settings,
                registry=_registry(),
                session=sqlite_session,
                source_spec="rss",
                dry_run=True,
            )


def test_pipeline_status_monitoring_endpoint(sqlite_session: Session) -> None:
    settings = Settings(app_env="test", gemini_api_key="", rate_limit_enabled=False)
    run_incremental_pipeline(
        settings=settings,
        registry=_registry(),
        session=sqlite_session,
        source_spec="rss,gdelt",
        max_records=5,
        dry_run=False,
    )
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: sqlite_session

    with TestClient(app) as client:
        resp = client.get("/api/v1/sources/pipeline-status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["schedule"]["cron_enabled"] is True
        assert body["quota_protection"]["paid_fallback_enabled"] is False
        assert body["quota_protection"]["local_llm_enabled"] is False
        assert body["counts"]["documents"] == 1
        assert body["counts"]["document_chunks"] == 1
        assert body["counts"]["ingestion_runs"] == 2
        assert body["backlog"]["documents_awaiting_processing"] == 0
        assert body["backlog"]["processing_failures"] == 0
        assert body["backlog"]["chunks_awaiting_embedding"] == 1
        providers = {p["name"]: p for p in body["providers"]}
        assert providers["rss"]["last_status"] == "completed"
        assert providers["rss"]["records_inserted_total"] == 1
        assert providers["gdelt"]["last_status"] == "failed"
        assert providers["gdelt"]["last_failed_at"] is not None


def test_ingest_workflow_safety_invariants() -> None:
    wf_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ingest.yml"
    content = wf_path.read_text(encoding="utf-8")
    # Phase 15 enables bounded daily & weekly schedules after secrets and manual run verification.
    active_lines = [
        line.strip()
        for line in content.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert "schedule:" in active_lines
    assert '- cron: "30 2 * * *"' in active_lines
    assert '- cron: "0 3 * * 1"' in active_lines
    assert "workflow_dispatch:" in active_lines
    assert "group: finnews-ingestion" in active_lines
    assert "cancel-in-progress: false" in active_lines
    assert "timeout-minutes: 15" in active_lines
    assert "contents: read" in active_lines
    assert "python -m app.jobs.run_pipeline" in content
    assert "python -m app.jobs.cleanup_expired_data" in content
    # Ensure no literal secrets exist in workflow file.
    for forbidden in ("AIza", "ghp_", "gho_", "postgresql://", "postgres://"):
        assert forbidden not in content
