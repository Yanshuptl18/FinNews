"""Unit tests for intent classification, temporal parsing, decomposition, and reranking."""

from datetime import UTC, datetime

from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit
from app.rag.query_understanding.decomposer import decompose_query
from app.rag.query_understanding.intent import classify_intent
from app.rag.query_understanding.temporal import parse_temporal_expression
from app.rag.reranking.reranker import CandidateContext, rerank_candidates
from app.rag.reranking.weights import RerankWeights


def test_intent_classification_and_unknown_staying_unknown() -> None:
    comp = classify_intent("Compare recent earnings and regulatory risks of Acme and Zenith")
    assert comp.primary_intent == "competitor_comparison"
    assert "earnings_analysis" in comp.secondary_intents
    assert "regulatory_developments" in comp.secondary_intents

    rates = classify_intent("Latest FOMC interest rate decision")
    assert rates.primary_intent == "interest_rate_developments"

    unknown = classify_intent("hello purple banana toaster")
    assert unknown.primary_intent == "unknown"
    assert unknown.secondary_intents == ()


def test_temporal_expression_parsing_relative_and_periods() -> None:
    ref = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    between = parse_temporal_expression(
        "news between 2026-10-01 and 2026-10-15", reference_time=ref
    )
    assert between.since == datetime(2026, 10, 1, 0, 0, tzinfo=UTC)
    assert between.until == datetime(2026, 10, 15, 23, 59, 59, tzinfo=UTC)

    q3 = parse_temporal_expression("Acme Q3 2026 earnings", reference_time=ref)
    assert q3.period_label == "Q3_2026"
    assert q3.since == datetime(2026, 7, 1, 0, 0, tzinfo=UTC)
    assert q3.until == datetime(2026, 9, 30, 23, 59, 59, tzinfo=UTC)

    prev_month = parse_temporal_expression("inflation last month", reference_time=ref)
    assert prev_month.period_label == "previous_month_2026_11"

    prev_q = parse_temporal_expression("earnings previous quarter", reference_time=ref)
    assert prev_q.period_label == "previous_quarter_Q3_2026"

    prev_y = parse_temporal_expression("revenue previous year", reference_time=ref)
    assert prev_y.period_label == "previous_year_2025"

    recent = parse_temporal_expression("recent developments", reference_time=ref, recent_days=10)
    assert recent.period_label == "recent_10_days"
    assert recent.since == datetime(2026, 12, 10, 0, 0, tzinfo=UTC)


def test_query_decomposer_splits_comparison_and_respects_bound() -> None:
    subqueries = decompose_query(
        original_query="Compare earnings and regulatory risks of Acme and Zenith",
        resolved_companies=[(1, "Acme Corp"), (2, "Zenith Inc")],
        intents=("competitor_comparison", "earnings_analysis", "regulatory_developments"),
        max_subqueries=4,
    )
    assert len(subqueries) == 4
    texts = [sq.query_text for sq in subqueries]
    assert "Acme Corp earnings" in texts
    assert "Zenith Inc regulatory developments" in texts
    assert all(sq.parent_query.startswith("Compare") for sq in subqueries)


def _hit(
    cid: int,
    *,
    score: float,
    dense_score: float | None,
    sparse_score: float | None,
    pub_dt: datetime,
    text: str = "Sample chunk",
    content_type: str = "snippet_only",
) -> RankedChunkHit:
    return RankedChunkHit(
        provenance=ChunkProvenance(
            chunk_id=cid,
            document_id=cid,
            chunk_index=0,
            chunking_version="chunk-v1",
            chunk_text=text,
            content_type=content_type,
            content_start_offset=0,
            content_end_offset=len(text),
            title=f"Doc {cid}",
            publisher=f"Publisher {cid}",
            source_name="rss",
            original_url=f"https://example.com/{cid}",
            published_at=pub_dt,
            ingested_at=pub_dt,
        ),
        score=score,
        dense_score=dense_score,
        sparse_score=sparse_score,
    )


def test_reranker_rewards_exact_company_event_penalizes_syndication_and_skips_missing() -> None:
    ref = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    hits = [
        _hit(
            1,
            score=0.03,
            dense_score=None,
            sparse_score=3.0,
            pub_dt=datetime(2026, 12, 1, tzinfo=UTC),
            text="Generic mention of market activity.",
        ),
        _hit(
            2,
            score=0.025,
            dense_score=None,
            sparse_score=2.5,
            pub_dt=datetime(2026, 12, 20, tzinfo=UTC),
            text="Acme ($ACME) earnings beat expectations.",
            content_type="permitted_full_text",
        ),
        _hit(
            3,
            score=0.028,
            dense_score=None,
            sparse_score=2.8,
            pub_dt=datetime(2026, 12, 19, tzinfo=UTC),
            text="Syndicated copy of Acme earnings.",
        ),
    ]
    contexts = {
        1: CandidateContext(source_type="gdelt"),
        2: CandidateContext(
            company_ids=(10,),
            primary_company_id=10,
            event_types=("earnings_announcement",),
            source_type="sec_edgar",
        ),
        3: CandidateContext(
            company_ids=(10,),
            primary_company_id=10,
            event_types=("earnings_announcement",),
            is_likely_syndicated=True,
            source_type="gdelt",
        ),
    }

    ranked = rerank_candidates(
        hits=hits,
        contexts=contexts,
        query_company_ids=(10,),
        query_tickers=("ACME",),
        query_event_types=("earnings_announcement",),
        weights=RerankWeights(),
        reference_time=ref,
    )
    assert ranked[0].hit.provenance.chunk_id == 2
    # Missing dense score MUST NOT be fabricated into components.
    assert "dense" not in ranked[0].components
    synd = next(r for r in ranked if r.hit.provenance.chunk_id == 3)
    assert synd.components["syndication_penalty"] < 0
