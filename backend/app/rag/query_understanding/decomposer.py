"""Deterministic query decomposer (no LLM rewriting, never invents entities)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_FORM_CONSTRAINT_RE = re.compile(
    r"\b(?:Form\s+)?(?:10-[KQ]|8-K|20-F|6-K|S-1|DEF\s*14A)(?:/A)?\b",
    re.IGNORECASE,
)
_REPORT_QUALIFIER_RE = re.compile(
    r"\b(?:annual|quarterly|current)\s+reports?\b",
    re.IGNORECASE,
)
_PERIOD_CONSTRAINT_RE = re.compile(
    r"\b(?:FY\s*20\d{2}|Q[1-4]\s*20\d{2}|20\d{2}\s*Q[1-4]|"
    r"(?:january|february|march|april|may|june|july|august|september|october|november|december)"
    r"\s+(?:\d{1,2},?\s+)?20\d{2}|20\d{2})\b",
    re.IGNORECASE,
)


def extract_preserved_constraints(query: str) -> str:
    """Extract filing-form, report-type, and period constraints to preserve in subqueries."""
    parts: list[str] = []
    seen: set[str] = set()
    for pattern in (_FORM_CONSTRAINT_RE, _REPORT_QUALIFIER_RE, _PERIOD_CONSTRAINT_RE):
        for match in pattern.finditer(query):
            raw = " ".join(match.group(0).split())
            key = raw.lower()
            if key in seen:
                continue
            # Avoid duplicating a bare year already covered by an explicit month/quarter/FY token.
            if re.fullmatch(r"20\d{2}", key) and any(key in s for s in seen):
                continue
            seen.add(key)
            parts.append(raw)
    return " ".join(parts)


_ASPECT_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("earnings_analysis", "earnings"),
    ("revenue_and_profitability", "revenue and profitability"),
    ("regulatory_developments", "regulatory developments"),
    ("legal_developments", "legal proceedings"),
    ("mergers_and_acquisitions", "mergers and acquisitions"),
    ("risk_research", "risks"),
    ("opportunity_research", "opportunities"),
    ("interest_rate_developments", "interest rates"),
    ("inflation_research", "inflation"),
)


@dataclass(frozen=True)
class SubQuery:
    """Child retrieval query traceable back to the original user query."""

    subquery_id: str
    query_text: str
    parent_query: str
    company_id: int | None
    company_label: str | None
    aspect: str | None


def decompose_query(
    *,
    original_query: str,
    resolved_companies: list[tuple[int, str]],
    intents: tuple[str, ...],
    max_subqueries: int = 4,
) -> tuple[SubQuery, ...]:
    """Split multi-company or multi-aspect queries deterministically into subqueries."""
    clean_original = original_query.strip()
    if not clean_original:
        return ()

    aspects = [label for intent_name, label in _ASPECT_KEYWORDS if intent_name in intents]
    if not resolved_companies and len(aspects) <= 1:
        return (
            SubQuery(
                subquery_id="sq-1",
                query_text=clean_original,
                parent_query=clean_original,
                company_id=None,
                company_label=None,
                aspect=aspects[0] if aspects else None,
            ),
        )

    subqueries: list[SubQuery] = []
    seen_texts: set[str] = set()

    def push(
        company_id: int | None, company_label: str | None, aspect: str | None, text: str
    ) -> None:
        key = text.strip().lower()
        if not key or key in seen_texts or len(subqueries) >= max_subqueries:
            return
        seen_texts.add(key)
        subqueries.append(
            SubQuery(
                subquery_id=f"sq-{len(subqueries) + 1}",
                query_text=text.strip(),
                parent_query=clean_original,
                company_id=company_id,
                company_label=company_label,
                aspect=aspect,
            )
        )

    constraint_tail = extract_preserved_constraints(clean_original)
    suffix = f" {constraint_tail}" if constraint_tail else ""

    if len(resolved_companies) >= 2 and aspects:
        for comp_id, comp_label in resolved_companies:
            for aspect in aspects:
                push(comp_id, comp_label, aspect, f"{comp_label} {aspect}{suffix}")
    elif len(resolved_companies) >= 2:
        for comp_id, comp_label in resolved_companies:
            if constraint_tail:
                push(comp_id, comp_label, None, f"{comp_label} {constraint_tail}")
            else:
                push(comp_id, comp_label, None, f"{comp_label} financial developments")
    elif len(resolved_companies) == 1 and len(aspects) >= 2:
        comp_id, comp_label = resolved_companies[0]
        for aspect in aspects:
            push(comp_id, comp_label, aspect, f"{comp_label} {aspect}{suffix}")
    elif len(aspects) >= 2:
        # Preserve the original query wording first so form types, entities, and
        # domain context (e.g., "Big Tech Form 8-K 10-K SEC") are never discarded.
        push(None, None, None, clean_original)
        for aspect in aspects:
            push(None, None, aspect, aspect)
    else:
        push(
            resolved_companies[0][0] if resolved_companies else None,
            resolved_companies[0][1] if resolved_companies else None,
            aspects[0] if aspects else None,
            clean_original,
        )

    return tuple(subqueries)
