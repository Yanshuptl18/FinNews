"""Configurable deterministic reranking weights and documented scoring formula."""

from __future__ import annotations

from dataclasses import dataclass

# Transparent, documented linear weighted combination over normalized [0, 1] signals:
#
#   score = (
#       w_rrf * norm_rrf
#       + w_dense * norm_dense          (included only when dense score is present)
#       + w_sparse * norm_sparse        (included only when BM25 score is present)
#       + w_company * company_match
#       + w_ticker * ticker_match
#       + w_event * event_match
#       + w_recency * recency_score
#       + w_primary * primary_company_match
#       + w_completeness * completeness_score
#       + w_source_reliability * source_reliability_score
#       - w_syndication_penalty * syndication_penalty
#   )
#
# Missing component signals (e.g., dense absent during sparse-only fallback) are omitted
# cleanly and never assigned fabricated values.


@dataclass(frozen=True)
class RerankWeights:
    """Configurable weights for explainable deterministic reranking."""

    rrf: float = 0.64
    dense: float = 0.14
    sparse: float = 0.10
    company_match: float = 0.06
    ticker_match: float = 0.04
    event_match: float = 0.03
    temporal_match: float = 0.08
    recency: float = 0.02
    primary_company: float = 0.02
    completeness: float = 0.015
    source_reliability: float = 0.015
    # Applied ONLY when a non-syndicated peer / primary_report for the same event_id
    # is present in the candidate pool (orphan rows are never penalized).
    syndication_penalty: float = 0.24
