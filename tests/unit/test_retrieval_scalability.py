"""Phase 22 unit tests: BM25 aliases, noise filter, reranker invariance, paired stats & CTE."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Float, func, select, text
from sqlalchemy.dialects import postgresql

from app.core.config import Settings
from app.knowledge.bm25_index import extract_bm25_alias_tokens
from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit
from app.knowledge.retrieval.sparse import _filter_high_df_noise_terms
from app.models.knowledge import Bm25Posting, Bm25Term
from app.rag.evaluation import (
    exact_sign_test_pvalue,
    holm_bonferroni_adjust,
    paired_bootstrap_delta_ci,
)
from app.rag.reranking.reranker import CandidateContext, rerank_candidates
from app.rag.reranking.weights import RerankWeights

EVAL_RAG_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "rag"
if str(EVAL_RAG_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_RAG_DIR))

from rag_eval_worker import _classify_abstention_source  # noqa: E402


def test_phase22_config_limits_and_expanded_official_sources() -> None:
    s = Settings(app_env="test")
    assert s.storage_limit_bytes == 536_870_912
    assert len(s.sec_edgar_cik_list) == 12
    assert len(s.rss_feed_list) == 15
    assert "0001067491" in s.sec_edgar_cik_list  # INFY ADR
    assert "0000019617" in s.sec_edgar_cik_list  # JPM


def test_bm25_alias_tokens_expand_iso_dates_and_regulators() -> None:
    sec_aliases = extract_bm25_alias_tokens(
        "Apple Inc. — Form 8-K (2026-11-09)",
        publisher="U.S. Securities and Exchange Commission",
        source_name="sec_edgar",
        published_at=datetime(2026, 11, 9, tzinfo=UTC),
    )
    assert "november" in sec_aliases
    assert "nov" in sec_aliases
    assert "sec" in sec_aliases
    assert "edgar" in sec_aliases
    assert "filings" in sec_aliases

    rbi_aliases = extract_bm25_alias_tokens(
        "Reserve Bank of India (Rural Co-operative Banks) Directions",
        publisher="NOTIFICATIONS FROM RBI",
        source_name="rss",
        published_at=datetime(2026, 12, 29, tzinfo=UTC),
    )
    assert "rbi" in rbi_aliases
    assert "december" in rbi_aliases


def test_high_df_noise_filter_drops_ubiquitous_year() -> None:
    filtered = _filter_high_df_noise_terms(
        ["sec", "filings", "november", "2026"],
        {"sec": 12, "filings": 10, "november": 6, "2026": 18},
        total_docs=25,
    )
    assert "2026" not in filtered
    assert set(filtered) == {"sec", "filings", "november"}

    # Never drop the sole query term even if high frequency
    assert _filter_high_df_noise_terms(["2026"], {"2026": 18}, total_docs=25) == ["2026"]


def _hybrid_hit(
    doc_id: int,
    *,
    rrf: float,
    dense_rank: int | None,
    sparse_rank: int | None,
    sparse_score: float,
    pub_dt: datetime,
) -> RankedChunkHit:
    return RankedChunkHit(
        provenance=ChunkProvenance(
            chunk_id=doc_id,
            document_id=doc_id,
            chunk_index=0,
            chunking_version="v1",
            chunk_text="Financial filing",
            content_type="metadata_only",
            content_start_offset=0,
            content_end_offset=16,
            title=f"Doc {doc_id}",
            publisher="Pub",
            source_name="sec_edgar",
            original_url=f"https://example.com/{doc_id}",
            published_at=pub_dt,
            ingested_at=pub_dt,
        ),
        score=rrf,
        dense_score=0.75 if dense_rank is not None else None,
        dense_rank=dense_rank,
        sparse_score=sparse_score if sparse_rank is not None else None,
        sparse_rank=sparse_rank,
    )


def test_reranker_no_double_counting_in_hybrid_and_rewards_period_match() -> None:
    w = RerankWeights()
    ref = datetime(2026, 12, 30, tzinfo=UTC)
    nov_hit = _hybrid_hit(
        5,
        rrf=0.032,
        dense_rank=1,
        sparse_rank=4,
        sparse_score=0.5,
        pub_dt=datetime(2026, 11, 9, tzinfo=UTC),
    )
    dec_hit = _hybrid_hit(
        4,
        rrf=0.030,
        dense_rank=5,
        sparse_rank=1,
        sparse_score=10.0,
        pub_dt=datetime(2026, 12, 29, tzinfo=UTC),
    )
    ranked = rerank_candidates(
        hits=[nov_hit, dec_hit],
        contexts={
            5: CandidateContext(source_type="sec_edgar"),
            4: CandidateContext(source_type="rss"),
        },
        weights=w,
        reference_time=ref,
        skip_recency_boost=True,
        explicit_temporal_bounds=(
            datetime(2026, 11, 1, 0, 0, tzinfo=UTC),
            datetime(2026, 11, 30, 23, 59, 59, tzinfo=UTC),
        ),
    )
    assert ranked[0].hit.provenance.document_id == 5
    # Must NOT double-count dense/sparse on top of hybrid RRF
    assert "sparse" not in ranked[0].components
    assert "dense" not in ranked[0].components
    assert ranked[0].components["temporal_match"] == w.temporal_match
    assert "temporal_match" not in ranked[1].components

    # Single-modality fallback DOES still include sparse component
    sparse_only = _hybrid_hit(
        9, rrf=5.0, dense_rank=None, sparse_rank=1, sparse_score=5.0, pub_dt=ref
    )
    r_fb = rerank_candidates(hits=[sparse_only], contexts={9: CandidateContext()})
    assert "sparse" in r_fb[0].components


def test_paired_stats_and_holm_bonferroni_adjustment() -> None:
    assert exact_sign_test_pvalue(0, 0) == 1.0
    assert exact_sign_test_pvalue(10, 0) < 0.005

    res = paired_bootstrap_delta_ci(
        [0.9, 0.85, 0.92, 0.88, 0.95, 0.91],
        [0.7, 0.72, 0.75, 0.71, 0.74, 0.70],
        n_bootstrap=500,
    )
    assert res["wins_a"] == 6
    assert res["wins_b"] == 0
    assert float(res["ci_95_low"]) > 0.0

    adj = holm_bonferroni_adjust([0.01, 0.04, 0.20])
    assert adj == [0.03, 0.08, 0.2]


def test_partial_coverage_note_distinct_from_llm_abstained() -> None:
    assert (
        _classify_abstention_source(
            answer_status="grounded_with_limitations",
            answer_text=(
                "Based on the available evidence, Microsoft Corp filed a Form 8-K report with "
                "the SEC. The provided evidence does not contain records of Form 10-K filings "
                "for other Big Tech companies."
            ),
            is_answerable=True,
        )
        == "partial_coverage_note"
    )
    assert (
        _classify_abstention_source(
            answer_status="grounded_with_limitations",
            answer_text="The supplied evidence does not contain Apple R&D figures.",
            is_answerable=False,
        )
        == "llm_abstained"
    )


def test_bm25_pg_cte_compiles_cleanly() -> None:
    doc_len_subq = (
        select(
            Bm25Posting.chunk_id.label("chunk_id"),
            func.sum(Bm25Posting.term_freq).label("doc_len"),
        )
        .group_by(Bm25Posting.chunk_id)
        .subquery("doc_lens")
    )
    idf_expr = func.ln(
        1.0
        + (
            (100.0 - func.cast(Bm25Term.doc_freq, Float) + 0.5)
            / (func.cast(Bm25Term.doc_freq, Float) + 0.5)
        )
    )
    tf_f = func.cast(Bm25Posting.term_freq, Float)
    dl_f = func.cast(doc_len_subq.c.doc_len, Float)
    term_bm25 = idf_expr * ((tf_f * 2.5) / (tf_f + 1.5 * (0.25 + 0.75 * (dl_f / 25.0))))
    cte = (
        select(
            Bm25Posting.chunk_id.label("chunk_id"),
            func.sum(term_bm25).label("bm25_score"),
            func.array_agg(Bm25Posting.term).label("matched_terms"),
        )
        .join(Bm25Term, Bm25Posting.term == Bm25Term.term)
        .join(doc_len_subq, Bm25Posting.chunk_id == doc_len_subq.c.chunk_id)
        .where(Bm25Posting.term.in_(["sec", "rbi"]))
        .group_by(Bm25Posting.chunk_id)
        .order_by(text("bm25_score DESC"), Bm25Posting.chunk_id.asc())
        .limit(10)
        .cte("top_bm25")
    )
    compiled = str(select(cte.c.chunk_id, cte.c.bm25_score).compile(dialect=postgresql.dialect()))
    assert "WITH top_bm25 AS" in compiled
    assert "ln(" in compiled.lower()
    assert "LIMIT" in compiled
