"""Unified deterministic query understanding orchestrator."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy.orm import Session

from app.intelligence.entities import CompanyEntityIndex, extract_and_resolve_entities
from app.intelligence.events import detect_events
from app.knowledge.retrieval.schemas import RetrievalFilters
from app.rag.query_understanding.decomposer import SubQuery, decompose_query
from app.rag.query_understanding.intent import IntentClassification, classify_intent
from app.rag.query_understanding.temporal import TemporalExpression, parse_temporal_expression

_SOURCE_RE = re.compile(r"\b(?:source|from):([a-z0-9_]+)\b", re.IGNORECASE)


@dataclass(frozen=True)
class PreparedAdvancedQuery:
    """Preserves original query alongside normalized signals and subqueries."""

    original_query: str
    normalized_query: str
    intent: IntentClassification
    resolved_company_ids: tuple[int, ...]
    resolved_company_labels: tuple[tuple[int, str], ...]
    resolved_tickers: tuple[str, ...]
    ambiguous_entities: tuple[str, ...]
    detected_event_types: tuple[str, ...]
    source_hints: tuple[str, ...]
    temporal: TemporalExpression
    subqueries: tuple[SubQuery, ...]
    merged_filters: RetrievalFilters


def understand_query(
    session: Session,
    query: str,
    *,
    explicit_filters: RetrievalFilters | None = None,
    reference_time: datetime | None = None,
    recent_days: int = 14,
    max_subqueries: int = 4,
    apply_inferred_company_filter: bool = False,
) -> PreparedAdvancedQuery:
    """Analyze query deterministically without discarding original wording or guessing."""
    original = query.strip()
    normalized = " ".join(original.lower().split())
    base = explicit_filters or RetrievalFilters()

    index = CompanyEntityIndex(session)
    entities = extract_and_resolve_entities(title=original, body="", index=index)

    company_map: dict[int, str] = {}
    tickers: list[str] = []
    ambiguous: list[str] = []
    for ent in entities:
        if ent.resolution_status == "resolved" and ent.company_id is not None:
            company = index.companies_by_id.get(ent.company_id)
            label = company.canonical_name if company else ent.entity_text
            company_map[ent.company_id] = label
            if company and company.primary_ticker:
                tickers.append(company.primary_ticker.upper())
        elif ent.resolution_status == "ambiguous":
            ambiguous.append(ent.entity_text)

    resolved_labels = tuple(sorted(company_map.items(), key=lambda pair: pair[0]))
    resolved_ids = tuple(cid for cid, _label in resolved_labels)

    event_types = tuple(
        dict.fromkeys(evt.event_type for evt in detect_events(title=original, body=""))
    )
    intent = classify_intent(
        original,
        detected_event_types=event_types,
        company_count=len(resolved_ids),
    )

    temporal = parse_temporal_expression(
        original,
        reference_time=reference_time,
        recent_days=recent_days,
    )
    source_hints = tuple(dict.fromkeys(m.group(1).lower() for m in _SOURCE_RE.finditer(original)))

    all_intents = (intent.primary_intent, *intent.secondary_intents)
    subqueries = decompose_query(
        original_query=original,
        resolved_companies=list(resolved_labels),
        intents=all_intents,
        max_subqueries=max_subqueries,
    )

    merged_company_ids = base.company_ids
    if not merged_company_ids and apply_inferred_company_filter and len(resolved_ids) == 1:
        merged_company_ids = resolved_ids

    # Reporting periods (Q1-Q4 / FY) describe the fiscal period reported, not publication date,
    # because earnings releases are published AFTER the quarter closes.
    # Explicit calendar month/day phrases (e.g., "November 2026", "January 2020") and
    # soft recency cues ("recent", "recently", "latest") are treated as soft temporal signals
    # so relevant documents slightly older than 14 days (e.g., JPM 2026-12-15) are ranked
    # via reranker recency boost rather than silently excluded by SQL.
    skip_hard_temporal_filter = (
        temporal.is_reporting_period
        or temporal.is_explicit_calendar_window
        or temporal.is_soft_recency
    )
    pub_since = base.since or (None if skip_hard_temporal_filter else temporal.since)
    pub_until = base.until or (None if skip_hard_temporal_filter else temporal.until)

    merged_filters = RetrievalFilters(
        company_ids=merged_company_ids,
        event_types=base.event_types,
        source_names=base.source_names or source_hints,
        publishers=base.publishers,
        since=pub_since,
        until=pub_until,
        content_types=base.content_types,
    )

    return PreparedAdvancedQuery(
        original_query=original,
        normalized_query=normalized,
        intent=intent,
        resolved_company_ids=resolved_ids,
        resolved_company_labels=resolved_labels,
        resolved_tickers=tuple(dict.fromkeys(tickers)),
        ambiguous_entities=tuple(sorted(set(ambiguous))),
        detected_event_types=event_types,
        source_hints=source_hints,
        temporal=temporal,
        subqueries=subqueries,
        merged_filters=merged_filters,
    )
