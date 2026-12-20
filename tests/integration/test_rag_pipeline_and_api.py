"""Integration tests for Phase 5 RAG pipeline, citations, evaluation, and public APIs."""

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
from app.intelligence.pipeline import IntelligencePipeline
from app.knowledge.pipeline import KnowledgeBasePipeline
from app.main import create_app
from app.models.company import Company
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.knowledge import DocumentChunk
from app.rag.citations.validator import CitationInput, validate_citations
from app.rag.evaluation import compare_ranking_before_after, ndcg_at_k
from app.rag.retrieval_pipeline import run_rag_pipeline


@pytest.fixture
def sqlite_session(tmp_path: Path) -> Generator[Session, None, None]:
    db_path = tmp_path / "finnews_phase5_test.db"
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


def _seed_phase5_corpus(
    session: Session,
) -> tuple[list[Document], list[DocumentChunk], list[Company]]:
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
                canonical_name="Zenith Robotics Corp.",
                primary_ticker="ZNTH",
                exchange="NYSE",
                country_code="USA",
                cik="0000200002",
                aliases=("Zenith Robotics",),
            ),
        ],
    )
    rss = DataSource(name="rss", provider_type="rss", base_url="https://example.com/rss")
    sec = DataSource(name="sec_edgar", provider_type="sec_edgar", base_url="https://data.sec.gov/")
    session.add_all([rss, sec])
    session.flush()

    specs = [
        (
            sec.id,
            "Acme Semiconductor Q3 2026 earnings release reports revenue of $10 billion",
            (
                "Official Form 10-Q filing reports Acme Q3 2026 revenue of $10 billion "
                "and profit growth."
            ),
            "regulatory_filing",
            "U.S. Securities and Exchange Commission",
            datetime(2026, 12, 19, 10, 0, tzinfo=UTC),
        ),
        (
            rss.id,
            "Acme Semiconductor Q3 2026 earnings report cites $14 billion revenue",
            "Second publisher reports conflicting Acme Q3 2026 revenue of $14 billion.",
            "news_article",
            "Market Observer",
            datetime(2026, 12, 20, 8, 0, tzinfo=UTC),
        ),
        (
            rss.id,
            "Zenith Robotics faces SEC regulatory investigation over disclosures",
            "Zenith Robotics ($ZNTH) disclosed an SEC regulatory probe and legal review.",
            "news_article",
            "Global Press",
            datetime(2026, 12, 20, 9, 0, tzinfo=UTC),
        ),
    ]
    docs: list[Document] = []
    for idx, (src_id, title, snippet, dtype, pub, dt) in enumerate(specs, start=1):
        doc = Document(
            source_id=src_id,
            document_type=dtype,
            title=title,
            snippet=snippet,
            original_url=f"https://example.com/p5-{idx}",
            canonical_url=f"https://example.com/p5-{idx}",
            publisher=pub,
            language="en",
            published_at=dt,
            content_hash=compute_content_hash(title=title, publisher=pub, snippet=snippet),
            content_completeness="snippet_only",
        )
        session.add(doc)
        docs.append(doc)
    session.commit()

    IntelligencePipeline().process_batch(session, batch_size=20)
    KnowledgeBasePipeline(embedding_provider=None).run(session, batch_size=20, embed=False)
    chunks = list(session.scalars(select(DocumentChunk).order_by(DocumentChunk.id)).all())
    companies = list(session.scalars(select(Company).order_by(Company.id)).all())
    return docs, chunks, companies


def test_citation_validator_catches_invalid_and_mismatched_references(
    sqlite_session: Session,
) -> None:
    docs, chunks, _companies = _seed_phase5_corpus(sqlite_session)
    report = validate_citations(
        sqlite_session,
        [
            CitationInput(
                citation_id="ok-1",
                document_id=docs[0].id,
                chunk_id=chunks[0].id,
                source_url=docs[0].original_url,
                content_type=chunks[0].content_type,
            ),
            CitationInput(citation_id="bad-doc", document_id=99999, chunk_id=chunks[0].id),
            CitationInput(citation_id="bad-chunk", document_id=docs[0].id, chunk_id=99999),
            CitationInput(
                citation_id="mismatch",
                document_id=docs[0].id,
                chunk_id=chunks[1].id,
            ),
            CitationInput(
                citation_id="bad-url",
                document_id=docs[0].id,
                chunk_id=chunks[0].id,
                source_url="https://fake.example.com/invented",
            ),
        ],
    )
    assert report.total_checked == 5
    assert report.valid_count == 1
    assert report.invalid_count == 4
    assert report.validity_rate == 0.2
    assert report.results[0].citation is not None
    assert report.results[0].citation.publisher == "U.S. Securities and Exchange Commission"
    assert report.results[3].is_valid is False


