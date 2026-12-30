"""Phase 5 & Phase 20 RAG evaluation metrics (graded nDCG@K, Hit@K, abstention, numeric norms)."""

from __future__ import annotations

import math
import random
import re
from collections.abc import Mapping
from dataclasses import dataclass

from app.knowledge.evaluation import precision_at_k, recall_at_k, reciprocal_rank

_UNIT_MULTIPLIERS: dict[str, float] = {
    "k": 1e3,
    "thousand": 1e3,
    "m": 1e6,
    "mn": 1e6,
    "million": 1e6,
    "b": 1e9,
    "bn": 1e9,
    "billion": 1e9,
    "t": 1e12,
    "tn": 1e12,
    "trillion": 1e12,
}

_FIN_NUM_RE = re.compile(
    r"(?<![a-zA-Z])"
    r"(?:[$€£₹]\s*)?"
    r"(\d+(?:,\d{3})*(?:\.\d+)?)"
    r"(?:\s*(trillion|billion|million|thousand|tn|bn|mn|t|b|m|k|%|percent))?"
    r"(?![a-zA-Z])",
    re.IGNORECASE,
)


def ndcg_at_k(
    retrieved_doc_ids: list[int],
    relevant: frozenset[int] | Mapping[int, int],
    k: int,
) -> float:
    """Compute binary or graded (2^g - 1) normalized Discounted Cumulative Gain at K."""
    grades: dict[int, int] = (
        {int(doc_id): max(0, int(g)) for doc_id, g in relevant.items() if g > 0}
        if isinstance(relevant, Mapping)
        else {int(doc_id): 1 for doc_id in relevant}
    )
    if not grades:
        return 1.0 if not retrieved_doc_ids[:k] else 0.0
    dcg = 0.0
    seen: set[int] = set()
    for rank, doc_id in enumerate(retrieved_doc_ids[:k], start=1):
        g = grades.get(doc_id, 0)
        if g > 0 and doc_id not in seen:
            seen.add(doc_id)
            dcg += ((2**g) - 1) / math.log2(rank + 1)
    ideal_grades = sorted(grades.values(), reverse=True)[:k]
    idcg = sum(((2**g) - 1) / math.log2(rank + 1) for rank, g in enumerate(ideal_grades, start=1))
    return (dcg / idcg) if idcg > 0 else 0.0


def hit_rate_at_k(retrieved_doc_ids: list[int], relevant: frozenset[int], k: int) -> float:
    """Return 1.0 if at least one relevant doc appears in top K, else 0.0."""
    if not relevant:
        return 1.0 if not retrieved_doc_ids[:k] else 0.0
    return 1.0 if any(doc_id in relevant for doc_id in retrieved_doc_ids[:k]) else 0.0


def normalize_financial_numbers(text: str) -> set[str]:
    """Extract canonical numeric magnitudes so '$68M' == '68 million' and '10.0' == '10'."""
    out: set[str] = set()
    for num_str, unit_raw in _FIN_NUM_RE.findall(text or ""):
        try:
            val = float(num_str.replace(",", ""))
        except ValueError:
            continue
        unit = (unit_raw or "").lower()
        if unit in _UNIT_MULTIPLIERS:
            val *= _UNIT_MULTIPLIERS[unit]
        # Canonicalize floats without spurious trailing zeros
        if val == int(val):
            out.add(str(int(val)))
        else:
            out.add(f"{val:.6f}".rstrip("0").rstrip("."))
    return out


def bootstrap_mean_ci(
    values: list[float],
    *,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> dict[str, float]:
    """Percentile bootstrap 95% CI for mean retrieval/evaluation metrics."""
    if not values:
        return {"mean": 0.0, "ci_95_low": 0.0, "ci_95_high": 0.0}
    mean_val = sum(values) / len(values)
    rng = random.Random(seed)
    n = len(values)
    samples = sorted(sum(rng.choices(values, k=n)) / n for _ in range(n_bootstrap))
    lo = samples[int(0.025 * (n_bootstrap - 1))]
    hi = samples[int(0.975 * (n_bootstrap - 1))]
    return {
        "mean": round(mean_val, 4),
        "ci_95_low": round(lo, 4),
        "ci_95_high": round(hi, 4),
    }


def abstention_confusion_matrix(
    records: list[tuple[bool, bool]],
) -> dict[str, float | int]:
    """Compute abstention confusion matrix from (is_unanswerable, did_abstain) tuples.

    - TP: unanswerable AND abstained (correct abstention)
    - TN: answerable AND answered (correct answer)
    - FP: answerable AND abstained (over-abstention)
    - FN: unanswerable AND answered (hallucination / failure to abstain)
    """
    tp = tn = fp = fn = 0
    for is_unanswerable, did_abstain in records:
        if is_unanswerable and did_abstain:
            tp += 1
        elif not is_unanswerable and not did_abstain:
            tn += 1
        elif not is_unanswerable and did_abstain:
            fp += 1
        else:
            fn += 1
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    over_abstention = fp / (tn + fp) if (tn + fp) > 0 else 0.0
    return {
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "over_abstention_rate": round(over_abstention, 4),
    }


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


def exact_sign_test_pvalue(wins_a: int, wins_b: int) -> float:
    """Two-sided exact binomial sign test p-value for paired wins vs losses (ties dropped)."""
    n = wins_a + wins_b
    if n == 0:
        return 1.0
    k = min(wins_a, wins_b)
    tail = float(sum(math.comb(n, i) for i in range(0, k + 1)) / (2**n))
    return round(min(1.0, 2.0 * tail), 6)


def paired_bootstrap_delta_ci(
    values_a: list[float],
    values_b: list[float],
    *,
    n_bootstrap: int = 2000,
    seed: int = 42,
) -> dict[str, float | int]:
    """Paired bootstrap 95% CI + win/loss/tie counts + exact sign test for (A - B)."""
    if len(values_a) != len(values_b) or not values_a:
        return {
            "n_pairs": 0,
            "mean_delta": 0.0,
            "ci_95_low": 0.0,
            "ci_95_high": 0.0,
            "wins_a": 0,
            "wins_b": 0,
            "ties": 0,
            "p_value": 1.0,
        }
    deltas = [a - b for a, b in zip(values_a, values_b, strict=True)]
    n = len(deltas)
    wins_a = sum(1 for d in deltas if d > 1e-6)
    wins_b = sum(1 for d in deltas if d < -1e-6)
    ties = n - wins_a - wins_b
    mean_d = sum(deltas) / n
    rng = random.Random(seed)
    boot = sorted(sum(rng.choices(deltas, k=n)) / n for _ in range(n_bootstrap))
    lo = boot[int(0.025 * (n_bootstrap - 1))]
    hi = boot[int(0.975 * (n_bootstrap - 1))]
    return {
        "n_pairs": n,
        "mean_delta": round(mean_d, 4),
        "ci_95_low": round(lo, 4),
        "ci_95_high": round(hi, 4),
        "wins_a": wins_a,
        "wins_b": wins_b,
        "ties": ties,
        "p_value": exact_sign_test_pvalue(wins_a, wins_b),
    }


def holm_bonferroni_adjust(p_values: list[float]) -> list[float]:
    """Holm-Bonferroni step-down family-wise error rate adjusted p-values."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda pair: pair[1])
    adjusted = [1.0] * m
    running_max = 0.0
    for rank_idx, (orig_idx, p_val) in enumerate(indexed):
        adj = min(1.0, (m - rank_idx) * p_val)
        running_max = max(running_max, adj)
        adjusted[orig_idx] = round(running_max, 6)
    return adjusted
