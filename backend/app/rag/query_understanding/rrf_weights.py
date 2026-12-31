"""Transparent, deterministic query-intent-aware RRF modality weighting.

Never uses an LLM or silent heuristics: returns an explicit decision explaining why
dense/sparse weights were selected, falling back to balanced 1.0 : 1.0 whenever
entities, tickers, forms, regulator acronyms, dates, or proper nouns appear.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.rag.query_understanding.temporal import TemporalExpression

_FORM_OR_CODE_RE = re.compile(
    r"\b(?:10-[kq]|8-k|20-f|6-k|s-1|def\s*14a|rule\s+\d+|rc\s+no\.?|pan:)\b",
    re.IGNORECASE,
)
_YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
_REGULATOR_ACRONYM_RE = re.compile(
    r"\b(?:SEC|RBI|SEBI|FED|FRB|FOMC|ECB|BIS|BOE|PRA|FCA|"
    r"PCAOB|OBPPs?|ULI|VRR|FPI|NBFCs?|MSMEs?|EDGAR|IPO)\b"
)
_MID_SENTENCE_CAP_RE = re.compile(r"\b[A-Z][a-z]{2,}\b")
_GENERIC_CAP_WORDS = frozenset(
    {
        "Are", "What", "When", "Where", "Which", "Who", "Why", "How", "Did", "Does",
        "Indian", "India", "European", "Eurozone", "Frankfurt", "American", "Global",
        "Bank", "Banks", "Board", "Reserve", "Federal", "Central", "Markets", "Market",
        "Capital", "Updated", "Research", "Speech", "Compare", "Summary", "Latest",
        "Recent", "Form", "Monetary", "Financial", "December", "November", "October",
        "September", "August", "July", "June", "May", "April", "March", "February",
        "January", "Online", "Repeal", "Projected", "Debt", "Regulation",
    }
)


@dataclass(frozen=True)
class RrfWeightDecision:
    """Explainable dense/sparse RRF weights selected for a query."""

    dense_weight: float
    sparse_weight: float
    reason: str
    is_adaptive: bool
    signals: tuple[str, ...] = ()


def select_dynamic_rrf_weights(
    query: str,
    *,
    resolved_company_ids: tuple[int, ...] = (),
    resolved_tickers: tuple[str, ...] = (),
    temporal: TemporalExpression | None = None,
    base_dense_weight: float = 1.0,
    base_sparse_weight: float = 1.0,
    paraphrase_dense_weight: float = 2.0,
    paraphrase_sparse_weight: float = 0.5,
) -> RrfWeightDecision:
    """Choose dense/sparse RRF weights deterministically from query anchors."""
    clean = query.strip()
    if not clean:
        return RrfWeightDecision(base_dense_weight, base_sparse_weight, "empty_query", False)

    anchors: list[str] = []
    if resolved_company_ids or resolved_tickers:
        anchors.append("entity_or_ticker")
    if _FORM_OR_CODE_RE.search(clean):
        anchors.append("form_or_rule_code")
    if _REGULATOR_ACRONYM_RE.search(clean):
        anchors.append("regulator_acronym")
    if _YEAR_RE.search(clean) or (temporal is not None and temporal.period_label is not None):
        anchors.append("temporal_signal")

    # Guard named people / institutions / titles (e.g., "Andrew Bailey", "Basel Committee")
    # while ignoring sentence-initial words and broad geographic/generic descriptors.
    words = clean.split()
    mid_caps = [
        m.group(0)
        for idx, tok in enumerate(words)
        if idx > 0
        for m in (_MID_SENTENCE_CAP_RE.match(tok),)
        if m is not None and m.group(0) not in _GENERIC_CAP_WORDS
    ]
    if len(mid_caps) >= 2:
        anchors.append("named_proper_entity")

    if anchors:
        return RrfWeightDecision(
            dense_weight=base_dense_weight,
            sparse_weight=base_sparse_weight,
            reason="anchored_query_balanced_rrf",
            is_adaptive=False,
            signals=tuple(anchors),
        )

    if len(words) < 5:
        return RrfWeightDecision(
            dense_weight=base_dense_weight,
            sparse_weight=base_sparse_weight,
            reason="short_query_balanced_rrf",
            is_adaptive=False,
            signals=("short_query",),
        )

    return RrfWeightDecision(
        dense_weight=paraphrase_dense_weight,
        sparse_weight=paraphrase_sparse_weight,
        reason="pure_semantic_paraphrase",
        is_adaptive=True,
        signals=("no_exact_anchors",),
    )
