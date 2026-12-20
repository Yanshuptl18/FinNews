"""Deterministic query preparation layer (no LLM rewriting).

Reuses Phase 3 CompanyEntityIndex and event rules without guessing ambiguous
companies or discarding the original query string.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.intelligence.entities import CompanyEntityIndex, extract_and_resolve_entities
from app.intelligence.events import detect_events
from app.knowledge.retrieval.schemas import RetrievalFilters

_SINCE_RE = re.compile(r"\b(?:since|after|from)\s+(20\d{2}-\d{2}-\d{2})\b", re.IGNORECASE)
_UNTIL_RE = re.compile(r"\b(?:until|before|to)\s+(20\d{2}-\d{2}-\d{2})\b", re.IGNORECASE)
_SOURCE_RE = re.compile(r"\b(?:source|from):([a-z0-9_]+)\b", re.IGNORECASE)


@dataclass(frozen=True)
class PreparedQuery:
    """Raw query paired with deterministically extracted entities and filters."""

    raw_query: str
    resolved_company_ids: tuple[int, ...]
    ambiguous_entities: tuple[str, ...]
    detected_event_types: tuple[str, ...]
    source_hints: tuple[str, ...]
    since: datetime | None
    until: datetime | None
    merged_filters: RetrievalFilters


def _parse_iso_day(day_str: str, *, end_of_day: bool = False) -> datetime | None:
    try:
        dt = datetime.fromisoformat(day_str)
    except ValueError:
        return None
    if end_of_day:
        return dt.replace(hour=23, minute=59, second=59, tzinfo=UTC)
    return dt.replace(hour=0, minute=0, second=0, tzinfo=UTC)


def prepare_query(
    session: Session,
    query: str,
    *,
    explicit_filters: RetrievalFilters | None = None,
    apply_inferred_company_filter: bool = False,
) -> PreparedQuery:
    """Analyze a raw query deterministically without inventing entity matches."""
    base = explicit_filters or RetrievalFilters()
    raw = query.strip()

    index = CompanyEntityIndex(session)
    entities = extract_and_resolve_entities(title=raw, body="", index=index)
    resolved_ids = tuple(
        sorted(
            {
                ent.company_id
                for ent in entities
                if ent.resolution_status == "resolved" and ent.company_id is not None
            }
        )
    )
    ambiguous_names = tuple(
        sorted({ent.entity_text for ent in entities if ent.resolution_status == "ambiguous"})
    )

    event_types = tuple(
        dict.fromkeys(evt.event_type for evt in detect_events(title=raw, body=""))
    )

    since = base.since
    if since is None and (match := _SINCE_RE.search(raw)):
        since = _parse_iso_day(match.group(1), end_of_day=False)

    until = base.until
    if until is None and (match := _UNTIL_RE.search(raw)):
        until = _parse_iso_day(match.group(1), end_of_day=True)

    source_hints = tuple(dict.fromkeys(m.group(1).lower() for m in _SOURCE_RE.finditer(raw)))

    merged_company_ids = base.company_ids
    if not merged_company_ids and apply_inferred_company_filter and resolved_ids:
        merged_company_ids = resolved_ids

    merged_sources = base.source_names or source_hints
    merged = RetrievalFilters(
        company_ids=merged_company_ids,
        event_types=base.event_types,
        source_names=merged_sources,
        publishers=base.publishers,
        since=since,
        until=until,
        content_types=base.content_types,
    )

    return PreparedQuery(
        raw_query=raw,
        resolved_company_ids=resolved_ids,
        ambiguous_entities=ambiguous_names,
        detected_event_types=event_types,
        source_hints=source_hints,
        since=since,
        until=until,
        merged_filters=merged,
    )
