"""Builds evidence-grounded company intelligence profiles from existing FinNews tables."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.company import Company, CompanyIdentifier
from app.models.document import Document
from app.models.intelligence import (
    DocumentEntity,
    DocumentProcessingState,
    Event,
    EventDocument,
    SentimentResult,
)
from app.rag.evidence.contradictions import ClaimDocument, detect_contradictions
from app.research.common import (
    MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
    RESEARCH_DISCLAIMER,
    EvidenceReference,
    ExtractedFinancialMetric,
    SentimentSnapshot,
    TimeWindow,
    build_doc_evidence_references,
    extract_financial_metrics_from_documents,
    permitted_document_text,
    summarize_sentiment_rows,
)
from app.research.risk_opportunity.service import FindingRecord, extract_company_findings


@dataclass(frozen=True)
class CompanyDevelopmentItem:
    """Significant document-backed financial development."""

    document_id: int
    evidence_id: str
    title: str
    publisher: str
    source_url: str
    published_at: datetime | None
    document_type: str
    content_completeness: str
    summary_text: str | None
    summary_type: str | None
    is_primary_company: bool
    relevance_score: float


@dataclass(frozen=True)
class CompanyEventSummary:
    """Clustered financial event linked to a company with source diversity stats."""

    event_id: int
    event_type: str
    title: str
    description: str | None
    event_date: date | None
    first_reported_at: datetime
    last_updated_at: datetime
    confidence: float
    importance_score: float
    status: str
    document_count: int
    distinct_publishers: int
    evidence_ids: tuple[str, ...]
    has_possible_syndication: bool
    contradictory_notes: tuple[str, ...]


@dataclass(frozen=True)
class CompanyIntelligenceProfile:
    """Structured evidence-grounded company intelligence profile."""

    company_id: int
    canonical_name: str
    legal_name: str | None
    primary_ticker: str | None
    exchange: str | None
    country_code: str | None
    sector: str | None
    industry: str | None
    cik: str | None
    isin: str | None
    website: str | None
    description: str | None
    identifiers: list[dict[str, object]]
    period_label: str
    period_since: datetime | None
    period_until: datetime | None
    data_coverage: dict[str, object]
    recent_developments: list[CompanyDevelopmentItem]
    financial_metrics: list[ExtractedFinancialMetric]
    sentiment: SentimentSnapshot
    events: list[CompanyEventSummary]
    risks: list[FindingRecord]
    opportunities: list[FindingRecord]
    contradictions: list[str]
    references: list[EvidenceReference]
    limitations: list[str] = field(default_factory=list)
    market_price_note: str = MARKET_PRICE_UNAVAILABLE_DISCLAIMER
    disclaimer: str = RESEARCH_DISCLAIMER


def build_company_intelligence_profile(
    session: Session,
    *,
    company: Company,
    window: TimeWindow,
    max_documents: int = 50,
    include_risks_opportunities: bool = True,
) -> CompanyIntelligenceProfile:
    """Assemble a complete company intelligence profile strictly from stored data."""
    identifiers = [
        {
            "identifier_type": ident.identifier_type,
            "identifier_value": ident.identifier_value,
            "source": ident.source,
            "confidence": ident.confidence,
        }
        for ident in session.scalars(
            select(CompanyIdentifier)
            .where(CompanyIdentifier.company_id == company.id)
            .order_by(CompanyIdentifier.identifier_type, CompanyIdentifier.identifier_value)
        ).all()
    ]

    # Documents resolved to this company within the time window.
    doc_filters = [
        DocumentEntity.company_id == company.id,
        DocumentEntity.resolution_status == "resolved",
    ]
    if window.since is not None:
        doc_filters.append(Document.published_at >= window.since)
    if window.until is not None:
        doc_filters.append(Document.published_at <= window.until)

    doc_rows = list(
        session.execute(
            select(Document, DocumentEntity, DocumentProcessingState)
            .join(DocumentEntity, DocumentEntity.document_id == Document.id)
            .outerjoin(DocumentProcessingState, DocumentProcessingState.document_id == Document.id)
            .where(*doc_filters)
            .order_by(desc(Document.published_at), desc(DocumentEntity.relevance_score))
            .limit(max_documents)
        ).all()
    )

    docs: list[Document] = []
    ent_by_doc: dict[int, DocumentEntity] = {}
    state_by_doc: dict[int, DocumentProcessingState | None] = {}
    for doc, ent, state in doc_rows:
        if doc.id not in ent_by_doc:
            docs.append(doc)
            ent_by_doc[doc.id] = ent
            state_by_doc[doc.id] = state

    refs, ev_by_doc, validated_chunk_citations = build_doc_evidence_references(session, docs)

    developments = []
    for doc in docs:
        state_row = state_by_doc.get(doc.id)
        developments.append(
            CompanyDevelopmentItem(
                document_id=doc.id,
                evidence_id=ev_by_doc[doc.id],
                title=doc.title,
                publisher=doc.publisher,
                source_url=doc.original_url,
                published_at=doc.published_at,
                document_type=doc.document_type,
                content_completeness=doc.content_completeness,
                summary_text=state_row.summary_text if state_row is not None else None,
                summary_type=state_row.summary_type if state_row is not None else None,
                is_primary_company=ent_by_doc[doc.id].is_primary_company,
                relevance_score=ent_by_doc[doc.id].relevance_score,
            )
        )

    metrics = extract_financial_metrics_from_documents(docs, ev_by_doc)

    # Sentiment snapshot (company-specific first, falling back to document-level linked rows).
    sent_filters = [SentimentResult.company_id == company.id]
    if window.since is not None:
        sent_filters.append(SentimentResult.analyzed_at >= window.since)
    if window.until is not None:
        sent_filters.append(SentimentResult.analyzed_at <= window.until)
    sent_rows = list(
        session.scalars(
            select(SentimentResult).where(*sent_filters).order_by(SentimentResult.analyzed_at.asc())
        ).all()
    )
    sentiment = summarize_sentiment_rows(sent_rows)

    # Contradictions across retrieved documents.
    claim_docs = [
        ClaimDocument(
            document_id=d.id,
            chunk_id=d.id,
            publisher=d.publisher,
            published_at=d.published_at,
            text=permitted_document_text(d),
            company_ids=(company.id,),
        )
        for d in docs
    ]
    contradictions = detect_contradictions(claim_docs)
    contra_by_doc: dict[int, list[str]] = defaultdict(list)
    contra_notes: list[str] = []
    for c in contradictions:
        if c.label == "potential_contradiction":
            contra_by_doc[c.claim_a_document_id].append(c.explanation)
            contra_by_doc[c.claim_b_document_id].append(c.explanation)
            contra_notes.append(c.explanation)
        elif c.label in ("different_reporting_period", "possible_unit_or_currency_difference"):
            contra_notes.append(f"[{c.label}] {c.explanation}")

    # Events for this company.
    ev_filters = [Event.primary_company_id == company.id]
    if window.since is not None:
        ev_filters.append(Event.first_reported_at >= window.since)
    if window.until is not None:
        ev_filters.append(Event.first_reported_at <= window.until)
    events = list(
        session.scalars(
            select(Event)
            .where(*ev_filters)
            .order_by(desc(Event.importance_score), desc(Event.last_updated_at))
            .limit(30)
        ).all()
    )

    event_summaries: list[CompanyEventSummary] = []
    if events:
        ev_links = list(
            session.execute(
                select(EventDocument, Document)
                .join(Document, Document.id == EventDocument.document_id)
                .where(EventDocument.event_id.in_([e.id for e in events]))
            ).all()
        )
        links_by_event: dict[int, list[tuple[EventDocument, Document]]] = defaultdict(list)
        for link, doc in ev_links:
            links_by_event[link.event_id].append((link, doc))

        for ev in events:
            pairs = links_by_event.get(ev.id, [])
            pubs = {d.publisher.strip().lower() for _, d in pairs if d.publisher}
            has_synd = any(lnk.relationship_type == "syndicated_duplicate" for lnk, _ in pairs)
            ev_ids = tuple(ev_by_doc[d.id] for _, d in pairs if d.id in ev_by_doc)
            ev_contra: list[str] = []
            for _, d in pairs:
                ev_contra.extend(contra_by_doc.get(d.id, []))
            event_summaries.append(
                CompanyEventSummary(
                    event_id=ev.id,
                    event_type=ev.event_type,
                    title=ev.title,
                    description=ev.description,
                    event_date=ev.event_date,
                    first_reported_at=ev.first_reported_at,
                    last_updated_at=ev.last_updated_at,
                    confidence=ev.confidence,
                    importance_score=ev.importance_score,
                    status=ev.status,
                    document_count=len(pairs),
                    distinct_publishers=len(pubs),
                    evidence_ids=ev_ids,
                    has_possible_syndication=has_synd,
                    contradictory_notes=tuple(dict.fromkeys(ev_contra)),
                )
            )

    risks: list[FindingRecord] = []
    opportunities: list[FindingRecord] = []
    if include_risks_opportunities:
        ro = extract_company_findings(
            session,
            company=company,
            window=window,
            max_documents=max_documents,
        )
        risks = ro.risks
        opportunities = ro.opportunities

    distinct_publishers = sorted({d.publisher for d in docs if d.publisher})
    pub_dates = [d.published_at for d in docs if d.published_at is not None]
    completeness_counts: dict[str, int] = defaultdict(int)
    for d in docs:
        completeness_counts[d.content_completeness] += 1

    limitations: list[str] = []
    if not docs:
        limitations.append(
            f"No ingested documents matched {company.canonical_name} "
            f"within '{window.period_label}'."
        )
    elif len(distinct_publishers) < 2:
        limitations.append(
            "Single-publisher coverage only; independent cross-source corroboration is unavailable."
        )
    if completeness_counts.get("metadata_only", 0) == len(docs) and docs:
        limitations.append(
            "All available records are metadata-only headlines without snippet or full text."
        )
    if not metrics:
        limitations.append(
            "No structured financial figures were extracted from permitted content in this window."
        )
    if sentiment.total == 0:
        limitations.append("No Phase 3 sentiment records exist for this company in this window.")
    limitations.append(
        "Historical coverage reflects only documents ingested by FinNews; it is not exhaustive."
    )
    limitations.append(MARKET_PRICE_UNAVAILABLE_DISCLAIMER)

    coverage: dict[str, object] = {
        "document_count": len(docs),
        "event_count": len(event_summaries),
        "distinct_publishers": len(distinct_publishers),
        "publishers": distinct_publishers,
        "chunk_validated_citations": validated_chunk_citations,
        "content_completeness": dict(completeness_counts),
        "earliest_published_at": min(pub_dates).isoformat() if pub_dates else None,
        "latest_published_at": max(pub_dates).isoformat() if pub_dates else None,
        "period_label": window.period_label,
    }

    return CompanyIntelligenceProfile(
        company_id=company.id,
        canonical_name=company.canonical_name,
        legal_name=company.legal_name,
        primary_ticker=company.primary_ticker,
        exchange=company.exchange,
        country_code=company.country_code,
        sector=company.sector,
        industry=company.industry,
        cik=company.cik,
        isin=company.isin,
        website=company.website,
        description=company.description,
        identifiers=identifiers,
        period_label=window.period_label,
        period_since=window.since,
        period_until=window.until,
        data_coverage=coverage,
        recent_developments=developments,
        financial_metrics=metrics,
        sentiment=sentiment,
        events=event_summaries,
        risks=risks,
        opportunities=opportunities,
        contradictions=list(dict.fromkeys(contra_notes)),
        references=refs,
        limitations=limitations,
    )
