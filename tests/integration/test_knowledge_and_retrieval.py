"""Integration tests for knowledge-base migration, pipeline, cache, retrieval, APIs, and eval."""

from __future__ import annotations

import math
import subprocess
import sys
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
from app.intelligence.pipeline import IntelligencePipeline
from app.knowledge.embeddings.base import BaseEmbeddingProvider
from app.knowledge.embeddings.exceptions import EmbeddingQuotaError
from app.knowledge.evaluation import EvaluationCase, aggregate_metrics
from app.knowledge.pipeline import KnowledgeBasePipeline, global_knowledge_lock
from app.knowledge.query import prepare_query
from app.knowledge.retrieval.dense import search_dense
from app.knowledge.retrieval.hybrid import search_hybrid
from app.knowledge.retrieval.schemas import RetrievalFilters
from app.knowledge.retrieval.sparse import search_sparse_bm25
from app.main import create_app
from app.models.company import Company
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.knowledge import Bm25Posting, DocumentChunk, EmbeddingCache

DIMS = 4


def _synthetic_topic_vector(text: str) -> list[float]:
    """Deterministic 4D semantic test embedding (earnings, rates, layoffs, energy)."""
    lower = text.lower()
    raw = [
        1.0
        + (2.0 if any(w in lower for w in ("earnings", "revenue", "profit", "quarterly")) else 0.0),
        0.1
        + (
            2.5
            if any(w in lower for w in ("interest", "rate", "fed", "inflation", "fomc"))
            else 0.0
        ),
        0.1
        + (
            2.5
            if any(w in lower for w in ("layoffs", "workforce", "jobs", "restructuring"))
            else 0.0
        ),
        0.1 + (2.5 if any(w in lower for w in ("battery", "grid", "renewable", "solar")) else 0.0),
    ]
    norm = math.sqrt(sum(v * v for v in raw))
    return [v / norm for v in raw]


class MockEmbeddingProvider(BaseEmbeddingProvider):
    def __init__(self, *, fail_on_call: int | None = None, configured: bool = True) -> None:
        self.calls = 0
        self.fail_on_call = fail_on_call
        self._configured = configured

    @property
    def model_name(self) -> str:
        return "mock-embedding-v1"

    @property
    def dimensions(self) -> int:
        return DIMS

    def is_configured(self) -> tuple[bool, str | None]:
        if not self._configured:
            return False, "GEMINI_API_KEY is not configured."
        return True, None

    def embed_text(self, text: str) -> list[float]:
        return self.embed_batch([text])[0]

    def embed_batch(self, texts: list[str]) -> list[list[float]]:
        self.calls += 1
        if self.fail_on_call is not None and self.calls == self.fail_on_call:
            raise EmbeddingQuotaError("Simulated HTTP 429 quota exceeded")
        return [_synthetic_topic_vector(t) for t in texts]


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "finnews_phase4_test.db"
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


def _seed_corpus(session: Session) -> tuple[list[Document], list[Company]]:
    upsert_company_records(
        session,
        [
            CompanySeedRecord(
                canonical_name="Acme Semiconductor Inc.",
                primary_ticker="ACME",
                exchange="NASDAQ",
                country_code="USA",
                cik="0000100001",
                aliases=("Acme Semi",),
            ),
            CompanySeedRecord(
                canonical_name="Helios Grid Corp.",
                primary_ticker="HLGR",
                exchange="NYSE",
                country_code="USA",
                cik="0000200002",
            ),
        ],
    )
    rss = DataSource(name="rss", provider_type="rss", base_url="https://example.com/rss")
    gdelt = DataSource(name="gdelt", provider_type="gdelt", base_url="https://example.com/gdelt")
    session.add_all([rss, gdelt])
    session.flush()

    specs = [
        (
            rss.id,
            "Acme Semiconductor beats quarterly earnings and raises revenue guidance",
            "Acme Semiconductor ($ACME) reported record quarterly profit growth.",
            "snippet_only",
            datetime(2026, 12, 18, 10, 0, tzinfo=UTC),
            "Publisher A",
        ),
        (
            rss.id,
            "Federal Reserve holds benchmark interest rate steady amid cooling inflation",
            "FOMC statement emphasized data-dependent monetary policy decisions.",
            "snippet_only",
            datetime(2026, 12, 19, 14, 0, tzinfo=UTC),
            "Central Bank Press",
        ),
        (
            gdelt.id,
            "Regional manufacturer announces layoffs and workforce restructuring",
            "The company cited weak demand and rising input costs.",
            "snippet_only",
            datetime(2026, 12, 20, 8, 0, tzinfo=UTC),
            "Global Daily",
        ),
        (
            gdelt.id,
            "Helios Grid expands utility battery storage across solar farms",
            "New renewable grid capacity targets peak reliability.",
            "metadata_only",
            datetime(2026, 12, 20, 12, 0, tzinfo=UTC),
            "Energy Wire",
        ),
    ]
    docs: list[Document] = []
    for idx, (src_id, title, snippet, completeness, pub_dt, pub) in enumerate(specs, start=1):
        doc = Document(
            source_id=src_id,
            document_type="news_article",
            title=title,
            snippet=snippet,
            original_url=f"https://example.com/doc-{idx}",
            canonical_url=f"https://example.com/doc-{idx}",
            publisher=pub,
            language="en",
            published_at=pub_dt,
            content_hash=compute_content_hash(title=title, publisher=pub, snippet=snippet),
            content_completeness=completeness,
        )
        session.add(doc)
        docs.append(doc)
    session.commit()

    # Run Phase 3 so company entities & event links exist for filtered retrieval.
    IntelligencePipeline().process_batch(session, batch_size=20)
    companies = list(session.scalars(select(Company).order_by(Company.id)).all())
    return docs, companies