def test_full_rag_pipeline_works_without_gemini_key_and_handles_insufficient_evidence(
    sqlite_session: Session,
) -> None:
    docs, _chunks, _companies = _seed_phase5_corpus(sqlite_session)

    # Complex comparison query with conflicting Acme revenue figures.
    result = run_rag_pipeline(
        sqlite_session,
        query="Compare Q3 2026 earnings and regulatory risks of $ACME and $ZNTH",
        embedding_provider=None,
        reference_time=datetime(2026, 12, 20, 12, 0, tzinfo=UTC),
    )
    assert result.retrieval_mode == "sparse_only_fallback"
    assert result.degraded is True
    assert result.query_understanding.intent.primary_intent == "competitor_comparison"
    assert len(result.query_understanding.subqueries) >= 2
    assert len(result.selected_evidence) >= 2
    assert result.citation_validation is not None
    assert result.citation_validation.validity_rate == 1.0
    assert any(c.label == "potential_contradiction" for c in result.contradictions)
    assert result.sufficiency is not None
    # Contradiction present -> never marks blindly "sufficient".
    assert result.sufficiency.status == "partially_sufficient"
    assert result.timings.total_ms >= 0.0

    # Verify synthetic nDCG & rerank ablation helper mathematically.
    assert ndcg_at_k([docs[0].id, docs[2].id], frozenset({docs[0].id, docs[1].id}), k=2) < 1.0
    ablation = compare_ranking_before_after(
        pairs=[
            ([docs[2].id, docs[0].id], [docs[0].id, docs[2].id], frozenset({docs[0].id})),
        ],
        k=2,
    )
    assert ablation.ndcg_after >= ablation.ndcg_before
    assert ablation.ndcg_delta > 0

    # Query with zero corpus evidence must report "insufficient", never fabricate!
    empty_res = run_rag_pipeline(
        sqlite_session,
        query="quantum computing fusion reactor patent",
        embedding_provider=None,
    )
    assert empty_res.selected_evidence == []
    assert empty_res.sufficiency is not None
    assert empty_res.sufficiency.status == "insufficient"


def test_phase5_public_apis(sqlite_session: Session) -> None:
    docs, chunks, _companies = _seed_phase5_corpus(sqlite_session)
    settings = Settings(app_env="test", rate_limit_enabled=False, gemini_api_key="")
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = lambda: sqlite_session

    with TestClient(app) as client:
        status_resp = client.get("/api/v1/rag/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["llm_answer_generation_enabled"] is False

        prep = client.post(
            "/api/v1/rag/query/prepare",
            json={"query": "Compare earnings and regulatory risks of $ACME and $ZNTH"},
        )
        assert prep.status_code == 200
        assert prep.json()["primary_intent"] == "competitor_comparison"
        assert len(prep.json()["subqueries"]) >= 2

        ret = client.post(
            "/api/v1/rag/retrieve",
            json={"query": "Acme Q3 2026 earnings revenue", "evidence_limit": 5},
        )
        assert ret.status_code == 200
        body = ret.json()
        assert body["degraded"] is True
        assert body["citation_validation"]["validity_rate"] == 1.0
        assert any(c["label"] == "potential_contradiction" for c in body["contradictions"])

        ev_resp = client.post(
            "/api/v1/rag/evidence/select",
            json={"query": "Zenith regulatory investigation"},
        )
        assert ev_resp.status_code == 200
        assert ev_resp.json()["evidence"][0]["document_id"] == docs[2].id

        cit_resp = client.post(
            "/api/v1/rag/citations/validate",
            json={
                "citations": [
                    {
                        "citation_id": "c1",
                        "document_id": docs[0].id,
                        "chunk_id": chunks[0].id,
                    }
                ]
            },
        )
        assert cit_resp.status_code == 200
        assert cit_resp.json()["valid_count"] == 1

        contra_resp = client.post(
            "/api/v1/rag/contradictions/detect",
            json={
                "claims": [
                    {
                        "document_id": 1,
                        "chunk_id": 1,
                        "publisher": "Pub A",
                        "text": "Acme Q3 2026 revenue was $10 billion.",
                        "company_ids": [1],
                    },
                    {
                        "document_id": 2,
                        "chunk_id": 2,
                        "publisher": "Pub B",
                        "text": "Acme Q3 2026 revenue was $14 billion.",
                        "company_ids": [1],
                    },
                ]
            },
        )
        assert contra_resp.status_code == 200
        assert contra_resp.json()[0]["label"] == "potential_contradiction"
