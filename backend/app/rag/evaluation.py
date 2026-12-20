"""Phase 5 RAG evaluation metrics (nDCG@K, rerank ablation, citation & evidence coverage)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from app.knowledge.evaluation import precision_at_k, recall_at_k, reciprocal_rank


def ndcg_at_k(retrieved_doc_ids: list[int], relevant: frozenset[int], k: int) -> float:
    """Compute binary-relevance normalized Discounted Cumulative Gain at K."""
    if not relevant:
        return 1.0 if not retrieved_doc_ids[:k] else 0.0
    dcg = 0.0
    seen: set[int] = set()
    for rank, doc_id in enumerate(retrieved_doc_ids[:k], start=1):
        if doc_id in relevant and doc_id not in seen:
            seen.add(doc_id)
            dcg += 1.0 / math.log2(rank + 1)
    ideal_hits = min(k, len(relevant))
    idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0


@dataclass(frozen=True)
class RerankComparisonMetrics:
    """Before/after comparison measuring actual reranker effect (no invented gains)."""

    k: int
    cases_evaluated: int
    recall_before: float
    recall_after: float
    precision_before: float
    precision_after: float
    mrr_before: float
    mrr_after: float
    ndcg_before: float
    ndcg_after: float
    ndcg_delta: float


def compare_ranking_before_after(
    *,
    pairs: list[tuple[list[int], list[int], frozenset[int]]],
    k: int = 5,
) -> RerankComparisonMetrics:
    """Compare retrieved ordering before and after deterministic reranking."""
    if not pairs:
        return RerankComparisonMetrics(
            k=k,
            cases_evaluated=0,
            recall_before=0.0,
            recall_after=0.0,
            precision_before=0.0,
            precision_after=0.0,
            mrr_before=0.0,
            mrr_after=0.0,
            ndcg_before=0.0,
            ndcg_after=0.0,
            ndcg_delta=0.0,
        )
    n = len(pairs)
    rec_b = sum(recall_at_k(b, rel, k) for b, _a, rel in pairs) / n
    rec_a = sum(recall_at_k(a, rel, k) for _b, a, rel in pairs) / n
    pre_b = sum(precision_at_k(b, rel, k) for b, _a, rel in pairs) / n
    pre_a = sum(precision_at_k(a, rel, k) for _b, a, rel in pairs) / n
    mrr_b = sum(reciprocal_rank(b, rel, k) for b, _a, rel in pairs) / n
    mrr_a = sum(reciprocal_rank(a, rel, k) for _b, a, rel in pairs) / n
    ndcg_b = sum(ndcg_at_k(b, rel, k) for b, _a, rel in pairs) / n
    ndcg_a = sum(ndcg_at_k(a, rel, k) for _b, a, rel in pairs) / n

    return RerankComparisonMetrics(
        k=k,
        cases_evaluated=n,
        recall_before=round(rec_b, 4),
        recall_after=round(rec_a, 4),
        precision_before=round(pre_b, 4),
        precision_after=round(pre_a, 4),
        mrr_before=round(mrr_b, 4),
        mrr_after=round(mrr_a, 4),
        ndcg_before=round(ndcg_b, 4),
        ndcg_after=round(ndcg_a, 4),
        ndcg_delta=round(ndcg_a - ndcg_b, 4),
    )


def company_coverage_rate(
    required_company_ids: tuple[int, ...],
    selected_company_ids: set[int],
) -> float:
    """Fraction of requested companies represented in selected evidence."""
    if not required_company_ids:
        return 1.0
    req = set(required_company_ids)
    return round(len(req & selected_company_ids) / len(req), 4)
