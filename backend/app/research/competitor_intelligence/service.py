"""Evidence-grounded multi-company comparison across 13 dimensions with compatibility checks.

Never invents competitor relationships, merges incompatible currencies/periods,
or declares unsupported investment winners.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.research.common import (
    MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
    RESEARCH_DISCLAIMER,
    EvidenceReference,
    ExtractedFinancialMetric,
    TimeWindow,
)
from app.research.company_intelligence.service import (
    CompanyIntelligenceProfile,
    build_company_intelligence_profile,
)

ALL_COMPARISON_DIMENSIONS: tuple[str, ...] = (
    "company_overview",
    "recent_financial_developments",
    "available_financial_metrics",
    "revenue_trends",
    "profitability",
    "debt_and_liquidity",
    "financial_news_sentiment",
    "significant_events",
    "regulatory_developments",
    "product_and_business_developments",
    "risks",
    "opportunities",
    "evidence_coverage_and_freshness",
)

_COMPARABLE_METRICS = (
    "revenue",
    "net_income",
    "operating_income",
    "eps",
    "cash_flow",
    "debt",
    "gross_margin",
    "operating_margin",
)


@dataclass(frozen=True)
class MetricComparisonRow:
    """Single metric comparison row with explicit compatibility judgment."""

    metric_name: str
    compatible: bool
    compatibility_reason: str
    entries: list[dict[str, object]]


@dataclass(frozen=True)
class CompanyComparisonResult:
    """Structured multi-company comparison preserving provenance and missing data."""

    companies: list[dict[str, object]]
    dimensions_requested: list[str]
    period_label: str
    executive_summary: str
    metric_comparison_table: list[MetricComparisonRow]
    similarities: list[str]
    differences: list[str]
    significant_developments: dict[str, list[dict[str, object]]]
    risks_by_company: dict[str, list[dict[str, object]]]
    opportunities_by_company: dict[str, list[dict[str, object]]]
    sentiment_by_company: dict[str, dict[str, object]]
    coverage_by_company: dict[str, dict[str, object]]
    sector_candidates_note: list[dict[str, object]]
    contradictions_and_missing: list[str]
    references: list[EvidenceReference]
    limitations: list[str] = field(default_factory=list)
    market_price_note: str = MARKET_PRICE_UNAVAILABLE_DISCLAIMER
    disclaimer: str = RESEARCH_DISCLAIMER


def discover_sector_candidates(
    session: Session,
    *,
    company: Company,
    exclude_ids: set[int],
    limit: int = 5,
) -> list[dict[str, object]]:
    """Return same-sector database records without claiming they are direct competitors."""
    if not company.sector:
        return []
    rows = session.scalars(
        select(Company)
        .where(Company.sector == company.sector, Company.id.notin_(exclude_ids | {company.id}))
        .order_by(Company.canonical_name.asc())
        .limit(limit)
    ).all()
    return [
        {
            "company_id": c.id,
            "canonical_name": c.canonical_name,
            "primary_ticker": c.primary_ticker,
            "sector": c.sector,
            "industry": c.industry,
            "relationship_note": (
                "Same stored sector label only; not verified as a direct competitor."
            ),
        }
        for c in rows
    ]


def _check_metric_compatibility(
    metrics_by_company: dict[str, ExtractedFinancialMetric],
) -> tuple[bool, str]:
    items = list(metrics_by_company.values())
    if len(items) < 2:
        return False, "Metric is available for fewer than two compared companies."

    currencies = {m.currency for m in items}
    units = {m.unit for m in items}
    periods = {m.reporting_period for m in items}
    bases = {m.value_basis for m in items}

    reasons: list[str] = []
    if len(periods) > 1 or None in periods:
        reasons.append(
            f"reporting periods differ or are missing ({sorted(str(p) for p in periods)})"
        )
    if len(currencies) > 1:
        reasons.append(f"currencies differ ({sorted(str(c) for c in currencies)})")
    if len(units) > 1:
        reasons.append(f"units differ ({sorted(str(u) for u in units)})")
    if len(bases) > 1:
        reasons.append(f"value bases differ ({sorted(bases)})")

    if reasons:
        return False, "Displayed separately because " + "; ".join(reasons) + "."
    return True, "Compatible currency, unit, reporting period, and value basis."


def _build_metric_table(
    profiles: list[CompanyIntelligenceProfile],
) -> list[MetricComparisonRow]:
    rows: list[MetricComparisonRow] = []
    for metric_name in _COMPARABLE_METRICS:
        per_company: dict[str, ExtractedFinancialMetric] = {}
        entries: list[dict[str, object]] = []
        for prof in profiles:
            matches = [m for m in prof.financial_metrics if m.metric_name == metric_name]
            if not matches:
                entries.append(
                    {
                        "company_id": prof.company_id,
                        "company_name": prof.canonical_name,
                        "available": False,
                        "note": "No verified figure extracted from permitted content.",
                    }
                )
                continue
            # Prefer actual over guidance/estimate; most recent published_at first.
            basis_rank = {"actual": 0, "estimated": 1, "guidance": 2, "unspecified": 3}
            best = sorted(
                matches,
                key=lambda m: (
                    basis_rank.get(m.value_basis, 3),
                    -(m.published_at.timestamp() if m.published_at else 0.0),
                ),
            )[0]
            per_company[prof.canonical_name] = best
            entries.append(
                {
                    "company_id": prof.company_id,
                    "company_name": prof.canonical_name,
                    "available": True,
                    "display_value": best.display_value,
                    "value": best.value,
                    "currency": best.currency,
                    "unit": best.unit,
                    "reporting_period": best.reporting_period,
                    "value_basis": best.value_basis,
                    "evidence_id": best.evidence_id,
                    "source_url": best.source_url,
                    "publisher": best.publisher,
                }
            )
        if any(e["available"] for e in entries):
            compat, reason = _check_metric_compatibility(per_company)
            rows.append(
                MetricComparisonRow(
                    metric_name=metric_name,
                    compatible=compat,
                    compatibility_reason=reason,
                    entries=entries,
                )
            )
    return rows


def compare_companies(
    session: Session,
    *,
    companies: list[Company],
    window: TimeWindow,
    dimensions: list[str] | None = None,
    include_sector_candidates: bool = False,
    max_documents_per_company: int = 35,
) -> CompanyComparisonResult:
    """Compare 2+ companies across selected dimensions without unsupported rankings."""
    selected_dims = [
        d for d in (dimensions or list(ALL_COMPARISON_DIMENSIONS)) if d in ALL_COMPARISON_DIMENSIONS
    ] or list(ALL_COMPARISON_DIMENSIONS)

    profiles: list[CompanyIntelligenceProfile] = [
        build_company_intelligence_profile(
            session,
            company=comp,
            window=window,
            max_documents=max_documents_per_company,
            include_risks_opportunities=True,
        )
        for comp in companies
    ]

    # Namespace evidence references per company to prevent ev-1 collisions.
    combined_refs: list[EvidenceReference] = []
    company_ev_map: dict[int, dict[str, str]] = {}
    ref_idx = 1
    for prof in profiles:
        ev_map: dict[str, str] = {}
        for ref in prof.references:
            global_ev = f"ev-{ref_idx}"
            ref_idx += 1
            ev_map[ref.evidence_id] = global_ev
            combined_refs.append(
                EvidenceReference(
                    evidence_id=global_ev,
                    document_id=ref.document_id,
                    chunk_id=ref.chunk_id,
                    title=ref.title,
                    publisher=ref.publisher,
                    source_url=ref.source_url,
                    published_at=ref.published_at,
                    retrieved_at=ref.retrieved_at,
                    content_completeness=ref.content_completeness,
                    citation_validated=ref.citation_validated,
                )
            )
        company_ev_map[prof.company_id] = ev_map

    metric_table = _build_metric_table(profiles)

    # Remap evidence IDs inside metric comparison rows.
    remapped_table: list[MetricComparisonRow] = []
    for row in metric_table:
        new_entries: list[dict[str, object]] = []
        for entry in row.entries:
            cid = int(str(entry["company_id"]))
            cloned = dict(entry)
            if "evidence_id" in cloned and isinstance(cloned["evidence_id"], str):
                cloned["evidence_id"] = company_ev_map[cid].get(
                    cloned["evidence_id"], cloned["evidence_id"]
                )
            new_entries.append(cloned)
        remapped_table.append(
            MetricComparisonRow(
                metric_name=row.metric_name,
                compatible=row.compatible,
                compatibility_reason=row.compatibility_reason,
                entries=new_entries,
            )
        )

    similarities: list[str] = []
    differences: list[str] = []
    sectors = {p.sector for p in profiles if p.sector}
    if len(sectors) == 1 and len(profiles) >= 2:
        similarities.append(
            f"Compared companies share stored sector label '{next(iter(sectors))}' "
            "(shared sector alone does not prove direct product rivalry)."
        )
    elif len(sectors) > 1:
        differences.append(f"Compared companies span multiple sectors: {sorted(sectors)}.")

    event_types_per_company = [{e.event_type for e in p.events} for p in profiles]
    shared_event_types = (
        set.intersection(*event_types_per_company) if event_types_per_company else set()
    )
    if shared_event_types:
        similarities.append(
            f"All compared companies had events in category(ies): {sorted(shared_event_types)}."
        )

    sent_labels = {
        p.canonical_name: p.sentiment.recent_trend for p in profiles if p.sentiment.total > 0
    }
    if len(set(sent_labels.values())) > 1:
        differences.append(
            "Observed news sentiment trends differ across companies "
            f"({sent_labels}); sentiment does not indicate stock performance."
        )

    contradictions_missing: list[str] = []
    for p in profiles:
        for c_note in p.contradictions:
            contradictions_missing.append(f"{p.canonical_name}: {c_note}")
        if not p.recent_developments:
            contradictions_missing.append(
                f"{p.canonical_name}: No documents ingested within '{window.period_label}'."
            )
    for row in remapped_table:
        if not row.compatible:
            contradictions_missing.append(f"Metric '{row.metric_name}': {row.compatibility_reason}")

    sector_candidates: list[dict[str, object]] = []
    if include_sector_candidates and profiles:
        base_comp = companies[0]
        sector_candidates = discover_sector_candidates(
            session,
            company=base_comp,
            exclude_ids={c.id for c in companies},
            limit=5,
        )

    names = ", ".join(p.canonical_name for p in profiles)
    total_docs = sum(len(p.recent_developments) for p in profiles)
    exec_summary = (
        f"Evidence-grounded comparison of {names} over '{window.period_label}' "
        f"covering {total_docs} ingested document(s). "
        "No unsupported investment winner ranking is generated."
    )

    limitations = [
        "Comparison does not assert direct competitive rivalry solely from shared sector tags.",
        "Incompatible reporting periods, currencies, units, or bases are displayed separately.",
        "News sentiment reflects media tone only and is not a stock-return prediction.",
        MARKET_PRICE_UNAVAILABLE_DISCLAIMER,
    ]

    return CompanyComparisonResult(
        companies=[
            {
                "company_id": p.company_id,
                "canonical_name": p.canonical_name,
                "primary_ticker": p.primary_ticker,
                "exchange": p.exchange,
                "country_code": p.country_code,
                "sector": p.sector,
                "industry": p.industry,
                "cik": p.cik,
                "document_count": len(p.recent_developments),
                "event_count": len(p.events),
            }
            for p in profiles
        ],
        dimensions_requested=selected_dims,
        period_label=window.period_label,
        executive_summary=exec_summary,
        metric_comparison_table=remapped_table,
        similarities=similarities,
        differences=differences,
        significant_developments={
            p.canonical_name: [
                {
                    "document_id": d.document_id,
                    "evidence_id": company_ev_map[p.company_id].get(d.evidence_id, d.evidence_id),
                    "title": d.title,
                    "publisher": d.publisher,
                    "published_at": d.published_at.isoformat() if d.published_at else None,
                    "content_completeness": d.content_completeness,
                    "source_url": d.source_url,
                }
                for d in p.recent_developments[:8]
            ]
            for p in profiles
        },
        risks_by_company={
            p.canonical_name: [
                {
                    "finding_id": r.finding_id,
                    "category": r.category,
                    "title": r.title,
                    "confidence": r.confidence,
                    "evidence_ids": [
                        company_ev_map[p.company_id].get(eid, eid) for eid in r.evidence_ids
                    ],
                }
                for r in p.risks[:8]
            ]
            for p in profiles
        },
        opportunities_by_company={
            p.canonical_name: [
                {
                    "finding_id": o.finding_id,
                    "category": o.category,
                    "title": o.title,
                    "confidence": o.confidence,
                    "evidence_ids": [
                        company_ev_map[p.company_id].get(eid, eid) for eid in o.evidence_ids
                    ],
                }
                for o in p.opportunities[:8]
            ]
            for p in profiles
        },
        sentiment_by_company={
            p.canonical_name: {
                "total": p.sentiment.total,
                "positive": p.sentiment.positive,
                "negative": p.sentiment.negative,
                "neutral": p.sentiment.neutral,
                "recent_trend": p.sentiment.recent_trend,
                "disclaimer": p.sentiment.disclaimer,
            }
            for p in profiles
        },
        coverage_by_company={p.canonical_name: p.data_coverage for p in profiles},
        sector_candidates_note=sector_candidates,
        contradictions_and_missing=list(dict.fromkeys(contradictions_missing)),
        references=combined_refs,
        limitations=limitations,
    )
