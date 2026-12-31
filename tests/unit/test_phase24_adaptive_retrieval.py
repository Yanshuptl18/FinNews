"""Phase 24 unit tests: soft recency, intent-aware dynamic RRF, and abstention precision."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.base import Base
from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit
from app.models import company as _company_models  # noqa: F401
from app.models import document as _doc_models  # noqa: F401
from app.models import intelligence as _int_models  # noqa: F401
from app.rag.evidence.selector import SelectedEvidenceItem
from app.rag.query_understanding.rrf_weights import select_dynamic_rrf_weights
from app.rag.query_understanding.service import understand_query
from app.rag.query_understanding.temporal import parse_temporal_expression
from app.rag.reranking.reranker import CandidateContext, rerank_candidates
from app.rag.retrieval_pipeline import _is_metadata_only_detail_trap

EVAL_RAG_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "rag"
if str(EVAL_RAG_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_RAG_DIR))

from rag_eval_worker import _is_llm_refusal  # noqa: E402


def _make_hit(doc_id: int, pub_dt: datetime, *, score: float = 0.03) -> RankedChunkHit:
    return RankedChunkHit(
        provenance=ChunkProvenance(
            chunk_id=doc_id,
            document_id=doc_id,
            chunk_index=0,
            chunking_version="v1",
            chunk_text=f"SEC Form 8-K doc {doc_id}",
            content_type="metadata_only",
            content_start_offset=0,
            content_end_offset=18,
            title=f"Doc {doc_id}",
            publisher="U.S. Securities and Exchange Commission",
            source_name="sec_edgar",
            original_url=f"https://sec.gov/{doc_id}",
            published_at=pub_dt,
            ingested_at=pub_dt,
        ),
        score=score,
        dense_score=0.7,
        dense_rank=1,
        sparse_score=2.0,
        sparse_rank=1,
    )


def _meta_ev(doc_id: int, title: str, text: str) -> SelectedEvidenceItem:
    now = datetime(2026, 10, 30, tzinfo=UTC)
    return SelectedEvidenceItem(
        evidence_id=f"ev-{doc_id}",
        document_id=doc_id,
        chunk_id=doc_id,
        chunk_index=0,
        title=title,
        chunk_text=text,
        company_ids=(),
        event_ids=(),
        publisher="U.S. Securities and Exchange Commission",
        source_name="sec_edgar",
        original_url=f"https://sec.gov/{doc_id}",
        published_at=now,
        ingested_at=now,
        content_type="metadata_only",
        source_completeness="metadata_only",
        retrieval_score=0.03,
        dense_score=0.7,
        dense_rank=1,
        sparse_score=2.0,
        sparse_rank=1,
        rerank_score=0.6,
        rerank_components={},
        relevance_explanation="test",
    )


def test_recent_uses_soft_recency_while_explicit_ranges_remain_hard() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    db_session = sessionmaker(bind=engine)()
    ref = datetime(2026, 12, 31, tzinfo=UTC)

    # cmp-us-banks: "recent" MUST NOT impose a hard SQL since filter excluding JPM/BAC filings
    recent_t = parse_temporal_expression(
        "Compare recent SEC filings from JPMorgan Chase and Bank of America",
        reference_time=ref,
        recent_days=14,
    )
    assert recent_t.is_soft_recency is True
    assert recent_t.period_label == "recent_14_days"
    prepared = understand_query(
        db_session,
        "Compare recent SEC filings from JPMorgan Chase and Bank of America",
        reference_time=ref,
        recent_days=14,
    )
    assert prepared.merged_filters.since is None
    assert prepared.merged_filters.until is None

    # Explicit ranges keep hard SQL bounds
    explicit = understand_query(
        db_session,
        "SEC filings between 2026-10-01 and 2026-10-31",
        reference_time=ref,
    )
    assert explicit.merged_filters.since == datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
    assert explicit.merged_filters.until == datetime(2026, 10, 31, 23, 59, 59, tzinfo=UTC)

    # Reranker soft recency boost prefers newer filing while retaining older filing
    older = _make_hit(164, datetime(2026, 11, 20, tzinfo=UTC), score=0.03)
    newer = _make_hit(156, datetime(2026, 12, 29, tzinfo=UTC), score=0.03)
    ranked = rerank_candidates(
        hits=[older, newer],
        contexts={164: CandidateContext(), 156: CandidateContext()},
        reference_time=ref,
        soft_recency_boost=True,
    )
    assert ranked[0].hit.provenance.document_id == 156
    assert ranked[0].components["recency"] > ranked[1].components["recency"]
    assert {r.hit.provenance.document_id for r in ranked} == {156, 164}
    db_session.close()
    engine.dispose()


def test_dynamic_rrf_weights_only_adapt_pure_semantic_paraphrases() -> None:
    s = Settings(app_env="test")
    assert s.rrf_dynamic_enabled is False
    assert s.rrf_dense_weight == 1.0
    assert s.rrf_sparse_weight == 1.0

    # Pure conceptual paraphrases -> 2.0 : 0.5
    para = select_dynamic_rrf_weights(
        "Global banking regulators reviewing capital treatment of bank cryptocurrency holdings"
    )
    assert para.is_adaptive is True
    assert (para.dense_weight, para.sparse_weight) == (2.0, 0.5)
    assert para.reason == "pure_semantic_paraphrase"

    para_coop = select_dynamic_rrf_weights(
        "Online banking channel approvals for village and agricultural cooperative lenders in India"
    )
    assert (para_coop.dense_weight, para_coop.sparse_weight) == (2.0, 0.5)

    # Entity / form / regulator / temporal / mixed queries stay balanced 1.0 : 1.0
    assert select_dynamic_rrf_weights(
        "Apple Inc Form 10-K filing November 2026",
        resolved_company_ids=(1,),
        resolved_tickers=("AAPL",),
    ).is_adaptive is False

    assert select_dynamic_rrf_weights(
        "SEC corporate filings submitted in November 2026",
        temporal=parse_temporal_expression("SEC corporate filings submitted in November 2026"),
    ).is_adaptive is False

    assert select_dynamic_rrf_weights(
        "Compare recent SEC filings from JPMorgan Chase and Bank of America"
    ).is_adaptive is False

    assert select_dynamic_rrf_weights("ECB liquidity").is_adaptive is False
    assert select_dynamic_rrf_weights("policy update").is_adaptive is False


def test_abstention_precision_net_charge_off_and_llm_refusal_phrase() -> None:
    bac_meta = _meta_ev(
        165,
        "BANK OF AMERICA CORP /DE/ — Form 10-Q (2026-10-30)",
        "BANK OF AMERICA CORP /DE/ — Form 10-Q (2026-10-30)",
    )
    positives = (
        "What was Bank of America credit card net charge-off rate in October 2026?",
        "What was JPMorgan net charge offs in Q3 2026?",
        "What was the consumer loan delinquency rate reported in the Form 10-Q?",
        "What credit losses did Bank of America disclose in October 2026?",
    )
    for q in positives:
        assert _is_metadata_only_detail_trap(q, [bac_meta]) is True, q

    negatives = (
        "Bank of America Form 10-Q October 2026",
        "Compare recent SEC filings from JPMorgan Chase and Bank of America",
    )
    for q in negatives:
        assert _is_metadata_only_detail_trap(q, [bac_meta]) is False, q

    assert _is_llm_refusal(
        "The supplied evidence lacks any data regarding Bank of America's credit card "
        "net charge-off rate in October 2026."
    )
    assert not _is_llm_refusal(
        "Bank of America filed Form 10-Q on October 30, 2026 with the SEC."
    )
