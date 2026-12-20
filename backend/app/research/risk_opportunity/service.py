"""Evidence-grounded risk and opportunity identification with event-cluster deduplication.

Every finding maps directly to persisted documents/events/contradictions.
Never presents announcements as guaranteed outcomes or investment advice.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.document import Document
from app.models.intelligence import DocumentEntity, Event, EventDocument, SentimentResult
from app.rag.evidence.contradictions import ClaimDocument, detect_contradictions
from app.research.common import (
    RESEARCH_DISCLAIMER,
    EvidenceReference,
    TimeWindow,
    build_doc_evidence_references,
    permitted_document_text,
    stable_finding_id,
)

FindingType = Literal["risk", "opportunity"]
ConfidenceCategory = Literal[
    "strong_evidence",
    "moderate_evidence",
    "limited_evidence",
    "unverified",
]


@dataclass(frozen=True)
class FindingRule:
    finding_type: FindingType
    category: str
    event_types: tuple[str, ...]
    patterns: tuple[str, ...]
    monitoring_indicators: tuple[str, ...]


RISK_RULES: tuple[FindingRule, ...] = (
    FindingRule(
        "risk",
        "regulatory_risk",
        ("regulatory_investigation", "government_policy_change"),
        (
            r"\b(?:regulatory|sec|antitrust|ftc|doj|sebi|rbi|eu)\s+(?:probe|investigation|scrutiny|fine|charges|crackdown)\b",
        ),
        ("Official regulator filings and orders", "Legal contingencies in 10-Q/10-K disclosures"),
    ),
    FindingRule(
        "risk",
        "litigation_risk",
        ("legal_proceeding",),
        (r"\b(?:lawsuit|litigation|class[- ]action|indictment|sued|verdict|subpoena)\b",),
        ("Court docket updates and settlement disclosures", "Accrued legal reserve changes"),
    ),
    FindingRule(
        "risk",
        "financial_leverage",
        ("debt_announcement",),
        (
            r"\b(?:high debt|leverage|downgrade|debt burden|refinancing risk|"
            r"debt offering|senior notes)\b",
        ),
        ("Debt-to-EBITDA and interest coverage trends", "Credit rating agency notices"),
    ),
    FindingRule(
        "risk",
        "liquidity_concerns",
        ("bankruptcy",),
        (
            r"\b(?:liquidity|cash crunch|going concern|bankruptcy|chapter 11|"
            r"chapter 7|insolvency|default)\b",
        ),
        ("Cash and equivalents vs short-term maturities", "Operating cash flow updates"),
    ),
    FindingRule(
        "risk",
        "earnings_deterioration",
        ("profit_loss_announcement", "earnings_announcement"),
        (
            r"\b(?:earnings miss|profit warning|revenue fell|revenue declined|"
            r"net loss|operating loss|slumped|margin compression)\b",
        ),
        ("Quarterly revenue and margin trends", "Management guidance revisions"),
    ),
    FindingRule(
        "risk",
        "operational_disruption",
        ("product_failure", "layoffs"),
        (
            r"\b(?:recall|outage|factory halt|plant shutdown|layoffs|job cuts|"
            r"workforce reduction|operational disruption)\b",
        ),
        ("Service availability and recall remediation status", "Workforce and restructuring costs"),
    ),
    FindingRule(
        "risk",
        "supply_chain_exposure",
        ("supply_chain_disruption",),
        (r"\b(?:supply chain|port strike|shipping delays?|component shortage|chip shortage)\b",),
        ("Supplier lead times and inventory levels", "Gross margin impact commentary"),
    ),
    FindingRule(
        "risk",
        "competitive_pressure",
        (),
        (
            r"\b(?:competitive pressure|market share loss|losing market share|"
            r"price war|intense competition)\b",
        ),
        ("Pricing commentary and segment share disclosures", "Competitor product launches"),
    ),
    FindingRule(
        "risk",
        "cybersecurity_incident",
        (),
        (r"\b(?:cyberattack|cybersecurity|data breach|ransomware|security breach|hacked)\b",),
        (
            "Incident remediation filings (e.g., Form 8-K Item 1.05)",
            "Potential customer churn or fines",
        ),
    ),
    FindingRule(
        "risk",
        "governance_concerns",
        ("executive_departure",),
        (
            r"\b(?:ceo resigns|cfo resigns|steps down|ousted|material weakness|"
            r"accounting restatement|governance)\b",
        ),
        (
            "Permanent executive succession announcements",
            "Audit committee and internal control filings",
        ),
    ),
    FindingRule(
        "risk",
        "geopolitical_exposure",
        ("geopolitical_development",),
        (r"\b(?:sanctions|trade war|tariff|tariffs|export controls?|embargo|geopolitical)\b",),
        ("Government trade policy announcements", "Geographic revenue concentration"),
    ),
    FindingRule(
        "risk",
        "reputation_risk",
        (),
        (
            r"\b(?:boycott|backlash|whistleblower|scandal|"
            r"reputation(?:al)? risk|fraud allegation)\b",
        ),
        ("Customer sentiment and regulatory responses", "Follow-up independent reporting"),
    ),
)

OPPORTUNITY_RULES: tuple[FindingRule, ...] = (
    FindingRule(
        "opportunity",
        "new_product_launch",
        ("product_launch",),
        (
            r"\b(?:launches|launched|unveils|unveiled|rolls out|"
            r"new product|new platform|new chip)\b",
        ),
        ("Early customer adoption metrics", "Follow-on revenue contribution"),
    ),
    FindingRule(
        "opportunity",
        "market_expansion",
        (),
        (
            r"\b(?:expands into|market expansion|new market|"
            r"international expansion|opens new facility|new region)\b",
        ),
        ("Regional revenue growth", "Capital expenditure execution"),
    ),
    FindingRule(
        "opportunity",
        "strategic_partnership",
        (),
        (r"\b(?:partnership|strategic alliance|joint venture|collaborat(?:es|ion)|teams up)\b",),
        ("Commercial rollout milestones", "Disclosed contract terms and revenue share"),
    ),
    FindingRule(
        "opportunity",
        "acquisitions",
        ("merger_acquisition",),
        (r"\b(?:acquires|acquired|acquisition of|merger agreement|takeover deal)\b",),
        ("Regulatory approval progress", "Post-merger integration and synergy updates"),
    ),
    FindingRule(
        "opportunity",
        "technology_development",
        (),
        (r"\b(?:breakthrough|ai model|patent approval|next-generation|r&d milestone)\b",),
        ("Commercialization timeline", "Independent technical benchmarks"),
    ),
    FindingRule(
        "opportunity",
        "improved_financial_performance",
        (
            "earnings_announcement",
            "revenue_update",
            "profit_loss_announcement",
            "stock_buyback",
            "dividend",
        ),
        (
            r"\b(?:earnings beat|revenue rose|revenue grew|record revenue|"
            r"profit rose|profit surged|raised guidance|dividend hike|buyback)\b",
        ),
        ("Sustainability of growth in subsequent quarters", "Operating cash flow conversion"),
    ),
    FindingRule(
        "opportunity",
        "regulatory_tailwind",
        ("government_policy_change",),
        (
            r"\b(?:subsidy|subsidies|tax credit|regulatory approval|"
            r"fda approval|cleared by regulators)\b",
        ),
        ("Final rule implementation and eligibility", "Timeline to commercial benefit"),
    ),
    FindingRule(
        "opportunity",
        "demand_growth",
        (),
        (r"\b(?:strong demand|surging demand|order backlog|record orders|demand growth)\b",),
        ("Backlog conversion rate", "Supply capacity readiness"),
    ),
    FindingRule(
        "opportunity",
        "new_contracts",
        (),
        (
            r"\b(?:wins contract|multi-year contract|major contract|"
            r"awarded .* contract|signed deal)\b",
        ),
        ("Contract duration and recognition schedule", "Counterparty execution risk"),
    ),
    FindingRule(
        "opportunity",
        "business_restructuring",
        (),
        (r"\b(?:cost savings|efficiency program|spin-?off|divestiture|streamlining operations)\b",),
        ("Margin expansion versus restructuring charges", "Execution against stated targets"),
    ),
)


@dataclass(frozen=True)
class FindingRecord:
    """Single evidence-grounded risk or opportunity finding."""

    finding_id: str
    subject_label: str
    company_id: int | None
    finding_type: FindingType
    category: str
    title: str
    description: str
    event_id: int | None
    evidence_ids: tuple[str, ...]
    supporting_sources: tuple[str, ...]
    document_count: int
    independent_source_count: int
    first_observed_at: datetime | None
    latest_observed_at: datetime | None
    confidence: ConfidenceCategory
    evidence_strength: str
    limitations: tuple[str, ...]
    contradictory_evidence: tuple[str, ...]
    monitoring_indicators: tuple[str, ...]


@dataclass(frozen=True)
class RiskOpportunityResult:
    """Aggregated, deduplicated risk and opportunity findings for a company."""

    company_id: int
    company_name: str
    period_label: str
    risks: list[FindingRecord]
    opportunities: list[FindingRecord]
    references: list[EvidenceReference]
    total_documents_examined: int
    total_events_examined: int
    contradiction_notes: list[str]
    limitations: list[str] = field(default_factory=list)
    disclaimer: str = RESEARCH_DISCLAIMER


def _classify_confidence(
    *,
    independent_sources: int,
    has_event_link: bool,
    has_contradiction: bool,
    has_non_metadata: bool,
) -> tuple[ConfidenceCategory, str]:
    if independent_sources >= 2 and has_non_metadata and not has_contradiction:
        return "strong_evidence", f"{independent_sources} distinct publishers with corroboration."
    if independent_sources >= 2 and has_contradiction:
        return (
            "moderate_evidence",
            f"{independent_sources} distinct publishers, but contradictory claims exist.",
        )
    if (
        independent_sources == 1 and has_event_link and has_non_metadata
    ) or independent_sources >= 2:
        return "moderate_evidence", "Supported by structured event and/or snippet/full text."
    if independent_sources == 1 and (has_non_metadata or has_event_link):
        return "limited_evidence", "Single publisher source only; awaits independent confirmation."
    return "unverified", "Headline/metadata-only or unconfirmed single mention."


def _load_company_docs_and_events(
    session: Session,
    company_id: int,
    window: TimeWindow,
    max_docs: int,
) -> tuple[list[Document], list[Event], dict[int, list[int]], dict[int, str]]:
    doc_filters = [
        DocumentEntity.company_id == company_id,
        DocumentEntity.resolution_status == "resolved",
    ]
    if window.since is not None:
        doc_filters.append(Document.published_at >= window.since)
    if window.until is not None:
        doc_filters.append(Document.published_at <= window.until)

    docs = list(
        session.scalars(
            select(Document)
            .join(DocumentEntity, DocumentEntity.document_id == Document.id)
            .where(*doc_filters)
            .order_by(desc(Document.published_at), desc(Document.id))
            .limit(max_docs)
        ).all()
    )
    doc_ids = [d.id for d in docs]

    event_filters = [Event.primary_company_id == company_id]
    if window.since is not None:
        event_filters.append(Event.first_reported_at >= window.since)
    if window.until is not None:
        event_filters.append(Event.first_reported_at <= window.until)

    events = list(
        session.scalars(
            select(Event)
            .where(*event_filters)
            .order_by(desc(Event.importance_score), desc(Event.last_updated_at))
            .limit(50)
        ).all()
    )

    event_docs: dict[int, list[int]] = defaultdict(list)
    doc_relationship: dict[int, str] = {}
    if events:
        ev_ids = [e.id for e in events]
        for link in session.scalars(
            select(EventDocument).where(EventDocument.event_id.in_(ev_ids))
        ).all():
            event_docs[link.event_id].append(link.document_id)
            if link.relationship_type == "syndicated_duplicate":
                doc_relationship[link.document_id] = "syndicated_duplicate"
            else:
                doc_relationship.setdefault(link.document_id, link.relationship_type)
            if link.document_id not in doc_ids and len(docs) < max_docs:
                extra = session.get(Document, link.document_id)
                if extra is not None:
                    docs.append(extra)
                    doc_ids.append(extra.id)

    # Deduplicate docs preserving order
    unique_docs: dict[int, Document] = {}
    for d in docs:
        unique_docs.setdefault(d.id, d)
    return list(unique_docs.values()), events, event_docs, doc_relationship


def extract_company_findings(
    session: Session,
    *,
    company: Company,
    window: TimeWindow,
    finding_filter: FindingType | None = None,
    max_documents: int = 50,
) -> RiskOpportunityResult:
    """Identify deduplicated, evidence-backed risks and opportunities for a company."""
    docs, events, event_doc_map, doc_rels = _load_company_docs_and_events(
        session, company.id, window, max_documents
    )
    refs, ev_by_doc, _ = build_doc_evidence_references(session, docs)
    docs_by_id = {d.id: d for d in docs}

    # Check contradictions across permitted document text.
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

    # Load document-level sentiment to avoid misclassifying purely positive/negative headlines.
    doc_sentiment: dict[int, str] = {}
    if docs:
        for sr in session.scalars(
            select(SentimentResult).where(SentimentResult.document_id.in_(list(docs_by_id)))
        ).all():
            if sr.company_id == company.id or sr.document_id not in doc_sentiment:
                doc_sentiment[sr.document_id] = sr.sentiment_label

    # Map doc_id -> list of event_ids for deduplication.
    events_by_doc: dict[int, list[Event]] = defaultdict(list)
    for ev in events:
        for did in event_doc_map.get(ev.id, []):
            events_by_doc[did].append(ev)

    rules: list[FindingRule] = []
    if finding_filter in (None, "risk"):
        rules.extend(RISK_RULES)
    if finding_filter in (None, "opportunity"):
        rules.extend(OPPORTUNITY_RULES)

    # Deduplicate findings by (finding_type, category, event_id or "doc_group")
    buckets: dict[tuple[FindingType, str, int | None], dict[str, object]] = {}

    def _add_match(
        rule: FindingRule,
        event: Event | None,
        doc: Document | None,
        title: str,
        description: str,
    ) -> None:
        key = (rule.finding_type, rule.category, event.id if event else None)
        entry = buckets.get(key)
        if entry is None:
            entry = {
                "rule": rule,
                "event": event,
                "title": title,
                "description": description,
                "doc_ids": set(),
            }
            buckets[key] = entry
        if doc is not None:
            cast_set = entry["doc_ids"]
            assert isinstance(cast_set, set)
            cast_set.add(doc.id)

    # 1. Event-driven findings (deduplicated at canonical event level).
    for ev in events:
        ev_docs = [docs_by_id[i] for i in event_doc_map.get(ev.id, []) if i in docs_by_id]
        ev_text = f"{ev.title} {ev.description or ''}".lower()
        for rule in rules:
            type_hit = ev.event_type in rule.event_types
            pat_hit = any(re.search(p, ev_text, re.IGNORECASE) for p in rule.patterns)
            if not (type_hit or pat_hit):
                continue
            # Guard generic earnings/policy event types with polarity/pattern check.
            if (
                ev.event_type
                in (
                    "earnings_announcement",
                    "profit_loss_announcement",
                    "government_policy_change",
                )
                and not pat_hit
            ):
                continue
            if ev_docs:
                for d in ev_docs:
                    _add_match(rule, ev, d, ev.title, ev.description or ev.title)
            else:
                _add_match(rule, ev, None, ev.title, ev.description or ev.title)

    # 2. Document-driven findings (skips docs already attached to a matching event cluster).
    for doc in docs:
        text = permitted_document_text(doc)
        if not text:
            continue
        linked_events = events_by_doc.get(doc.id, [])
        for rule in rules:
            if not any(re.search(p, text, re.IGNORECASE) for p in rule.patterns):
                continue
            if linked_events:
                already_bucketed = any(
                    (rule.finding_type, rule.category, ev.id) in buckets for ev in linked_events
                )
                if already_bucketed:
                    continue
                target_ev = linked_events[0]
                _add_match(rule, target_ev, doc, target_ev.title, text[:260])
            else:
                _add_match(rule, None, doc, doc.title, text[:260])

    risks: list[FindingRecord] = []
    opportunities: list[FindingRecord] = []
    conf_order = {
        "strong_evidence": 0,
        "moderate_evidence": 1,
        "limited_evidence": 2,
        "unverified": 3,
    }

    for (ftype, category, event_id), entry in buckets.items():
        rule_obj = entry["rule"]
        assert isinstance(rule_obj, FindingRule)
        ev_obj = entry["event"]
        assert ev_obj is None or isinstance(ev_obj, Event)
        doc_id_set = entry["doc_ids"]
        assert isinstance(doc_id_set, set)

        matched_docs = [docs_by_id[i] for i in sorted(doc_id_set) if i in docs_by_id]
        ev_ids = tuple(ev_by_doc[d.id] for d in matched_docs if d.id in ev_by_doc)
        publishers = tuple(sorted({d.publisher for d in matched_docs if d.publisher}))
        non_synd_pubs = {
            d.publisher.strip().lower()
            for d in matched_docs
            if d.publisher and doc_rels.get(d.id) != "syndicated_duplicate"
        }
        syndicated_count = sum(
            1 for d in matched_docs if doc_rels.get(d.id) == "syndicated_duplicate"
        )
        has_non_meta = any(
            d.content_completeness in ("snippet_only", "permitted_full_text") for d in matched_docs
        )

        dates = [d.published_at for d in matched_docs if d.published_at is not None]
        if ev_obj is not None:
            dates.append(ev_obj.first_reported_at)
        first_obs = min(dates) if dates else None
        latest_obs = max(dates) if dates else None

        contra_list: list[str] = []
        for d in matched_docs:
            contra_list.extend(contra_by_doc.get(d.id, []))
        unique_contra = tuple(dict.fromkeys(contra_list))

        confidence, strength_note = _classify_confidence(
            independent_sources=len(non_synd_pubs),
            has_event_link=(ev_obj is not None),
            has_contradiction=bool(unique_contra),
            has_non_metadata=has_non_meta,
        )

        limits: list[str] = []
        if not matched_docs:
            limits.append("Event record has no linked source documents in the selected window.")
        if syndicated_count > 0:
            limits.append(
                f"{syndicated_count} linked report(s) flagged as possible syndicated duplicates "
                "and excluded from independent source count."
            )
        if not has_non_meta and matched_docs:
            limits.append("Supporting records are headline/metadata-only.")
        if ftype == "opportunity":
            limits.append(
                "An announcement does not guarantee commercial execution or financial upside."
            )
        limits.append("Confidence reflects evidence support, not outcome probability.")

        rec = FindingRecord(
            finding_id=stable_finding_id(ftype, company.id, category, event_id or "docs"),
            subject_label=company.canonical_name,
            company_id=company.id,
            finding_type=ftype,
            category=category,
            title=str(entry["title"])[:260],
            description=str(entry["description"])[:400],
            event_id=event_id,
            evidence_ids=ev_ids,
            supporting_sources=publishers,
            document_count=len(matched_docs),
            independent_source_count=len(non_synd_pubs),
            first_observed_at=first_obs,
            latest_observed_at=latest_obs,
            confidence=confidence,
            evidence_strength=strength_note,
            limitations=tuple(limits),
            contradictory_evidence=unique_contra,
            monitoring_indicators=rule_obj.monitoring_indicators,
        )
        if ftype == "risk":
            risks.append(rec)
        else:
            opportunities.append(rec)

    risks.sort(key=lambda r: (conf_order[r.confidence], -r.independent_source_count, r.category))
    opportunities.sort(
        key=lambda r: (conf_order[r.confidence], -r.independent_source_count, r.category)
    )

    overall_limits: list[str] = []
    if not docs and not events:
        overall_limits.append(
            f"No documents or events found for {company.canonical_name} in '{window.period_label}'."
        )

    return RiskOpportunityResult(
        company_id=company.id,
        company_name=company.canonical_name,
        period_label=window.period_label,
        risks=risks,
        opportunities=opportunities,
        references=refs,
        total_documents_examined=len(docs),
        total_events_examined=len(events),
        contradiction_notes=list(dict.fromkeys(contra_notes)),
        limitations=overall_limits,
    )
