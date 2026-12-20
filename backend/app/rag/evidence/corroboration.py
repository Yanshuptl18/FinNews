"""Source diversity and cross-source corroboration assessment.

Distinguishes independent publishers from repeated syndicated content and avoids
equating article count with factual truth.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Literal

from app.rag.reranking.reranker import RerankedCandidate

CorroborationLabel = Literal[
    "single_source",
    "multiple_reports_same_publisher",
    "multiple_publishers_possible_syndication",
    "multiple_apparently_independent_sources",
]


@dataclass(frozen=True)
class EventCorroborationGroup:
    """Reports grouped around a single canonical event ID."""

    event_id: int
    publishers: tuple[str, ...]
    document_ids: tuple[int, ...]
    has_possible_syndication: bool


@dataclass(frozen=True)
class CorroborationAssessment:
    """Transparent corroboration classification for a selected evidence set."""

    label: CorroborationLabel
    total_documents: int
    distinct_publishers: int
    independent_source_estimate: int
    syndicated_count: int
    event_groups: tuple[EventCorroborationGroup, ...]
    explanation: str


def assess_corroboration(candidates: list[RerankedCandidate]) -> CorroborationAssessment:
    """Assess publisher diversity and likely syndication across evidence candidates."""
    if not candidates:
        return CorroborationAssessment(
            label="single_source",
            total_documents=0,
            distinct_publishers=0,
            independent_source_estimate=0,
            syndicated_count=0,
            event_groups=(),
            explanation="No evidence documents available to assess corroboration.",
        )

    doc_seen: set[int] = set()
    publishers: set[str] = set()
    syndicated_docs = 0
    non_syndicated_publishers: set[str] = set()
    event_docs: dict[int, set[int]] = defaultdict(set)
    event_pubs: dict[int, set[str]] = defaultdict(set)
    event_synd: dict[int, bool] = defaultdict(bool)

    for cand in candidates:
        doc_id = cand.hit.provenance.document_id
        pub = cand.hit.provenance.publisher.strip().lower()
        if doc_id not in doc_seen:
            doc_seen.add(doc_id)
            publishers.add(pub)
            if cand.context.is_likely_syndicated:
                syndicated_docs += 1
            else:
                non_syndicated_publishers.add(pub)

        for eid in cand.context.event_ids:
            event_docs[eid].add(doc_id)
            event_pubs[eid].add(cand.hit.provenance.publisher)
            if cand.context.is_likely_syndicated:
                event_synd[eid] = True

    total_docs = len(doc_seen)
    distinct_pubs = len(publishers)
    indep_est = len(non_syndicated_publishers)

    event_groups = tuple(
        EventCorroborationGroup(
            event_id=eid,
            publishers=tuple(sorted(event_pubs[eid])),
            document_ids=tuple(sorted(event_docs[eid])),
            has_possible_syndication=event_synd[eid],
        )
        for eid in sorted(event_docs.keys())
    )

    label: CorroborationLabel
    if total_docs <= 1:
        label = "single_source"
        explanation = "Only one source document supports this evidence set."
    elif distinct_pubs <= 1:
        label = "multiple_reports_same_publisher"
        explanation = (
            f"{total_docs} documents were returned, but all originate from the same publisher."
        )
    elif syndicated_docs > 0 and indep_est < 2:
        label = "multiple_publishers_possible_syndication"
        explanation = (
            f"{distinct_pubs} publishers appear, but overlap suggests possible syndication "
            "rather than independent confirmation."
        )
    elif syndicated_docs > 0:
        label = "multiple_publishers_possible_syndication"
        explanation = (
            f"{distinct_pubs} publishers returned including {syndicated_docs} potentially "
            "syndicated report(s); treat independent count conservatively."
        )
    else:
        label = "multiple_apparently_independent_sources"
        explanation = (
            f"{indep_est} distinct publishers appear without detected syndication overlap. "
            "Independent publication count does not guarantee factual accuracy."
        )

    return CorroborationAssessment(
        label=label,
        total_documents=total_docs,
        distinct_publishers=distinct_pubs,
        independent_source_estimate=indep_est,
        syndicated_count=syndicated_docs,
        event_groups=event_groups,
        explanation=explanation,
    )
