"""Qualitative event impact analysis reusing Phase 3 event taxonomy and Phase 5 checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Literal

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.document import Document
from app.models.intelligence import DocumentEntity, Event, EventDocument, SentimentResult
from app.rag.evidence.contradictions import ClaimDocument, detect_contradictions
from app.research.common import (
    MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
    RESEARCH_DISCLAIMER,
    EvidenceReference,
    SentimentSnapshot,
    build_doc_evidence_references,
    permitted_document_text,
    summarize_sentiment_rows,
)

QualitativeImpact = Literal[
    "potentially_positive",
    "potentially_negative",
    "mixed",
    "unclear",
    "insufficient_evidence",
]

_NEG_EVENT_TYPES = frozenset(
    {
        "product_failure",
        "regulatory_investigation",
        "legal_proceeding",
        "layoffs",
        "bankruptcy",
        "supply_chain_disruption",
        "executive_departure",
    }
)
_POS_EVENT_TYPES = frozenset({"product_launch", "stock_buyback", "dividend"})


@dataclass(frozen=True)
class EventImpactAnalysis:
    """Evidence-grounded event impact report without unvalidated numerical scores."""

    event_id: int
    event_title: str
    event_category: str
    event_date: date | None
    first_detected_at: datetime
    last_updated_at: datetime
    status: str
    companies_involved: list[dict[str, object]]
    qualitative_impact: QualitativeImpact
    impact_rationale: str
    corroboration_label: str
    distinct_publishers: int
    independent_source_estimate: int
    syndicated_count: int
    document_count: int
    observed_sentiment: SentimentSnapshot
    contradictions: list[dict[str, object]]
    analytical_breakdown: dict[str, str]
    related_documents: list[dict[str, object]]
    references: list[EvidenceReference]
    limitations: list[str] = field(default_factory=list)
    market_price_impact: str = MARKET_PRICE_UNAVAILABLE_DISCLAIMER
    disclaimer: str = RESEARCH_DISCLAIMER


def _classify_qualitative_impact(
    *,
    event_type: str,
    sentiment: SentimentSnapshot,
    doc_count: int,
    has_contradictions: bool,
) -> tuple[QualitativeImpact, str]:
    if doc_count == 0:
        return (
            "insufficient_evidence",
            "No supporting documents are linked to this event.",
        )
    if has_contradictions:
        return (
            "mixed",
            "Supporting reports contain potential contradictions or conflicting claims.",
        )
    if event_type in _NEG_EVENT_TYPES and sentiment.negative >= sentiment.positive:
        return (
            "potentially_negative",
            f"Event category '{event_type}' typically indicates operational, legal, "
            "or financial headwinds.",
        )
    if event_type in _POS_EVENT_TYPES and sentiment.positive > sentiment.negative:
        return (
            "potentially_positive",
            f"Event category '{event_type}' aligns with positive observed reporting tone; "
            "outcomes remain uncertain.",
        )
    if sentiment.total >= 2 and sentiment.positive > 0 and sentiment.negative > 0:
        return (
            "mixed",
            "Linked reporting shows both positive and negative sentiment signals.",
        )
    if sentiment.total > 0 and sentiment.positive > sentiment.negative + sentiment.neutral:
        return (
            "potentially_positive",
            "Observed publisher tone skews positive; media sentiment is not a guaranteed outcome.",
        )
    if sentiment.total > 0 and sentiment.negative > sentiment.positive + sentiment.neutral:
        return (
            "potentially_negative",
            "Observed publisher tone skews negative; media sentiment is not a guaranteed outcome.",
        )
    return (
        "unclear",
        "Available metadata and event category do not establish a clear directional "
        "business implication.",
    )


def analyze_event_impact(
    session: Session,
    *,
    event: Event,
) -> EventImpactAnalysis:
    """Build a structured qualitative analysis answering the 8 Phase 7 event questions."""
    linked = list(
        session.execute(
            select(EventDocument, Document)
            .join(Document, Document.id == EventDocument.document_id)
            .where(EventDocument.event_id == event.id)
            .order_by(desc(EventDocument.relevance_score), desc(Document.published_at))
        ).all()
    )
    docs = [doc for _, doc in linked]
    rels = {doc.id: link.relationship_type for link, doc in linked}
    refs, ev_by_doc, _ = build_doc_evidence_references(session, docs)

    # Companies involved (primary + any resolved entity across linked documents).
    company_ids: set[int] = set()
    if event.primary_company_id is not None:
        company_ids.add(event.primary_company_id)
    if docs:
        ent_rows = session.scalars(
            select(DocumentEntity).where(
                DocumentEntity.document_id.in_([d.id for d in docs]),
                DocumentEntity.resolution_status == "resolved",
                DocumentEntity.company_id.is_not(None),
            )
        ).all()
        for ent in ent_rows:
            if ent.company_id is not None:
                company_ids.add(ent.company_id)

    companies_info: list[dict[str, object]] = []
    if company_ids:
        for comp in session.scalars(
            select(Company).where(Company.id.in_(sorted(company_ids)))
        ).all():
            companies_info.append(
                {
                    "company_id": comp.id,
                    "canonical_name": comp.canonical_name,
                    "primary_ticker": comp.primary_ticker,
                    "sector": comp.sector,
                    "is_primary": comp.id == event.primary_company_id,
                }
            )

    # Publisher diversity & syndication.
    publishers = {d.publisher.strip().lower() for d in docs if d.publisher}
    syndicated_count = sum(1 for d in docs if rels.get(d.id) == "syndicated_duplicate")
    non_synd_pubs = {
        d.publisher.strip().lower()
        for d in docs
        if d.publisher and rels.get(d.id) != "syndicated_duplicate"
    }
    if len(docs) <= 1:
        corr_label = "single_source"
    elif len(publishers) <= 1:
        corr_label = "multiple_reports_same_publisher"
    elif syndicated_count > 0:
        corr_label = "multiple_publishers_possible_syndication"
    else:
        corr_label = "multiple_apparently_independent_sources"

    # Contradictions.
    claim_docs = [
        ClaimDocument(
            document_id=d.id,
            chunk_id=d.id,
            publisher=d.publisher,
            published_at=d.published_at,
            text=permitted_document_text(d),
            company_ids=tuple(sorted(company_ids)),
        )
        for d in docs
    ]
    contradictions_raw = detect_contradictions(claim_docs)
    contra_payload: list[dict[str, object]] = [
        {
            "label": c.label,
            "metric_or_topic": c.metric_or_topic,
            "claim_a_publisher": c.claim_a_publisher,
            "claim_a_excerpt": c.claim_a_excerpt,
            "claim_b_publisher": c.claim_b_publisher,
            "claim_b_excerpt": c.claim_b_excerpt,
            "explanation": c.explanation,
        }
        for c in contradictions_raw
    ]
    has_direct_contra = any(c.label == "potential_contradiction" for c in contradictions_raw)

    # Observed sentiment over linked documents.
    sent_rows: list[SentimentResult] = []
    if docs:
        sent_rows = list(
            session.scalars(
                select(SentimentResult)
                .where(SentimentResult.document_id.in_([d.id for d in docs]))
                .order_by(SentimentResult.analyzed_at.asc())
            ).all()
        )
    sentiment = summarize_sentiment_rows(sent_rows)

    impact, impact_rationale = _classify_qualitative_impact(
        event_type=event.event_type,
        sentiment=sentiment,
        doc_count=len(docs),
        has_contradictions=has_direct_contra,
    )

    company_names = ", ".join(str(c["canonical_name"]) for c in companies_info) or "None resolved"
    confirmed_parts: list[str] = []
    unconfirmed_parts: list[str] = []
    for d in docs:
        if d.document_type in ("regulatory_filing", "central_bank_release") or (
            len(non_synd_pubs) >= 2 and rels.get(d.id) != "syndicated_duplicate"
        ):
            confirmed_parts.append(f"{d.publisher}: '{d.title}' ({ev_by_doc[d.id]})")
        else:
            unconfirmed_parts.append(f"{d.publisher}: '{d.title}' ({ev_by_doc[d.id]})")

    breakdown = {
        "what_happened": (
            f"{event.title}" + (f" — {event.description[:280]}" if event.description else "")
        ),
        "what_is_confirmed": (
            "; ".join(confirmed_parts[:4])
            if confirmed_parts
            else (
                "No official filing or independently corroborated multi-publisher "
                "report is linked yet."
            )
        ),
        "reported_not_independently_confirmed": (
            "; ".join(unconfirmed_parts[:4])
            if unconfirmed_parts
            else "All linked reports belong to official sources or multiple distinct publishers."
        ),
        "companies_or_sectors_involved": company_names,
        "why_it_may_matter": (
            f"Categorized as '{event.event_type}' "
            f"(phase-3 importance heuristic={event.importance_score:.2f}). "
            f"Qualitative assessment: {impact.replace('_', ' ')}."
        ),
        "potential_business_implications": (
            f"{impact_rationale} This is a qualitative research interpretation, "
            "not a causal claim or forecast."
        ),
        "remaining_uncertainties": (
            "Contradictory reports remain unresolved. " if has_direct_contra else ""
        )
        + (
            "Only headline/metadata records are available for part or all of this event. "
            if any(d.content_completeness == "metadata_only" for d in docs)
            else ""
        )
        + MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
        "additional_information_needed": (
            "Primary company filings (10-Q/10-K/8-K), regulator orders, subsequent earnings "
            "disclosures, and verified market-price series would improve assessment accuracy."
        ),
    }

    limitations = [
        "No arbitrary numerical impact score is assigned without a validated methodology.",
        "Temporal association between news and business outcomes does not prove causation.",
        MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
    ]
    if syndicated_count > 0:
        limitations.append(
            f"{syndicated_count} linked document(s) flagged as possible syndication."
        )
    if len(non_synd_pubs) < 2:
        limitations.append("Fewer than two apparently independent publishers linked to this event.")

    return EventImpactAnalysis(
        event_id=event.id,
        event_title=event.title,
        event_category=event.event_type,
        event_date=event.event_date,
        first_detected_at=event.first_reported_at,
        last_updated_at=event.last_updated_at,
        status=event.status,
        companies_involved=companies_info,
        qualitative_impact=impact,
        impact_rationale=impact_rationale,
        corroboration_label=corr_label,
        distinct_publishers=len(publishers),
        independent_source_estimate=len(non_synd_pubs),
        syndicated_count=syndicated_count,
        document_count=len(docs),
        observed_sentiment=sentiment,
        contradictions=contra_payload,
        analytical_breakdown=breakdown,
        related_documents=[
            {
                "document_id": d.id,
                "evidence_id": ev_by_doc[d.id],
                "title": d.title,
                "publisher": d.publisher,
                "source_url": d.original_url,
                "published_at": d.published_at.isoformat() if d.published_at else None,
                "content_completeness": d.content_completeness,
                "relationship_type": rels.get(d.id, "corroborating_report"),
            }
            for d in docs
        ],
        references=refs,
        limitations=limitations,
    )
