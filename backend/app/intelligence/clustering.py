"""Deterministic event clustering across multiple independent publishers.

Uses event type, resolved company identity, publication time window, Jaccard keyword
overlap, and Phase 2 similarity_fingerprint shingles. Designed behind a clean
EventClusteringStrategy protocol so Phase 4 embedding similarity can plug in later.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.intelligence.events import DetectedEvent
from app.models.intelligence import Event, EventDocument

STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "with",
        "from",
        "this",
        "after",
        "over",
        "into",
        "amid",
        "says",
        "said",
        "will",
        "have",
        "has",
        "are",
        "was",
        "were",
        "about",
        "more",
        "than",
        "its",
        "their",
        "company",
        "corp",
        "inc",
        "ltd",
        "news",
        "report",
        "reports",
        "update",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]{3,}")


def extract_keywords(text: str) -> set[str]:
    """Extract compact content keywords for deterministic event similarity."""
    return {tok for tok in _TOKEN_RE.findall(text.lower()) if tok not in STOPWORDS}


def jaccard_similarity(left: set[str], right: set[str]) -> float:
    """Compute Jaccard index in [0, 1]."""
    if not left or not right:
        return 0.0
    union = len(left | right)
    return len(left & right) / union if union > 0 else 0.0


@dataclass(frozen=True)
class ClusterMatch:
    """Result of matching a detected event against existing canonical events."""

    event: Event
    similarity: float
    relationship_type: Literal["corroborating_report", "syndicated_duplicate"]


class EventClusteringStrategy(Protocol):
    """Pluggable interface enabling embedding-based clustering in Phase 4."""

    def find_match(
        self,
        session: Session,
        candidate: DetectedEvent,
        *,
        primary_company_id: int | None,
        reported_at: datetime,
        shingle_fingerprint: list[str],
    ) -> ClusterMatch | None: ...


class DeterministicEventClusterer:
    """Time-windowed keyword + shingle clusterer preserving every source document."""

    def __init__(
        self,
        *,
        window_hours: int = 72,
        similarity_threshold: float = 0.35,
        syndication_threshold: float = 0.80,
    ) -> None:
        self.window_hours = window_hours
        self.similarity_threshold = similarity_threshold
        self.syndication_threshold = syndication_threshold

    def find_match(
        self,
        session: Session,
        candidate: DetectedEvent,
        *,
        primary_company_id: int | None,
        reported_at: datetime,
        shingle_fingerprint: list[str],
    ) -> ClusterMatch | None:
        reported_utc = (
            reported_at.replace(tzinfo=UTC)
            if reported_at.tzinfo is None
            else reported_at.astimezone(UTC)
        )
        window_start = reported_utc - timedelta(hours=self.window_hours)
        window_end = reported_utc + timedelta(hours=self.window_hours)

        stmt = select(Event).where(
            Event.event_type == candidate.event_type,
            Event.primary_company_id == primary_company_id,
            Event.first_reported_at >= window_start,
            Event.first_reported_at <= window_end,
        )
        existing_events = session.scalars(stmt).all()
        if not existing_events:
            return None

        cand_keywords = extract_keywords(f"{candidate.title} {candidate.description}")
        cand_shingles = set(shingle_fingerprint)

        best_match: ClusterMatch | None = None
        for evt in existing_events:
            evt_keywords = extract_keywords(f"{evt.title} {evt.description or ''}")
            kw_sim = jaccard_similarity(cand_keywords, evt_keywords)

            evt_shingles_raw = evt.extra_metadata.get("similarity_fingerprint")
            evt_shingles = set(evt_shingles_raw) if isinstance(evt_shingles_raw, list) else set()
            shingle_sim = jaccard_similarity(cand_shingles, evt_shingles)

            combined_sim = max(kw_sim, (0.55 * kw_sim) + (0.45 * shingle_sim))
            if combined_sim < self.similarity_threshold:
                continue

            rel_type: Literal["corroborating_report", "syndicated_duplicate"] = (
                "syndicated_duplicate"
                if shingle_sim >= self.syndication_threshold or kw_sim >= 0.85
                else "corroborating_report"
            )
            if best_match is None or combined_sim > best_match.similarity:
                best_match = ClusterMatch(
                    event=evt,
                    similarity=round(combined_sim, 4),
                    relationship_type=rel_type,
                )

        return best_match


def attach_document_to_event(
    session: Session,
    *,
    event: Event,
    document_id: int,
    relationship_type: str,
    relevance_score: float,
    reported_at: datetime,
    shingle_fingerprint: list[str],
) -> bool:
    """Link a document to an event idempotently and update event timestamps."""
    existing = session.scalar(
        select(EventDocument).where(
            EventDocument.event_id == event.id,
            EventDocument.document_id == document_id,
        )
    )
    if existing is not None:
        return False

    session.add(
        EventDocument(
            event_id=event.id,
            document_id=document_id,
            relationship_type=relationship_type,
            relevance_score=round(min(1.0, max(0.0, relevance_score)), 4),
        )
    )

    reported_utc = (
        reported_at.replace(tzinfo=UTC)
        if reported_at.tzinfo is None
        else reported_at.astimezone(UTC)
    )
    last_utc = (
        event.last_updated_at.replace(tzinfo=UTC)
        if event.last_updated_at.tzinfo is None
        else event.last_updated_at.astimezone(UTC)
    )
    if reported_utc > last_utc:
        event.last_updated_at = reported_utc
        event.status = "updated"

    # Merge compact fingerprints up to bounded size for future matching.
    prev_fp = event.extra_metadata.get("similarity_fingerprint")
    if isinstance(prev_fp, list) and shingle_fingerprint:
        merged_fp = sorted(set(prev_fp) | set(shingle_fingerprint))[:64]
        event.extra_metadata = {**event.extra_metadata, "similarity_fingerprint": merged_fp}
    return True