def test_alembic_upgrade_and_downgrade_on_sqlite(tmp_path: Path) -> None:
    db_file = tmp_path / "alembic_roundtrip.db"
    backend_dir = Path(__file__).resolve().parents[2] / "backend"
    env = {"DATABASE_URL": f"sqlite:///{db_file.as_posix()}"}
    import os

    full_env = {**os.environ, **env}
    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=backend_dir,
        env=full_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0, up.stderr

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "base"],
        cwd=backend_dir,
        env=full_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert down.returncode == 0, down.stderr


def test_knowledge_pipeline_cache_partial_failure_and_filters(sqlite_session: Session) -> None:
    docs, companies = _seed_corpus(sqlite_session)
    acme = companies[0]
    provider = MockEmbeddingProvider()
    pipeline = KnowledgeBasePipeline(embedding_provider=provider, embedding_batch_size=10)

    # First run indexes all 4 docs and populates embedding cache.
    stats1 = pipeline.run(sqlite_session, batch_size=10)
    assert stats1.documents_processed == 4
    assert stats1.chunks_created == 4
    assert stats1.embeddings_generated == 4
    assert stats1.cache_hits == 0
    assert stats1.bm25_terms_indexed > 0
    assert len(sqlite_session.scalars(select(EmbeddingCache)).all()) == 4
    assert len(sqlite_session.scalars(select(Bm25Posting)).all()) > 0

    # Force rerun hits cache (0 new API embedding calls!).
    calls_before = provider.calls
    stats_cached = pipeline.run(sqlite_session, batch_size=10, force=True)
    assert stats_cached.cache_hits == 4
    assert stats_cached.embeddings_generated == 0
    assert provider.calls == calls_before

    # Dense retrieval + company filter.
    dense_res = search_dense(
        sqlite_session,
        query="quarterly earnings and revenue",
        embedding_provider=provider,
        top_k=3,
    )
    assert dense_res.hits[0].provenance.document_id == docs[0].id

    # Sparse BM25 retrieval + date filter.
    sparse_res = search_sparse_bm25(
        sqlite_session,
        query="FOMC monetary policy interest rate",
        top_k=3,
    )
    assert sparse_res.hits[0].provenance.document_id == docs[1].id
    assert "fomc" in sparse_res.hits[0].matched_terms

    # Filter by company returns only Acme doc.
    filtered = search_sparse_bm25(
        sqlite_session,
        query="earnings revenue",
        filters=RetrievalFilters(company_ids=(acme.id,)),
        top_k=5,
    )
    assert len(filtered.hits) == 1
    assert filtered.hits[0].provenance.document_id == docs[0].id

    # Metadata-only restricted document keeps honest content_type.
    helios_chunk = sqlite_session.scalar(
        select(DocumentChunk).where(DocumentChunk.document_id == docs[3].id)
    )
    assert helios_chunk is not None
    assert helios_chunk.content_type == "metadata_only"

    # Query understanding reuses Phase 3 entity resolution without inventing matches.
    pq = prepare_query(sqlite_session, "$ACME earnings since 2026-12-18 source:rss")
    assert acme.id in pq.resolved_company_ids
    assert pq.since is not None and pq.source_hints == ("rss",)

    # Hybrid RRF succeeds and combines both signals.
    hybrid_res = search_hybrid(
        sqlite_session,
        query="Federal Reserve interest rate inflation",
        embedding_provider=provider,
        top_k=3,
    )
    assert hybrid_res.mode == "hybrid_rrf"
    assert hybrid_res.degraded is False
    assert hybrid_res.hits[0].provenance.document_id == docs[1].id

    # Graceful sparse-only fallback when embedding provider is unconfigured.
    fallback = search_hybrid(
        sqlite_session,
        query="layoffs workforce",
        embedding_provider=MockEmbeddingProvider(configured=False),
        top_k=3,
    )
    assert fallback.mode == "sparse_only_fallback"
    assert fallback.degraded is True
    assert fallback.hits[0].provenance.document_id == docs[2].id


