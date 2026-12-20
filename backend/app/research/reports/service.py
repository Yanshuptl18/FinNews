"""Generates and persists structured JSON FinNews research reports across 7 report types.

All references originate strictly from server-side DB records; raw article bodies and
personal data are never duplicated into the research_reports table.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.document import Document
from app.models.intelligence import DocumentEntity, Event
from app.models.research import ResearchReport
from app.research.common import (
    MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
    RESEARCH_DISCLAIMER,
    EvidenceReference,
    TimeWindow,
    build_doc_evidence_references,
)
from app.research.company_intelligence.service import build_company_intelligence_profile
from app.research.competitor_intelligence.service import compare_companies
from app.research.event_analysis.service import analyze_event_impact
from app.research.macro_intelligence.service import analyze_macro_indicators
from app.research.risk_opportunity.service import extract_company_findings

ReportType = Literal[
    "company_intelligence",
    "company_financial_news",
    "competitor_comparison",
    "financial_event_analysis",
    "risk_and_opportunity",
    "macroeconomic_intelligence",
    "sector_intelligence",
]


def _serialize_refs(refs: list[EvidenceReference]) -> list[dict[str, Any]]:
    return [
        {
            "evidence_id": r.evidence_id,
            "document_id": r.document_id,
            "chunk_id": r.chunk_id,
            "title": r.title,
            "publisher": r.publisher,
            "source_url": r.source_url,
            "published_at": r.published_at.isoformat() if r.published_at else None,
            "retrieved_at": r.retrieved_at.isoformat(),
            "content_completeness": r.content_completeness,
            "citation_validated": r.citation_validated,
        }
        for r in refs
    ]


def _iso_clean(obj: Any) -> Any:
    """Convert dataclasses/datetimes/tuples into compact JSON-safe structures."""
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): _iso_clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_iso_clean(v) for v in obj]
    return obj


def _build_sector_payload(
    session: Session,
    *,
    sector: str,
    window: TimeWindow,
    max_documents: int,
) -> tuple[
    str,
    str,
    list[str],
    dict[str, Any],
    list[EvidenceReference],
    dict[str, Any],
    list[str],
    int | None,
]:
    companies = list(
        session.scalars(
            select(Company)
            .where(Company.sector.ilike(sector.strip()))
            .order_by(Company.canonical_name.asc())
            .limit(15)
        ).all()
    )
    company_ids = [c.id for c in companies]
    docs: list[Document] = []
    events: list[Event] = []
    if company_ids:
        doc_filters: list[Any] = [
            DocumentEntity.company_id.in_(company_ids),
            DocumentEntity.resolution_status == "resolved",
        ]
        if window.since is not None:
            doc_filters.append(Document.published_at >= window.since)
        if window.until is not None:
            doc_filters.append(Document.published_at <= window.until)
        rows = session.scalars(
            select(Document)
            .join(DocumentEntity, DocumentEntity.document_id == Document.id)
            .where(*doc_filters)
            .order_by(desc(Document.published_at), desc(Document.id))
            .limit(max_documents)
        ).all()
        seen_docs: set[int] = set()
        for d in rows:
            if d.id not in seen_docs:
                docs.append(d)
                seen_docs.add(d.id)

        ev_filters: list[Any] = [Event.primary_company_id.in_(company_ids)]
        if window.since is not None:
            ev_filters.append(Event.first_reported_at >= window.since)
        if window.until is not None:
            ev_filters.append(Event.first_reported_at <= window.until)
        events = list(
            session.scalars(
                select(Event)
                .where(*ev_filters)
                .order_by(desc(Event.importance_score), desc(Event.last_updated_at))
                .limit(25)
            ).all()
        )

    refs, ev_by_doc, validated_chunks = build_doc_evidence_references(session, docs)
    publishers = sorted({d.publisher for d in docs if d.publisher})
    pub_dates = [d.published_at for d in docs if d.published_at is not None]

    exec_summary = (
        f"Sector intelligence report for '{sector}' covering {len(companies)} stored company "
        f"record(s), {len(docs)} ingested document(s), and {len(events)} clustered event(s) "
        f"over '{window.period_label}'."
    )
    key_findings = [f"{len(companies)} canonical company record(s) carry sector label '{sector}'."]
    for ev in events[:5]:
        key_findings.append(f"[{ev.event_type}] {ev.title}")

    detailed = {
        "sector": sector,
        "companies": [
            {
                "company_id": c.id,
                "canonical_name": c.canonical_name,
                "primary_ticker": c.primary_ticker,
                "industry": c.industry,
            }
            for c in companies
        ],
        "events": [
            {
                "event_id": e.id,
                "event_type": e.event_type,
                "title": e.title,
                "event_date": e.event_date.isoformat() if e.event_date else None,
                "importance_score": e.importance_score,
            }
            for e in events
        ],
        "recent_documents": [
            {
                "document_id": d.id,
                "evidence_id": ev_by_doc[d.id],
                "title": d.title,
                "publisher": d.publisher,
                "published_at": d.published_at.isoformat() if d.published_at else None,
            }
            for d in docs[:15]
        ],
    }
    coverage = {
        "documents_examined": len(docs),
        "evidence_items_used": len(refs),
        "distinct_publishers": len(publishers),
        "chunk_validated_citations": validated_chunks,
        "earliest_published_at": min(pub_dates).isoformat() if pub_dates else None,
        "latest_published_at": max(pub_dates).isoformat() if pub_dates else None,
        "period_label": window.period_label,
    }
    limitations = [
        "Sector grouping relies strictly on stored company sector tags and may be incomplete.",
        MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
    ]
    if not companies:
        limitations.append(f"No companies in FinNews database matched sector '{sector}'.")
    return exec_summary, sector, key_findings, detailed, refs, coverage, limitations, None


def build_report_payload(
    session: Session,
    *,
    report_type: ReportType,
    window: TimeWindow,
    company: Company | None = None,
    compare_companies_list: list[Company] | None = None,
    event: Event | None = None,
    sector: str | None = None,
    series_ids: list[str] | None = None,
    research_question: str | None = None,
    llm_synthesis: dict[str, Any] | None = None,
    max_documents: int = 40,
) -> dict[str, Any]:
    """Build a complete structured JSON report for any of the 7 FinNews report types."""
    now = datetime.now(UTC)
    report_uid = f"rep-{uuid.uuid4().hex[:16]}"
    title = ""
    subject_label = ""
    exec_summary = ""
    key_findings: list[dict[str, Any]] = []
    detailed: dict[str, Any] = {}
    historical_context: list[str] = []
    contradictions: list[str] = []
    limitations: list[str] = []
    refs: list[EvidenceReference] = []
    coverage: dict[str, Any] = {}
    primary_company_id: int | None = None
    event_id_val: int | None = None
    sector_val: str | None = None

    if report_type == "company_intelligence":
        if company is None:
            raise ValueError("company is required for company_intelligence reports.")
        prof = build_company_intelligence_profile(
            session, company=company, window=window, max_documents=max_documents
        )
        primary_company_id = company.id
        subject_label = company.canonical_name
        title = f"Company Intelligence Report — {company.canonical_name}"
        exec_summary = (
            f"Company intelligence profile for {company.canonical_name} "
            f"({company.primary_ticker or 'no ticker'}) over '{window.period_label}': "
            f"{len(prof.recent_developments)} document(s), {len(prof.events)} event(s), "
            f"{len(prof.risks)} risk finding(s), and {len(prof.opportunities)} "
            "opportunity finding(s)."
        )
        for dev in prof.recent_developments[:5]:
            key_findings.append(
                {
                    "text": dev.title,
                    "type": "publisher_reported_claim",
                    "evidence_ids": [dev.evidence_id],
                }
            )
        for r in prof.risks[:3]:
            key_findings.append(
                {
                    "text": f"Risk ({r.category}): {r.title}",
                    "type": "evidence_finding",
                    "evidence_ids": list(r.evidence_ids),
                }
            )
        for o in prof.opportunities[:3]:
            key_findings.append(
                {
                    "text": f"Opportunity ({o.category}): {o.title}",
                    "type": "evidence_finding",
                    "evidence_ids": list(o.evidence_ids),
                }
            )
        detailed = _iso_clean(asdict(prof))
        detailed.pop("references", None)
        historical_context = [
            f"Ingested coverage spans {prof.data_coverage.get('earliest_published_at') or 'N/A'} "
            f"to {prof.data_coverage.get('latest_published_at') or 'N/A'}."
        ]
        contradictions = list(prof.contradictions)
        limitations = list(prof.limitations)
        refs = prof.references
        coverage = dict(prof.data_coverage)

    elif report_type == "company_financial_news":
        if company is None:
            raise ValueError("company is required for company_financial_news reports.")
        prof = build_company_intelligence_profile(
            session,
            company=company,
            window=window,
            max_documents=max_documents,
            include_risks_opportunities=False,
        )
        primary_company_id = company.id
        subject_label = company.canonical_name
        title = f"Company Financial News Report — {company.canonical_name}"
        exec_summary = (
            f"Financial news digest for {company.canonical_name} over '{window.period_label}': "
            f"{len(prof.recent_developments)} article(s)/filing(s) from "
            f"{prof.data_coverage.get('distinct_publishers', 0)} distinct publisher(s)."
        )
        for dev in prof.recent_developments[:10]:
            key_findings.append(
                {
                    "text": f"{dev.publisher}: {dev.title}",
                    "type": "publisher_reported_claim",
                    "evidence_ids": [dev.evidence_id],
                }
            )
        detailed = {
            "company": {
                "company_id": prof.company_id,
                "canonical_name": prof.canonical_name,
                "primary_ticker": prof.primary_ticker,
            },
            "developments": _iso_clean([asdict(d) for d in prof.recent_developments]),
            "sentiment": _iso_clean(asdict(prof.sentiment)),
        }
        historical_context = [
            f"Timeline covers {len(prof.sentiment.timeline)} active sentiment day(s)."
        ]
        contradictions = list(prof.contradictions)
        limitations = list(prof.limitations)
        refs = prof.references
        coverage = dict(prof.data_coverage)

    elif report_type == "competitor_comparison":
        if not compare_companies_list or len(compare_companies_list) < 2:
            raise ValueError("At least 2 companies are required for competitor_comparison reports.")
        comp = compare_companies(
            session,
            companies=compare_companies_list,
            window=window,
            max_documents_per_company=max(10, max_documents // len(compare_companies_list)),
        )
        primary_company_id = compare_companies_list[0].id
        subject_label = " vs ".join(c.canonical_name for c in compare_companies_list)
        title = f"Competitor Comparison Report — {subject_label}"
        exec_summary = comp.executive_summary
        for s in comp.similarities:
            key_findings.append({"text": s, "type": "observed_comparison", "evidence_ids": []})
        for d in comp.differences:
            key_findings.append({"text": d, "type": "observed_comparison", "evidence_ids": []})
        detailed = _iso_clean(asdict(comp))
        detailed.pop("references", None)
        contradictions = list(comp.contradictions_and_missing)
        limitations = list(comp.limitations)
        refs = comp.references
        coverage = {
            "companies_compared": len(compare_companies_list),
            "documents_examined": sum(int(str(c.get("document_count", 0))) for c in comp.companies),
            "evidence_items_used": len(refs),
            "distinct_publishers": len({r.publisher for r in refs if r.publisher}),
            "period_label": window.period_label,
        }

    elif report_type == "financial_event_analysis":
        if event is None:
            raise ValueError("event is required for financial_event_analysis reports.")
        ev_res = analyze_event_impact(session, event=event)
        primary_company_id = event.primary_company_id
        event_id_val = event.id
        subject_label = ev_res.event_title[:255]
        title = f"Financial Event Analysis Report — {ev_res.event_title[:160]}"
        exec_summary = (
            f"Event '{ev_res.event_title}' ({ev_res.event_category}) assessed as "
            f"'{ev_res.qualitative_impact}' across {ev_res.document_count} document(s) "
            f"and {ev_res.distinct_publishers} distinct publisher(s)."
        )
        for k, v in ev_res.analytical_breakdown.items():
            key_findings.append(
                {
                    "text": f"{k.replace('_', ' ').title()}: {v}",
                    "type": "event_analysis",
                    "evidence_ids": [r.evidence_id for r in ev_res.references[:3]],
                }
            )
        detailed = _iso_clean(asdict(ev_res))
        detailed.pop("references", None)
        historical_context = [
            f"Event date: {ev_res.event_date.isoformat() if ev_res.event_date else 'unknown'}; "
            f"first detected: {ev_res.first_detected_at.isoformat()}."
        ]
        contradictions = [str(c.get("explanation", "")) for c in ev_res.contradictions]
        limitations = list(ev_res.limitations)
        refs = ev_res.references
        coverage = {
            "documents_examined": ev_res.document_count,
            "evidence_items_used": len(refs),
            "distinct_publishers": ev_res.distinct_publishers,
            "independent_source_estimate": ev_res.independent_source_estimate,
            "syndicated_count": ev_res.syndicated_count,
            "corroboration_label": ev_res.corroboration_label,
        }

    elif report_type == "risk_and_opportunity":
        if company is None:
            raise ValueError("company is required for risk_and_opportunity reports.")
        ro = extract_company_findings(
            session, company=company, window=window, max_documents=max_documents
        )
        primary_company_id = company.id
        subject_label = company.canonical_name
        title = f"Risk and Opportunity Report — {company.canonical_name}"
        exec_summary = (
            f"Identified {len(ro.risks)} risk finding(s) and {len(ro.opportunities)} "
            f"opportunity finding(s) for {company.canonical_name} from "
            f"{ro.total_documents_examined} document(s) and "
            f"{ro.total_events_examined} clustered event(s)."
        )
        for r in ro.risks:
            key_findings.append(
                {
                    "text": f"Risk [{r.confidence}] ({r.category}): {r.title}",
                    "type": "risk_finding",
                    "evidence_ids": list(r.evidence_ids),
                }
            )
        for o in ro.opportunities:
            key_findings.append(
                {
                    "text": f"Opportunity [{o.confidence}] ({o.category}): {o.title}",
                    "type": "opportunity_finding",
                    "evidence_ids": list(o.evidence_ids),
                }
            )
        detailed = _iso_clean(asdict(ro))
        detailed.pop("references", None)
        contradictions = list(ro.contradiction_notes)
        limitations = list(ro.limitations)
        refs = ro.references
        coverage = {
            "documents_examined": ro.total_documents_examined,
            "events_examined": ro.total_events_examined,
            "evidence_items_used": len(refs),
            "distinct_publishers": len({r.publisher for r in refs if r.publisher}),
            "period_label": window.period_label,
        }

    elif report_type == "macroeconomic_intelligence":
        since_date = window.since.date() if window.since else None
        until_date = window.until.date() if window.until else None
        macro = analyze_macro_indicators(
            session,
            series_ids=series_ids,
            since=since_date,
            until=until_date,
            research_question=research_question,
            sector_context=sector,
        )
        subject_label = sector or (", ".join(series_ids[:3]) if series_ids else "Global Macro")
        title = f"Macroeconomic Intelligence Report — {subject_label}"
        exec_summary = (
            f"Macroeconomic analysis covering {len(macro.indicators)} indicator series "
            f"with no interpolation of missing observations."
        )
        for macro_dev in macro.observed_developments:
            key_findings.append(
                {"text": macro_dev, "type": "verified_economic_observation", "evidence_ids": []}
            )
        detailed = _iso_clean(asdict(macro))
        historical_context = [
            f"{ind.series_code}: {ind.earliest_date} to {ind.latest_date} "
            f"({ind.observation_count} obs, {ind.missing_observation_count} null)."
            for ind in macro.indicators
        ]
        contradictions = list(macro.contradictory_signals)
        limitations = list(macro.limitations)
        coverage = {
            "series_analyzed": len(macro.indicators),
            "series_not_found": macro.not_found_series_ids,
            "total_observations": sum(i.observation_count for i in macro.indicators),
            "missing_observations": sum(i.missing_observation_count for i in macro.indicators),
            "distinct_sources": len({i.source_name for i in macro.indicators}),
        }

    elif report_type == "sector_intelligence":
        if not sector or not sector.strip():
            raise ValueError("sector is required for sector_intelligence reports.")
        sector_val = sector.strip()
        (
            exec_summary,
            subject_label,
            sector_findings,
            detailed,
            refs,
            coverage,
            limitations,
            _,
        ) = _build_sector_payload(
            session, sector=sector_val, window=window, max_documents=max_documents
        )
        title = f"Sector Intelligence Report — {sector_val}"
        key_findings = [
            {"text": txt, "type": "sector_finding", "evidence_ids": []} for txt in sector_findings
        ]

    else:
        raise ValueError(f"Unsupported report_type: {report_type}")

    has_data = bool(refs) or bool(detailed.get("indicators")) or bool(detailed.get("companies"))
    report_status: str
    if not has_data:
        report_status = "insufficient_evidence"
    elif limitations or contradictions:
        report_status = "completed_with_limitations"
    else:
        report_status = "completed"

    conclusion = (
        "Findings above summarize only evidence retrieved from FinNews storage. "
        "Uncertainties, missing data, and contradictory reports are retained transparently. "
        "No future stock-price outcome or investment recommendation is stated."
    )

    llm_used = bool(llm_synthesis and llm_synthesis.get("answer"))
    model_name = str(llm_synthesis.get("model_name")) if (llm_used and llm_synthesis) else None

    payload: dict[str, Any] = {
        "cover": {
            "brand": "FinNews",
            "report_uid": report_uid,
            "title": title,
            "report_type": report_type,
            "generated_at": now.isoformat(),
            "subject_label": subject_label,
            "analysis_period": window.period_label,
            "period_start": window.since.date().isoformat() if window.since else None,
            "period_end": window.until.date().isoformat() if window.until else None,
            "status": report_status,
        },
        "executive_summary": exec_summary,
        "key_findings": key_findings,
        "detailed_analysis": detailed,
        "historical_context": historical_context,
        "contradictions_and_uncertainty": contradictions,
        "data_coverage": coverage,
        "limitations": limitations,
        "llm_synthesis": llm_synthesis if llm_used else None,
        "conclusion": conclusion,
        "references": _serialize_refs(refs),
        "disclaimer": RESEARCH_DISCLAIMER,
        "_meta": {
            "primary_company_id": primary_company_id,
            "event_id": event_id_val,
            "sector": sector_val,
            "llm_used": llm_used,
            "model_name": model_name,
            "source_count": int(
                str(coverage.get("distinct_publishers") or coverage.get("distinct_sources") or 0)
            ),
            "citation_count": len(refs),
            "evidence_count": int(
                str(
                    coverage.get("evidence_items_used")
                    or coverage.get("total_observations")
                    or len(refs)
                )
            ),
        },
    }
    return payload


def persist_report(
    session: Session,
    *,
    payload: dict[str, Any],
    max_report_bytes: int = 256_000,
    max_reports_stored: int = 500,
) -> ResearchReport:
    """Persist a structured JSON report while enforcing size and retention bounds."""
    meta = dict(payload.pop("_meta", {}))
    cover = payload["cover"]

    serialized = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    if len(serialized) > max_report_bytes:
        raise ValueError(
            f"Report payload ({len(serialized)} bytes) exceeds max limit "
            f"({max_report_bytes} bytes)."
        )

    # Enforce storage retention cap by removing oldest reports if exceeded.
    current_count = session.scalar(select(func.count(ResearchReport.id))) or 0
    if current_count >= max_reports_stored:
        overflow = (current_count - max_reports_stored) + 1
        oldest_ids = list(
            session.scalars(
                select(ResearchReport.id)
                .order_by(ResearchReport.generated_at.asc(), ResearchReport.id.asc())
                .limit(overflow)
            ).all()
        )
        for oid in oldest_ids:
            old_row = session.get(ResearchReport, oid)
            if old_row is not None:
                session.delete(old_row)

    p_start = (
        datetime.fromisoformat(str(cover["period_start"])).date()
        if cover.get("period_start")
        else None
    )
    p_end = (
        datetime.fromisoformat(str(cover["period_end"])).date() if cover.get("period_end") else None
    )

    row = ResearchReport(
        report_uid=str(cover["report_uid"]),
        report_type=str(cover["report_type"]),
        title=str(cover["title"])[:400],
        subject_label=str(cover["subject_label"])[:255],
        primary_company_id=meta.get("primary_company_id"),
        event_id=meta.get("event_id"),
        sector=meta.get("sector"),
        period_label=str(cover.get("analysis_period") or ""),
        period_start=p_start,
        period_end=p_end,
        status=str(cover["status"]),
        evidence_count=int(meta.get("evidence_count", 0)),
        citation_count=int(meta.get("citation_count", 0)),
        source_count=int(meta.get("source_count", 0)),
        llm_used=1 if meta.get("llm_used") else 0,
        model_name=meta.get("model_name"),
        executive_summary=str(payload.get("executive_summary", ""))[:2000],
        payload=payload,
        size_bytes=len(serialized),
        generated_at=datetime.fromisoformat(str(cover["generated_at"])),
    )
    session.add(row)
    session.commit()
    session.refresh(row)
    return row


def list_persisted_reports(
    session: Session,
    *,
    report_type: str | None = None,
    company_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[ResearchReport], int]:
    """Return paginated list of persisted reports (metadata only)."""
    filters = []
    if report_type:
        filters.append(ResearchReport.report_type == report_type.strip().lower())
    if company_id is not None:
        filters.append(ResearchReport.primary_company_id == company_id)

    total = session.scalar(select(func.count(ResearchReport.id)).where(*filters)) or 0
    rows = list(
        session.scalars(
            select(ResearchReport)
            .where(*filters)
            .order_by(desc(ResearchReport.generated_at), desc(ResearchReport.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return rows, total


def get_persisted_report(session: Session, report_id: str) -> ResearchReport | None:
    """Lookup report by numeric id or report_uid string."""
    if report_id.isdigit():
        found = session.get(ResearchReport, int(report_id))
        if found is not None:
            return found
    return session.scalars(
        select(ResearchReport).where(ResearchReport.report_uid == report_id.strip())
    ).first()
