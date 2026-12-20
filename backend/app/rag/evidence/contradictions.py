"""Deterministic cross-document contradiction detection (no LLM claims).

Preserves both conflicting claims with source/date metadata and carefully separates
actual numeric/status disagreements from currency, unit, metric, or period differences.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

ContradictionLabel = Literal[
    "potential_contradiction",
    "different_reporting_period",
    "different_metric_definition",
    "possible_unit_or_currency_difference",
    "insufficient_information_to_compare",
    "no_detected_contradiction",
]

_CURRENCY_MAP = {
    "$": "USD",
    "usd": "USD",
    "us$": "USD",
    "€": "EUR",
    "eur": "EUR",
    "£": "GBP",
    "gbp": "GBP",
    "₹": "INR",
    "inr": "INR",
    "¥": "JPY",
    "jpy": "JPY",
}

_MAGNITUDE = {
    "thousand": 1e3,
    "million": 1e6,
    "m": 1e6,
    "bn": 1e9,
    "billion": 1e9,
    "b": 1e9,
    "trillion": 1e12,
    "t": 1e12,
    "%": 1.0,
    "percent": 1.0,
    "bps": 1.0,
    "basis points": 1.0,
}

_METRIC_PATTERNS: tuple[tuple[str, str], ...] = (
    ("revenue", r"\brevenue\b"),
    ("profit", r"\b(?:net income|net profit|profit)\b"),
    ("eps", r"\beps\b|\bearnings per share\b"),
    ("dividend", r"\bdividend\b"),
    ("buyback", r"\bbuyback\b|\brepurchase\b"),
    ("interest_rate", r"\b(?:interest rate|policy rate|benchmark rate|fed funds rate|repo rate)\b"),
    ("inflation", r"\b(?:inflation|cpi)\b"),
)

_NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9])(?P<curr>\$|€|£|₹|¥|USD|EUR|GBP|INR|JPY|US\$)?\s*"
    r"(?P<num>\d+(?:,\d{3})*(?:\.\d+)?)\s*"
    r"(?P<unit>trillion|billion|million|thousand|percent|basis points|bps|bn|%|m|b|t)?\b",
    re.IGNORECASE,
)
_PERIOD_RE = re.compile(r"\b(Q[1-4]\s*20\d{2}|FY\s*20\d{2}|20\d{2})\b", re.IGNORECASE)

_STANCE_PAIRS: tuple[tuple[str, str, str], ...] = (
    (
        "interest_rate_action",
        r"\b(?:rate cut|cut rates|lowered rates|cuts benchmark rate)\b",
        r"\b(?:rate hike|raised rates|hikes benchmark rate|increased rates)\b",
    ),
    (
        "interest_rate_hold_vs_move",
        r"\b(?:holds rates|held rates|kept rates unchanged|rate unchanged)\b",
        r"\b(?:rate cut|rate hike|raised rates|cut rates)\b",
    ),
    (
        "layoffs_status",
        r"\b(?:announced layoffs|cutting jobs|workforce reduction|plans layoffs)\b",
        r"\b(?:no plans for layoffs|ruled out layoffs|denies layoffs)\b",
    ),
    (
        "leadership_status",
        r"\b(?:ceo resigned|ceo steps down|ceo departs|ousted)\b",
        r"\b(?:remains ceo|stays on as ceo|reappointed ceo)\b",
    ),
    (
        "regulatory_status",
        r"\b(?:cleared by regulators|investigation closed|charges dropped)\b",
        r"\b(?:under investigation|sec probe|antitrust lawsuit|charged by)\b",
    ),
)


@dataclass(frozen=True)
class ClaimDocument:
    """Minimal evidence input required for cross-document contradiction checks."""

    document_id: int
    chunk_id: int
    publisher: str
    published_at: datetime | None
    text: str
    company_ids: tuple[int, ...] = ()


@dataclass(frozen=True)
class NumericClaim:
    metric: str
    value: float
    normalized_value: float
    currency_or_unit: str | None
    raw_unit: str
    period: str | None
    raw_snippet: str


@dataclass(frozen=True)
class ContradictionCandidate:
    """Detected disagreement (or explained non-contradiction) between two documents."""

    label: ContradictionLabel
    metric_or_topic: str
    claim_a_document_id: int
    claim_a_chunk_id: int
    claim_a_publisher: str
    claim_a_published_at: datetime | None
    claim_a_excerpt: str
    claim_b_document_id: int
    claim_b_chunk_id: int
    claim_b_publisher: str
    claim_b_published_at: datetime | None
    claim_b_excerpt: str
    strength: float | None
    explanation: str


def _extract_numeric_claims(text: str) -> list[NumericClaim]:
    claims: list[NumericClaim] = []
    period_match = _PERIOD_RE.search(text)
    default_period = period_match.group(1).upper().replace(" ", "") if period_match else None

    for metric, pat in _METRIC_PATTERNS:
        for m_hit in re.finditer(pat, text, re.IGNORECASE):
            after_window = text[m_hit.end() : min(len(text), m_hit.end() + 65)]
            before_window = text[max(0, m_hit.start() - 30) : m_hit.start()]
            window_start = max(0, m_hit.start() - 40)
            window_end = min(len(text), m_hit.end() + 65)
            window = text[window_start:window_end]
            # Prefer figures immediately following the metric (e.g. "revenue of $10 billion"),
            # skipping bare years/quarters like "Q3" or "2026".
            num_match = _NUMBER_RE.search(after_window) or _NUMBER_RE.search(before_window)
            if not num_match:
                continue
            raw_num = num_match.group("num").replace(",", "")
            try:
                value = float(raw_num)
            except ValueError:
                continue
            # Avoid matching years like "2026" as financial figures.
            raw_curr = (num_match.group("curr") or "").strip().lower()
            raw_unit = (num_match.group("unit") or "").strip().lower()
            if not raw_curr and not raw_unit and 1990 <= value <= 2100:
                continue

            currency = _CURRENCY_MAP.get(raw_curr) if raw_curr else None
            multiplier = _MAGNITUDE.get(raw_unit, 1.0)
            unit_label = currency or (
                "%"
                if raw_unit in ("%", "percent")
                else ("bps" if "b" in raw_unit and "ps" in raw_unit else None)
            )
            local_period_match = _PERIOD_RE.search(window)
            local_period = (
                local_period_match.group(1).upper().replace(" ", "")
                if local_period_match
                else None
            )
            if (
                local_period
                and len(local_period) == 4
                and default_period
                and len(default_period) > 4
                and default_period.endswith(local_period)
            ):
                period = default_period
            else:
                period = local_period or default_period
            claims.append(
                NumericClaim(
                    metric=metric,
                    value=value,
                    normalized_value=value * multiplier,
                    currency_or_unit=unit_label,
                    raw_unit=raw_unit or currency or "unknown",
                    period=period,
                    raw_snippet=window.strip(),
                )
            )
            break
    return claims


def detect_contradictions(
    docs: list[ClaimDocument],
    *,
    relative_tolerance: float = 0.05,
) -> list[ContradictionCandidate]:
    """Compare evidence documents pairwise for numeric and directional disagreements."""
    if len(docs) < 2:
        return []

    numeric_by_doc = {doc.document_id: _extract_numeric_claims(doc.text) for doc in docs}
    findings: list[ContradictionCandidate] = []
    seen_pairs: set[tuple[int, int, str]] = set()

    for i in range(len(docs)):
        for j in range(i + 1, len(docs)):
            a, b = docs[i], docs[j]
            if a.document_id == b.document_id:
                continue

            # If both resolve to disjoint companies, do not compare unrelated entities.
            if a.company_ids and b.company_ids and not (set(a.company_ids) & set(b.company_ids)):
                continue

            # 1. Numeric metric comparison.
            claims_a = {c.metric: c for c in numeric_by_doc.get(a.document_id, [])}
            claims_b = {c.metric: c for c in numeric_by_doc.get(b.document_id, [])}
            for metric in sorted(set(claims_a) & set(claims_b)):
                ca, cb = claims_a[metric], claims_b[metric]
                pair_key = (
                    min(a.document_id, b.document_id),
                    max(a.document_id, b.document_id),
                    metric,
                )
                if pair_key in seen_pairs:
                    continue
                seen_pairs.add(pair_key)

                # Different reporting periods are NOT contradictions.
                if ca.period and cb.period and ca.period != cb.period:
                    findings.append(
                        ContradictionCandidate(
                            label="different_reporting_period",
                            metric_or_topic=metric,
                            claim_a_document_id=a.document_id,
                            claim_a_chunk_id=a.chunk_id,
                            claim_a_publisher=a.publisher,
                            claim_a_published_at=a.published_at,
                            claim_a_excerpt=ca.raw_snippet,
                            claim_b_document_id=b.document_id,
                            claim_b_chunk_id=b.chunk_id,
                            claim_b_publisher=b.publisher,
                            claim_b_published_at=b.published_at,
                            claim_b_excerpt=cb.raw_snippet,
                            strength=None,
                            explanation=(
                                f"Claims reference different periods ({ca.period} vs {cb.period})."
                            ),
                        )
                    )
                    continue

                # Different currencies or units must NOT be flagged as direct contradictions.
                if (
                    ca.currency_or_unit
                    and cb.currency_or_unit
                    and ca.currency_or_unit != cb.currency_or_unit
                ):
                    findings.append(
                        ContradictionCandidate(
                            label="possible_unit_or_currency_difference",
                            metric_or_topic=metric,
                            claim_a_document_id=a.document_id,
                            claim_a_chunk_id=a.chunk_id,
                            claim_a_publisher=a.publisher,
                            claim_a_published_at=a.published_at,
                            claim_a_excerpt=ca.raw_snippet,
                            claim_b_document_id=b.document_id,
                            claim_b_chunk_id=b.chunk_id,
                            claim_b_publisher=b.publisher,
                            claim_b_published_at=b.published_at,
                            claim_b_excerpt=cb.raw_snippet,
                            strength=None,
                            explanation=(
                                f"Units/currencies differ ({ca.currency_or_unit} vs "
                                f"{cb.currency_or_unit})."
                            ),
                        )
                    )
                    continue

                # Missing unit or period when comparing ambiguous raw figures.
                if not ca.currency_or_unit and not cb.currency_or_unit:
                    findings.append(
                        ContradictionCandidate(
                            label="insufficient_information_to_compare",
                            metric_or_topic=metric,
                            claim_a_document_id=a.document_id,
                            claim_a_chunk_id=a.chunk_id,
                            claim_a_publisher=a.publisher,
                            claim_a_published_at=a.published_at,
                            claim_a_excerpt=ca.raw_snippet,
                            claim_b_document_id=b.document_id,
                            claim_b_chunk_id=b.chunk_id,
                            claim_b_publisher=b.publisher,
                            claim_b_published_at=b.published_at,
                            claim_b_excerpt=cb.raw_snippet,
                            strength=None,
                            explanation=(
                                "Missing currency or unit metadata prevents reliable comparison."
                            ),
                        )
                    )
                    continue

                denom = max(abs(ca.normalized_value), abs(cb.normalized_value), 1e-9)
                rel_diff = abs(ca.normalized_value - cb.normalized_value) / denom
                if rel_diff > relative_tolerance:
                    findings.append(
                        ContradictionCandidate(
                            label="potential_contradiction",
                            metric_or_topic=metric,
                            claim_a_document_id=a.document_id,
                            claim_a_chunk_id=a.chunk_id,
                            claim_a_publisher=a.publisher,
                            claim_a_published_at=a.published_at,
                            claim_a_excerpt=ca.raw_snippet,
                            claim_b_document_id=b.document_id,
                            claim_b_chunk_id=b.chunk_id,
                            claim_b_publisher=b.publisher,
                            claim_b_published_at=b.published_at,
                            claim_b_excerpt=cb.raw_snippet,
                            strength=round(min(1.0, rel_diff), 4),
                            explanation=(
                                f"Normalized {metric} figures diverge by {rel_diff * 100:.1f}% "
                                f"({ca.raw_snippet} vs {cb.raw_snippet})."
                            ),
                        )
                    )

            # 2. Directional / status stance conflicts (rates, layoffs, leadership, regulatory).
            lower_a, lower_b = a.text.lower(), b.text.lower()
            for topic, pat_pos, pat_neg in _STANCE_PAIRS:
                a_pos, a_neg = bool(re.search(pat_pos, lower_a)), bool(re.search(pat_neg, lower_a))
                b_pos, b_neg = bool(re.search(pat_pos, lower_b)), bool(re.search(pat_neg, lower_b))
                if (a_pos and b_neg and not a_neg) or (a_neg and b_pos and not a_pos):
                    pair_key = (
                        min(a.document_id, b.document_id),
                        max(a.document_id, b.document_id),
                        topic,
                    )
                    if pair_key in seen_pairs:
                        continue
                    seen_pairs.add(pair_key)
                    findings.append(
                        ContradictionCandidate(
                            label="potential_contradiction",
                            metric_or_topic=topic,
                            claim_a_document_id=a.document_id,
                            claim_a_chunk_id=a.chunk_id,
                            claim_a_publisher=a.publisher,
                            claim_a_published_at=a.published_at,
                            claim_a_excerpt=a.text[:240],
                            claim_b_document_id=b.document_id,
                            claim_b_chunk_id=b.chunk_id,
                            claim_b_publisher=b.publisher,
                            claim_b_published_at=b.published_at,
                            claim_b_excerpt=b.text[:240],
                            strength=0.75,
                            explanation=(
                                f"Documents report conflicting {topic.replace('_', ' ')} claims."
                            ),
                        )
                    )

    return findings