def test_knowledge_pipeline_partial_batch_failure_preserves_prior_batches(
    sqlite_session: Session,
) -> None:
    _seed_corpus(sqlite_session)
    provider = MockEmbeddingProvider(fail_on_call=2)
    pipeline = KnowledgeBasePipeline(embedding_provider=provider, embedding_batch_size=2)
    stats = pipeline.run(sqlite_session, batch_size=4)
    assert stats.embeddings_generated == 2
    assert stats.embeddings_failed == 2
    assert len(stats.errors) == 1

    # Retrying failed chunks succeeds with a healthy provider.
    healthy = MockEmbeddingProvider()
    retry_pipeline = KnowledgeBasePipeline(embedding_provider=healthy, embedding_batch_size=2)
    retry_stats = retry_pipeline.run(sqlite_session, batch_size=4, retry_failed=True)
    assert retry_stats.embeddings_generated == 2
    assert retry_stats.embeddings_failed == 0


def test_synthetic_retrieval_evaluation_comparison(sqlite_session: Session) -> None:
    docs, _companies = _seed_corpus(sqlite_session)
    provider = MockEmbeddingProvider()
    KnowledgeBasePipeline(embedding_provider=provider).run(sqlite_session, batch_size=10)

    cases = [
        EvaluationCase("earnings", "quarterly revenue profit", frozenset({docs[0].id}), "semantic"),
        EvaluationCase("rates", "FOMC interest rate", frozenset({docs[1].id}), "exact_event"),
        EvaluationCase(
            "layoffs", "workforce restructuring jobs", frozenset({docs[2].id}), "sparse"
        ),
        EvaluationCase("solar", "battery solar grid", frozenset({docs[3].id}), "metadata_only"),
        EvaluationCase("empty", "cryptocurrency mining rig", frozenset(), "no_match"),
    ]

    dense_runs, sparse_runs, hybrid_runs = [], [], []
    for case in cases:
        d = search_dense(sqlite_session, query=case.query, embedding_provider=provider, top_k=2)
        s = search_sparse_bm25(sqlite_session, query=case.query, top_k=2)
        h = search_hybrid(
            sqlite_session, query=case.query, embedding_provider=provider, top_k=2
        )
        # Dense returns cosine similarity even for unrelated queries; only sparse/hybrid check hits.
        if case.relevant_doc_ids:
            dense_runs.append(
                ([x.provenance.document_id for x in d.hits], case.relevant_doc_ids, d.latency_ms)
            )
            sparse_runs.append(
                ([x.provenance.document_id for x in s.hits], case.relevant_doc_ids, s.latency_ms)
            )
            hybrid_runs.append(
                ([x.provenance.document_id for x in h.hits], case.relevant_doc_ids, h.latency_ms)
            )

    m_dense = aggregate_metrics(mode="dense", k=2, results=dense_runs)
    m_sparse = aggregate_metrics(mode="sparse_bm25", k=2, results=sparse_runs)
    m_hybrid = aggregate_metrics(mode="hybrid_rrf", k=2, results=hybrid_runs)
    assert m_dense.recall_at_k == 1.0
    assert m_sparse.recall_at_k == 1.0
    assert m_hybrid.recall_at_k == 1.0
    assert m_hybrid.mrr == 1.0


def test_phase4_public_apis_and_degraded_modes(sqlite_session: Session) -> None:
    docs, _companies = _seed_corpus(sqlite_session)
    settings = Settings(app_env="test", rate_limit_enabled=False, gemini_api_key="")
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: sqlite_session

    with TestClient(app) as client:
        # Index chunks & BM25 without needing GEMINI_API_KEY.
        idx_resp = client.post("/api/v1/knowledge/index", json={"batch_size": 10, "embed": False})
        assert idx_resp.status_code == 200
        assert idx_resp.json()["chunks_created"] == 4

        status_resp = client.get("/api/v1/knowledge/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["chunks_total"] == 4
        assert status_resp.json()["embedding_configured"] is False

        chunks_resp = client.get(f"/api/v1/knowledge/documents/{docs[0].id}/chunks")
        assert chunks_resp.status_code == 200
        assert chunks_resp.json()["total"] == 1
        assert client.get("/api/v1/knowledge/documents/999999/chunks").status_code == 404

        # Dense without GEMINI_API_KEY returns controlled 503.
        dense_resp = client.post("/api/v1/retrieval/dense", json={"query": "earnings", "top_k": 5})
        assert dense_resp.status_code == 503

        # Sparse BM25 works fully without any API key.
        sparse_resp = client.post(
            "/api/v1/retrieval/sparse", json={"query": "FOMC interest rate", "top_k": 5}
        )
        assert sparse_resp.status_code == 200
        assert sparse_resp.json()["hits"][0]["document_id"] == docs[1].id

        # Hybrid degrades gracefully to sparse_only_fallback.
        hybrid_resp = client.post(
            "/api/v1/retrieval/hybrid", json={"query": "Acme revenue profit", "top_k": 5}
        )
        assert hybrid_resp.status_code == 200
        assert hybrid_resp.json()["degraded"] is True
        assert hybrid_resp.json()["mode"] == "sparse_only_fallback"
        assert hybrid_resp.json()["hits"][0]["document_id"] == docs[0].id

        # Overlap guard returns 409 Conflict.
        with global_knowledge_lock.try_acquire() as acquired:
            assert acquired is True
            blocked = client.post("/api/v1/knowledge/index", json={"batch_size": 5})
            assert blocked.status_code == 409
