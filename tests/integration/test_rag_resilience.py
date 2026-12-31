"""Reproducible Phase 9 RAG/citation evaluation harness and resilience tests."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.knowledge.bm25_index import index_chunk_bm25_postings
from app.llm.exceptions import (
    LLMError,
    LLMInvalidOutputError,
    LLMQuotaError,
)
from app.llm.gemini import GeminiLLMProvider
from app.llm.models import LLMGenerationRequest, ModelStructuredAnswer
from app.llm.verification.claim_verifier import verify_model_answer
from app.main import create_app
from app.models.company import Company, CompanyIdentifier
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.intelligence import DocumentEntity
from app.models.knowledge import DocumentChunk
from app.rag.retrieval_pipeline import run_rag_pipeline


def _seed_eval_corpus(db: Session) -> dict[str, int]:
    now = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
    src = DataSource(name="eval_wire", provider_type="news", base_url="https://eval.example.com")
    db.add(src)
    db.flush()

    alpha = Company(canonical_name="Alpha Tech Inc.", primary_ticker="ALPH", sector="Technology")
    beta = Company(canonical_name="Beta Bank Corp.", primary_ticker="BBK", sector="Financials")
    db.add_all([alpha, beta])
    db.flush()
    for c in (alpha, beta):
        db.add(
            CompanyIdentifier(
                company_id=c.id,
                identifier_type="ticker",
                identifier_value=c.primary_ticker or "",
                normalized_value=(c.primary_ticker or "").lower(),
                source="sec",
            )
        )

    docs_spec = [
        (
            "alpha_q3_sec",
            "Alpha Tech Q3 2026 earnings beat with revenue of $10.0 billion",
            "SEC Form 10-Q reported Alpha Tech Inc. Q3 2026 revenue of $10.0 billion.",
            "SEC EDGAR",
            alpha,
        ),
        (
            "alpha_q3_wire",
            "Alpha Tech Q3 2026 revenue cited at $12.5 billion by analysts",
            "Independent report cited Q3 2026 revenue of $12.5 billion for Alpha Tech Inc.",
            "Financial Wire",
            alpha,
        ),
        (
            "alpha_reg",
            "Antitrust regulators open probe into Alpha Tech cloud contracts",
            "Regulatory investigation examines Alpha Tech Inc. enterprise licensing.",
            "Policy Daily",
            alpha,
        ),
        (
            "beta_div",
            "Beta Bank declares quarterly dividend increase of 8 percent",
            "Beta Bank Corp. raises quarterly dividend citing stable net interest income.",
            "Banking Times",
            beta,
        ),
        (
            "macro_fed",
            "Federal Reserve holds benchmark interest rate steady amid inflation easing",
            "FOMC statement keeps policy rate unchanged citing softer CPI inflation trends.",
            "Federal Reserve",
            None,
        ),
        (
            "macro_cpi",
            "Consumer price index cools to 2.6 percent annual inflation",
            "Headline CPI inflation eased year-over-year while core inflation remained sticky.",
            "Macro Desk",
            None,
        ),
    ]

    doc_ids: dict[str, int] = {}
    for idx, (key, title, snippet, pub, comp) in enumerate(docs_spec):
        doc = Document(
            source_id=src.id,
            document_type="news_article",
            title=title,
            snippet=snippet,
            original_url=f"https://eval.example.com/{key}",
            canonical_url=f"https://eval.example.com/{key}",
            publisher=pub,
            content_completeness="snippet_only",
            content_hash=f"{idx:064d}",
            published_at=now - timedelta(hours=idx * 4),
            ingested_at=now,
        )
        db.add(doc)
        db.flush()
        doc_ids[key] = doc.id
        if comp is not None:
            db.add(
                DocumentEntity(
                    document_id=doc.id,
                    company_id=comp.id,
                    entity_text=comp.canonical_name,
                    entity_type="company",
                    extraction_method="alias_dictionary",
                    confidence=0.95,
                    relevance_score=0.9,
                    is_primary_company=True,
                    resolution_status="resolved",
                )
            )
        chunk = DocumentChunk(
            document_id=doc.id,
            chunk_index=0,
            chunking_version="chunk-v1",
            chunk_text=f"{title}. {snippet}",
            chunk_hash=doc.content_hash,
            token_count=20,
            character_count=len(title) + len(snippet),
            content_type="snippet_only",
            embedding_status="pending",
        )
        db.add(chunk)
        db.flush()
        index_chunk_bm25_postings(db, chunk_id=chunk.id, chunk_text=chunk.chunk_text)

    db.commit()
    return doc_ids


def _ndcg_at_k(ranked_doc_ids: list[int], relevant_ids: set[int], k: int = 10) -> float:
    if not relevant_ids:
        return 1.0
    dcg = sum(
        1.0 / math.log2(idx + 2)
        for idx, did in enumerate(ranked_doc_ids[:k])
        if did in relevant_ids
    )
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / math.log2(idx + 2) for idx in range(ideal_hits))
    return (dcg / idcg) if idcg > 0 else 0.0


def test_reproducible_rag_retrieval_and_citation_evaluation(tmp_path: Path) -> None:
    db_path = tmp_path / "rag_eval.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    doc_ids = _seed_eval_corpus(db)

    eval_cases: list[tuple[str, set[int]]] = [
        (
            "Alpha Tech Q3 2026 revenue earnings",
            {doc_ids["alpha_q3_sec"], doc_ids["alpha_q3_wire"]},
        ),
        ("Alpha Tech antitrust regulatory probe", {doc_ids["alpha_reg"]}),
        ("Beta Bank quarterly dividend increase", {doc_ids["beta_div"]}),
        (
            "Federal Reserve interest rate CPI inflation",
            {doc_ids["macro_fed"], doc_ids["macro_cpi"]},
        ),
        ("Quantum computing space mining IPO on Mars", set()),  # insufficient evidence case
    ]

    recalls_5: list[float] = []
    precisions_5: list[float] = []
    mrrs: list[float] = []
    ndcgs_10: list[float] = []
    valid_citations = 0
    total_citations = 0

    for query, rel in eval_cases:
        res = run_rag_pipeline(
            db,
            query=query,
            embedding_provider=None,  # tests genuine Okapi BM25 sparse-only mode
            candidate_k=10,
            evidence_limit=5,
        )
        ranked = [e.document_id for e in res.selected_evidence]

        if not rel:
            assert res.sufficiency is not None
            assert res.sufficiency.status in ("insufficient", "partially_sufficient")
            continue

        hits_5 = sum(1 for did in ranked[:5] if did in rel)
        recalls_5.append(hits_5 / len(rel))
        precisions_5.append(hits_5 / max(1, len(ranked[:5])))
        ndcgs_10.append(_ndcg_at_k(ranked, rel, 10))
        rr = 0.0
        for idx, did in enumerate(ranked, start=1):
            if did in rel:
                rr = 1.0 / idx
                break
        mrrs.append(rr)
        assert res.citation_validation is not None
        valid_citations += res.citation_validation.valid_count
        total_citations += res.citation_validation.total_checked

    mean_recall_5 = sum(recalls_5) / len(recalls_5)
    mean_mrr = sum(mrrs) / len(mrrs)
    mean_ndcg = sum(ndcgs_10) / len(ndcgs_10)

    # Confirm genuine high retrieval quality on the deterministic corpus.
    assert mean_recall_5 == 1.0
    assert mean_mrr == 1.0
    assert mean_ndcg == 1.0
    assert total_citations > 0
    assert valid_citations == total_citations

    # Verify fabricated citations & ungrounded numbers are strictly rejected/flagged.
    conflict_res = run_rag_pipeline(
        db,
        query="Alpha Tech Q3 2026 revenue",
        embedding_provider=None,
        evidence_limit=5,
    )
    assert any(c.label == "potential_contradiction" for c in conflict_res.contradictions)

    bad_model_answer = ModelStructuredAnswer(
        answer="Alpha Tech revenue was $999 billion.",
        executive_summary="Fabricated figure and fake evidence ID.",
        key_findings=[
            {
                "claim_id": "f1",
                "claim_text": "Revenue reached $999 billion.",
                "claim_type": "verified_evidence",
                "evidence_ids": ["ev-fake-99"],
            }
        ],
    )
    verif = verify_model_answer(
        db,
        model_answer=bad_model_answer,
        supplied_evidence=conflict_res.selected_evidence,
    )
    assert verif.invalid_reference_count == 1
    assert verif.should_reject is True
    db.close()


@pytest.mark.anyio
async def test_gemini_resilience_matrix_no_paid_fallback() -> None:
    req = LLMGenerationRequest(
        system_instruction="Be grounded.",
        user_prompt="Summarize.",
    )

    async def _run(status_code: int, body: dict[str, object] | str, exc: Exception | None = None):
        def handler(_request: httpx.Request) -> httpx.Response:
            if exc is not None:
                raise exc
            if isinstance(body, str):
                return httpx.Response(status_code, text=body)
            return httpx.Response(status_code, json=body)

        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(transport=transport) as client:
            provider = GeminiLLMProvider(
                api_key="test-placeholder-key",
                model="gemini-3.5-flash-lite",
                max_retries=0,
                async_client=client,
            )
            return await provider.generate_structured(req, ModelStructuredAnswer)

    with pytest.raises(LLMQuotaError):
        await _run(429, {"error": {"message": "Rate limit exceeded for free tier"}})
    with pytest.raises(LLMError):
        await _run(400, {"error": {"message": "Bad request"}})
    with pytest.raises(LLMError):
        await _run(403, {"error": {"message": "API key forbidden"}})
    with pytest.raises(LLMError):
        await _run(503, {"error": {"message": "Service unavailable"}})
    with pytest.raises(LLMError):
        await _run(200, {}, exc=httpx.ReadTimeout("timeout"))
    with pytest.raises(LLMInvalidOutputError):
        await _run(
            200,
            {"candidates": [{"content": {"parts": [{"text": "not-json{{"}]}}]},
        )
    with pytest.raises(LLMInvalidOutputError):
        await _run(
            200,
            {"candidates": [{"content": {"parts": [{"text": json.dumps({"answer": "only"})}]}}]},
        )


def test_sqli_like_query_inputs_stay_safe_parameterized(tmp_path: Path) -> None:
    db_path = tmp_path / "sqli.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    settings = Settings(app_env="test", rate_limit_enabled=False, database_url=f"sqlite:///{db_path}")
    app = create_app(settings)

    def _override_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_db] = _override_db

    client = TestClient(app)
    payload = "' OR 1=1; DROP TABLE documents; --"
    assert client.get("/api/v1/news", params={"q": payload}).status_code == 200
    assert client.get("/api/v1/companies", params={"q": payload}).status_code == 200
    assert client.get("/api/v1/research/events", params={"event_type": payload}).status_code == 200
    assert client.get("/api/v1/news", params={"page": 1, "page_size": 10}).json()["total"] == 0
