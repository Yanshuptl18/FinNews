"""Transparent synthetic retrieval evaluation metrics (Recall@K, Precision@K, MRR)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EvaluationCase:
    """Single deterministic query mapped to expected relevant document IDs."""

    name: str
    query: str
    relevant_doc_ids: frozenset[int]
    category: str


@dataclass(frozen=True)
class RetrievalEvalMetrics:
    """Computed evaluation metrics for one retrieval mode."""

    mode: str
    k: int
    cases_evaluated: int
    recall_at_k: float
    precision_at_k: float
    mrr: float
    avg_latency_ms: float


def recall_at_k(retrieved_doc_ids: list[int], relevant: frozenset[int], k: int) -> float:
    if not relevant:
        return 1.0 if not retrieved_doc_ids[:k] else 0.0
    top = set(retrieved_doc_ids[:k])
    return len(top & relevant) / len(relevant)


def precision_at_k(retrieved_doc_ids: list[int], relevant: frozenset[int], k: int) -> float:
    if k <= 0:
        return 0.0
    if not relevant:
        return 1.0 if not retrieved_doc_ids[:k] else 0.0
    top = retrieved_doc_ids[:k]
    if not top:
        return 0.0
    return sum(1 for doc_id in top if doc_id in relevant) / min(k, len(top))


def reciprocal_rank(retrieved_doc_ids: list[int], relevant: frozenset[int], k: int) -> float:
    if not relevant:
        return 1.0 if not retrieved_doc_ids[:k] else 0.0
    for rank, doc_id in enumerate(retrieved_doc_ids[:k], start=1):
        if doc_id in relevant:
            return 1.0 / rank
    return 0.0


def aggregate_metrics(
    *,
    mode: str,
    k: int,
    results: list[tuple[list[int], frozenset[int], float]],
) -> RetrievalEvalMetrics:
    """Average Recall@K, Precision@K, MRR, and latency across evaluation cases."""
    if not results:
        return RetrievalEvalMetrics(
            mode=mode,
            k=k,
            cases_evaluated=0,
            recall_at_k=0.0,
            precision_at_k=0.0,
            mrr=0.0,
            avg_latency_ms=0.0,
        )
    count = len(results)
    rec = sum(recall_at_k(ret, rel, k) for ret, rel, _lat in results) / count
    prec = sum(precision_at_k(ret, rel, k) for ret, rel, _lat in results) / count
    mrr = sum(reciprocal_rank(ret, rel, k) for ret, rel, _lat in results) / count
    avg_lat = sum(lat for _ret, _rel, lat in results) / count
    return RetrievalEvalMetrics(
        mode=mode,
        k=k,
        cases_evaluated=count,
        recall_at_k=round(rec, 4),
        precision_at_k=round(prec, 4),
        mrr=round(mrr, 4),
        avg_latency_ms=round(avg_lat, 2),
    )
