"""Explainable deterministic multi-signal reranking engine (no neural downloads)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.knowledge.retrieval.schemas import RankedChunkHit
from app.rag.reranking.weights import RerankWeights

# Conservative source-type reliability metadata (NOT factual truth guarantees).
SOURCE_TYPE_RELIABILITY: dict[str, float] = {
    "sec_edgar": 1.0,
    "fred": 0.95,
    "world_bank": 0.95,
    "rss": 0.80,
    "gdelt": 0.65,
}

COMPLETENESS_SCORE: dict[str, float] = {
    "permitted_full_text": 1.0,
    "snippet_only": 0.70,
    "metadata_only": 0.40,
}


@dataclass(frozen=True)
class CandidateContext:
    """Database-verified metadata joined per candidate chunk prior to reranking."""

    company_ids: tuple[int, ...] = ()
    primary_company_id: int | None = None
    event_ids: tuple[int, ...] = ()
    event_types: tuple[str, ...] = ()
    is_likely_syndicated: bool = False
    event_relationship: str | None = None
    source_type: str = "rss"
    matched_subqueries: tuple[str, ...] = ()


@dataclass(frozen=True)
class RerankedCandidate:
    """Candidate chunk paired with reranked score and full component breakdown."""

    hit: RankedChunkHit
    context: CandidateContext
    rerank_score: float
    components: dict[str, float] = field(default_factory=dict)
    explanation: str = ""


def _compute_recency_score(
    published_at: datetime | None,
    *,
    reference_time: datetime,
    half_life_days: float = 14.0,
) -> float | None:
    if published_at is None:
        return None
    pub_utc = (
        published_at.replace(tzinfo=UTC)
        if published_at.tzinfo is None
        else published_at.astimezone(UTC)
    )
    age_days = max(0.0, (reference_time - pub_utc).total_seconds() / 86400.0)
    return round(math.exp(-math.log(2.0) * (age_days / max(1.0, half_life_days))), 4)


def rerank_candidates(
    *,
    hits: list[RankedChunkHit],
    contexts: dict[int, CandidateContext],
    query_company_ids: tuple[int, ...] = (),
    query_tickers: tuple[str, ...] = (),
    query_event_types: tuple[str, ...] = (),
    weights: RerankWeights | None = None,
    reference_time: datetime | None = None,
    skip_recency_boost: bool = False,
    soft_recency_boost: bool = False,
    explicit_temporal_bounds: tuple[datetime, datetime] | None = None,
) -> list[RerankedCandidate]:
    """Rerank retrieved candidates deterministically without inventing missing signals."""
    if not hits:
        return []

    w = weights or RerankWeights()
    now = reference_time.astimezone(UTC) if reference_time else datetime.now(UTC)

    # Normalize present scores strictly across the candidate set.
    max_rrf = max((h.score for h in hits if h.score > 0), default=0.0)
    sparse_vals = [
        h.sparse_score for h in hits if h.sparse_score is not None and h.sparse_score > 0
    ]
    max_sparse = max(sparse_vals, default=0.0)

    q_company_set = set(query_company_ids)
    q_event_set = {et.lower() for et in query_event_types}
    q_ticker_set = {tk.upper() for tk in query_tickers}

    reranked: list[RerankedCandidate] = []
    for hit in hits:
        cid = hit.provenance.chunk_id
        ctx = contexts.get(cid, CandidateContext())
        components: dict[str, float] = {}
        reasons: list[str] = []

        # Base hybrid/retrieval score (always present from retrieval stage).
        if max_rrf > 0:
            norm_rrf = max(0.0, min(1.0, hit.score / max_rrf))
            components["rrf"] = round(w.rrf * norm_rrf, 6)

        # Component dense/sparse signals ONLY in single-modality fallback mode.
        # In true hybrid RRF (both dense_rank and sparse_rank present), RRF already
        # fuses both rankers — adding raw BM25/dense scores back causes outlier terms
        # (like a single month word) to overturn consensus RRF rankings.
        is_hybrid_rrf = hit.dense_rank is not None and hit.sparse_rank is not None
        if not is_hybrid_rrf:
            if hit.dense_score is not None:
                norm_dense = max(0.0, min(1.0, (hit.dense_score + 1.0) / 2.0))
                components["dense"] = round(w.dense * norm_dense, 6)
            if hit.sparse_score is not None and max_sparse > 0:
                norm_sparse = max(0.0, min(1.0, hit.sparse_score / max_sparse))
                components["sparse"] = round(w.sparse * norm_sparse, 6)

        # Soft explicit calendar-period match boost (e.g., "November 2026", "Dec 29 2026").
        if explicit_temporal_bounds is not None and hit.provenance.published_at is not None:
            win_start, win_end = explicit_temporal_bounds
            pub = hit.provenance.published_at
            pub_utc = pub.replace(tzinfo=UTC) if pub.tzinfo is None else pub.astimezone(UTC)
            if win_start <= pub_utc <= win_end:
                components["temporal_match"] = round(w.temporal_match, 6)
                reasons.append("published in requested period")

        # Exact company entity match.
        cand_company_set = set(ctx.company_ids)
        if q_company_set and (cand_company_set & q_company_set):
            components["company_match"] = round(w.company_match, 6)
            reasons.append("matched company entity")

        # Explicit ticker mention in chunk text.
        if q_ticker_set:
            upper_text = hit.provenance.chunk_text.upper()
            if any(tk in upper_text for tk in q_ticker_set):
                components["ticker_match"] = round(w.ticker_match, 6)
                reasons.append("explicit ticker match")

        # Primary company relevance boost.
        if q_company_set and ctx.primary_company_id in q_company_set:
            components["primary_company"] = round(w.primary_company, 6)
            reasons.append("primary company focus")

        # Event taxonomy alignment.
        cand_event_set = {et.lower() for et in ctx.event_types}
        if q_event_set and (cand_event_set & q_event_set):
            components["event_match"] = round(w.event_match, 6)
            reasons.append("aligned event type")

        # Time decay recency (never equated with factual truth).
        # Skip when query requests an explicit historical calendar month/year/date
        # so newer unrelated documents cannot displace exact-period matches.
        if not skip_recency_boost:
            recency = _compute_recency_score(hit.provenance.published_at, reference_time=now)
            if recency is not None:
                eff_recency_w = w.recency * 2.5 if soft_recency_boost else w.recency
                components["recency"] = round(eff_recency_w * recency, 6)
                if soft_recency_boost and recency >= 0.4:
                    reasons.append("soft recency boost")

        # Source completeness signal.
        comp_val = COMPLETENESS_SCORE.get(hit.provenance.content_type)
        if comp_val is not None:
            components["completeness"] = round(w.completeness * comp_val, 6)

        # Source-type metadata reliability (conservative heuristic).
        rel_val = SOURCE_TYPE_RELIABILITY.get(ctx.source_type.lower())
        if rel_val is not None:
            components["source_reliability"] = round(w.source_reliability * rel_val, 6)

        # Syndication / duplicate penalty.
        if ctx.is_likely_syndicated:
            components["syndication_penalty"] = round(-w.syndication_penalty, 6)
            reasons.append("syndication penalty applied")

        total = round(sum(components.values()), 6)
        explanation = (
            "; ".join(reasons) if reasons else "ranked by retrieval relevance and source metadata"
        )
        reranked.append(
            RerankedCandidate(
                hit=hit,
                context=ctx,
                rerank_score=total,
                components=components,
                explanation=explanation,
            )
        )

    reranked.sort(key=lambda item: (-item.rerank_score, item.hit.provenance.chunk_id))
    return reranked
