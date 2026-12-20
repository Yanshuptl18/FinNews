"""Unified research orchestrator coordinating validation, resolution, planning, retrieval, and LLM.

Reuses Phase 5 RAG and Phase 6 AssistantService/QuotaManager/LLMResponseCache strictly.
Never uses local LLM inference or paid billing fallbacks.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Literal

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.llm.base import BaseLLMProvider
from app.llm.cache.response_cache import LLMResponseCache
from app.llm.models import AnswerStyle
from app.llm.quota.manager import QuotaManager
from app.llm.service import AssistantService
from app.models.company import Company
from app.models.intelligence import Event
from app.research.common import (
    RESEARCH_DISCLAIMER,
    CompanyCandidate,
    ResearchPeriod,
    resolve_company_query,
    resolve_time_window,
)
from app.research.company_intelligence.service import build_company_intelligence_profile
from app.research.competitor_intelligence.service import compare_companies
from app.research.event_analysis.service import analyze_event_impact
from app.research.macro_intelligence.service import analyze_macro_indicators
from app.research.reports.service import ReportType, build_report_payload
from app.research.risk_opportunity.service import extract_company_findings

ResearchType = Literal[
    "company_intelligence",
    "competitor_comparison",
    "event_analysis",
    "risk_analysis",
    "opportunity_analysis",
    "macro_research",
    "sector_research",
    "research_report",
]


@dataclass(frozen=True)
class ResearchPlan:
    """Transparent execution plan describing scope, sources, and LLM usage."""

    research_type: ResearchType
    objective: str
    resolved_entities: list[str]
    period_label: str
    dimensions: list[str]
    data_sources_consulted: list[str]
    evidence_retrieved: int
    missing_information: list[str]
    llm_requested: bool
    llm_used: bool
    llm_status: str


@dataclass(frozen=True)
class OrchestratedResearchResult:
    """Final typed response emitted by POST /api/v1/research/execute."""

    status: Literal[
        "completed",
        "completed_with_limitations",
        "ambiguous_company",
        "not_found",
        "insufficient_evidence",
    ]
    research_type: ResearchType
    plan: ResearchPlan
    data: dict[str, Any]
    candidates: list[dict[str, Any]] = field(default_factory=list)
    llm_synthesis: dict[str, Any] | None = None
    warnings: list[str] = field(default_factory=list)
    disclaimer: str = RESEARCH_DISCLAIMER


def _json_safe(obj: Any) -> Any:
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    return obj


def _candidate_dicts(cands: tuple[CompanyCandidate, ...]) -> list[dict[str, Any]]:
    return [asdict(c) for c in cands]


async def _run_optional_llm_synthesis(
    session: Session,
    *,
    settings: Settings,
    llm_provider: BaseLLMProvider | None,
    quota_manager: QuotaManager | None,
    response_cache: LLMResponseCache | None,
    query: str,
    answer_style: AnswerStyle,
    company_ids: list[int] | None = None,
) -> tuple[dict[str, Any] | None, bool, str]:
    """Delegate grounded synthesis strictly to Phase 6 AssistantService."""
    if llm_provider is None or quota_manager is None or response_cache is None:
        return None, False, "skipped_no_provider"

    from app.knowledge.retrieval.schemas import RetrievalFilters

    svc = AssistantService(
        settings=settings,
        llm_provider=llm_provider,
        quota_manager=quota_manager,
        response_cache=response_cache,
    )
    filters = RetrievalFilters(company_ids=tuple(company_ids or []))
    res = await svc.answer(
        session,
        query=query,
        answer_style=answer_style,
        candidate_k=20,
        evidence_limit=min(8, settings.rag_default_evidence_limit),
        explicit_filters=filters,
    )
    used = res.answer is not None and res.answer_status in (
        "grounded",
        "grounded_with_limitations",
    )
    payload: dict[str, Any] = {
        "answer_status": res.answer_status,
        "provider_name": res.provider_name,
        "model_name": res.model_name,
        "cache_hit": res.cache_hit,
        "answer": res.answer,
        "executive_summary": res.executive_summary,
        "key_findings": [f.model_dump() for f in res.key_findings],
        "citations": [c.model_dump(mode="json") for c in res.citations],
        "limitations": res.limitations,
        "warnings": res.warnings,
        "evidence_sufficiency": res.rag_result.sufficiency.status
        if res.rag_result.sufficiency
        else "insufficient",
    }
    return payload, used, res.answer_status


async def execute_research_workflow(
    session: Session,
    *,
    settings: Settings,
    research_type: ResearchType,
    query: str | None = None,
    company: str | None = None,
    company_id: int | None = None,
    companies: list[str] | None = None,
    event_id: int | None = None,
    sector: str | None = None,
    series_ids: list[str] | None = None,
    period: ResearchPeriod | None = "last_30_days",
    since: datetime | None = None,
    until: datetime | None = None,
    dimensions: list[str] | None = None,
    report_type: ReportType | None = None,
    answer_style: AnswerStyle = "detailed",
    use_llm: bool = False,
    llm_provider: BaseLLMProvider | None = None,
    quota_manager: QuotaManager | None = None,
    response_cache: LLMResponseCache | None = None,
) -> OrchestratedResearchResult:
    """Coordinate end-to-end bounded financial research workflows."""
    window = resolve_time_window(period, since=since, until=until)
    warnings: list[str] = []
    missing: list[str] = []
    sources: list[str] = []
    resolved_labels: list[str] = []
    evidence_count = 0
    synthesis_query = query or ""
    company_filter_ids: list[int] = []
    data: dict[str, Any] = {}

    if research_type in ("company_intelligence", "risk_analysis", "opportunity_analysis"):
        outcome = resolve_company_query(session, company_id=company_id, query=company or query)
        if outcome.status == "ambiguous":
            return OrchestratedResearchResult(
                status="ambiguous_company",
                research_type=research_type,
                plan=ResearchPlan(
                    research_type=research_type,
                    objective=f"Resolve company before executing {research_type}",
                    resolved_entities=[],
                    period_label=window.period_label,
                    dimensions=list(dimensions or []),
                    data_sources_consulted=["companies", "company_identifiers"],
                    evidence_retrieved=0,
                    missing_information=["disambiguated_company_id"],
                    llm_requested=use_llm,
                    llm_used=False,
                    llm_status="skipped_ambiguous_company",
                ),
                data={"message": outcome.message},
                candidates=_candidate_dicts(outcome.candidates),
                warnings=[outcome.message],
            )
        if outcome.status == "not_found" or outcome.company is None:
            return OrchestratedResearchResult(
                status="not_found",
                research_type=research_type,
                plan=ResearchPlan(
                    research_type=research_type,
                    objective=f"Resolve company for {research_type}",
                    resolved_entities=[],
                    period_label=window.period_label,
                    dimensions=list(dimensions or []),
                    data_sources_consulted=["companies", "company_identifiers"],
                    evidence_retrieved=0,
                    missing_information=["matching_company_record"],
                    llm_requested=use_llm,
                    llm_used=False,
                    llm_status="skipped_company_not_found",
                ),
                data={"message": outcome.message},
                warnings=[outcome.message],
            )
        target: Company = outcome.company
        resolved_labels.append(target.canonical_name)
        company_filter_ids = [target.id]

        if research_type == "company_intelligence":
            prof = build_company_intelligence_profile(
                session,
                company=target,
                window=window,
                max_documents=settings.research_max_documents_per_analysis,
            )
            data = _json_safe(asdict(prof))
            evidence_count = len(prof.references)
            sources = ["documents", "document_entities", "events", "sentiment_results"]
            if not prof.recent_developments:
                missing.append("company_documents_in_window")
            synthesis_query = query or (
                f"Analyze recent developments, risks, and opportunities "
                f"for {target.canonical_name}."
            )
        else:
            filt: Literal["risk", "opportunity"] = (
                "risk" if research_type == "risk_analysis" else "opportunity"
            )
            ro = extract_company_findings(
                session,
                company=target,
                window=window,
                finding_filter=filt,
                max_documents=settings.research_max_documents_per_analysis,
            )
            data = _json_safe(asdict(ro))
            evidence_count = len(ro.references)
            sources = ["documents", "events", "event_documents", "sentiment_results"]
            if evidence_count == 0:
                missing.append("supporting_documents")
            synthesis_query = (
                query or f"Summarize evidence-backed {filt}s for {target.canonical_name}."
            )

    elif research_type == "competitor_comparison":
        tokens = [t.strip() for t in (companies or []) if t and t.strip()]
        if len(tokens) < 2:
            raise ValueError("Provide at least 2 companies for competitor_comparison.")
        if len(tokens) > settings.research_max_compare_companies:
            raise ValueError(
                f"Maximum {settings.research_max_compare_companies} companies "
                "allowed per comparison."
            )
        resolved_comps: list[Company] = []
        for tok in tokens:
            out = resolve_company_query(session, query=tok)
            if out.status == "ambiguous":
                return OrchestratedResearchResult(
                    status="ambiguous_company",
                    research_type=research_type,
                    plan=ResearchPlan(
                        research_type=research_type,
                        objective="Disambiguate comparison companies",
                        resolved_entities=[c.canonical_name for c in resolved_comps],
                        period_label=window.period_label,
                        dimensions=list(dimensions or []),
                        data_sources_consulted=["companies", "company_identifiers"],
                        evidence_retrieved=0,
                        missing_information=[f"disambiguate:{tok}"],
                        llm_requested=use_llm,
                        llm_used=False,
                        llm_status="skipped_ambiguous_company",
                    ),
                    data={"message": out.message, "unresolved_token": tok},
                    candidates=_candidate_dicts(out.candidates),
                    warnings=[out.message],
                )
            if out.status == "not_found" or out.company is None:
                return OrchestratedResearchResult(
                    status="not_found",
                    research_type=research_type,
                    plan=ResearchPlan(
                        research_type=research_type,
                        objective="Resolve comparison companies",
                        resolved_entities=[c.canonical_name for c in resolved_comps],
                        period_label=window.period_label,
                        dimensions=list(dimensions or []),
                        data_sources_consulted=["companies", "company_identifiers"],
                        evidence_retrieved=0,
                        missing_information=[f"company_not_found:{tok}"],
                        llm_requested=use_llm,
                        llm_used=False,
                        llm_status="skipped_company_not_found",
                    ),
                    data={"message": out.message, "unresolved_token": tok},
                    warnings=[out.message],
                )
            if all(c.id != out.company.id for c in resolved_comps):
                resolved_comps.append(out.company)
        if len(resolved_comps) < 2:
            raise ValueError("At least 2 distinct companies are required for comparison.")
        comp_res = compare_companies(
            session,
            companies=resolved_comps,
            window=window,
            dimensions=dimensions,
        )
        data = _json_safe(asdict(comp_res))
        resolved_labels = [c.canonical_name for c in resolved_comps]
        company_filter_ids = [c.id for c in resolved_comps]
        evidence_count = len(comp_res.references)
        sources = ["companies", "documents", "events", "sentiment_results"]
        synthesis_query = query or (
            f"Compare {' and '.join(resolved_labels)} across recent developments, "
            "metrics, and risks."
        )

    elif research_type == "event_analysis":
        if event_id is None:
            raise ValueError("event_id is required for event_analysis.")
        ev_row = session.get(Event, event_id)
        if ev_row is None:
            return OrchestratedResearchResult(
                status="not_found",
                research_type=research_type,
                plan=ResearchPlan(
                    research_type=research_type,
                    objective=f"Analyze event {event_id}",
                    resolved_entities=[],
                    period_label=window.period_label,
                    dimensions=list(dimensions or []),
                    data_sources_consulted=["events"],
                    evidence_retrieved=0,
                    missing_information=[f"event_id:{event_id}"],
                    llm_requested=use_llm,
                    llm_used=False,
                    llm_status="skipped_event_not_found",
                ),
                data={"message": f"Event {event_id} not found."},
                warnings=[f"Event {event_id} not found."],
            )
        ev_res = analyze_event_impact(session, event=ev_row)
        data = _json_safe(asdict(ev_res))
        resolved_labels = [ev_row.title[:100]]
        evidence_count = len(ev_res.references)
        sources = ["events", "event_documents", "documents", "sentiment_results"]
        if ev_row.primary_company_id is not None:
            company_filter_ids = [ev_row.primary_company_id]
        synthesis_query = query or f"Analyze the financial event: {ev_row.title}"

    elif research_type == "macro_research":
        s_date: date | None = window.since.date() if window.since else None
        u_date: date | None = window.until.date() if window.until else None
        macro = analyze_macro_indicators(
            session,
            series_ids=series_ids,
            since=s_date,
            until=u_date,
            research_question=query,
            sector_context=sector,
        )
        data = _json_safe(asdict(macro))
        resolved_labels = [i.series_code for i in macro.indicators]
        evidence_count = sum(i.observation_count for i in macro.indicators)
        sources = ["economic_series", "economic_observations"]
        if macro.not_found_series_ids:
            missing.extend(f"series_not_found:{s}" for s in macro.not_found_series_ids)
        synthesis_query = (
            query or "Analyze current macroeconomic indicators and inflation/interest-rate trends."
        )

    elif research_type == "sector_research":
        if not sector or not sector.strip():
            raise ValueError("sector is required for sector_research.")
        sec_payload = build_report_payload(
            session,
            report_type="sector_intelligence",
            window=window,
            sector=sector.strip(),
            max_documents=settings.research_max_documents_per_analysis,
        )
        sec_payload.pop("_meta", None)
        data = sec_payload
        resolved_labels = [sector.strip()]
        evidence_count = len(sec_payload.get("references", []))
        sources = ["companies", "documents", "events"]
        synthesis_query = (
            query or f"Summarize recent developments affecting the {sector.strip()} sector."
        )

    elif research_type == "research_report":
        rtype: ReportType = report_type or "company_intelligence"
        target_comp: Company | None = None
        if rtype in ("company_intelligence", "company_financial_news", "risk_and_opportunity"):
            out = resolve_company_query(session, company_id=company_id, query=company or query)
            if out.status != "resolved" or out.company is None:
                return OrchestratedResearchResult(
                    status="ambiguous_company" if out.status == "ambiguous" else "not_found",
                    research_type=research_type,
                    plan=ResearchPlan(
                        research_type=research_type,
                        objective=f"Generate {rtype} report",
                        resolved_entities=[],
                        period_label=window.period_label,
                        dimensions=list(dimensions or []),
                        data_sources_consulted=["companies", "company_identifiers"],
                        evidence_retrieved=0,
                        missing_information=["resolved_company"],
                        llm_requested=use_llm,
                        llm_used=False,
                        llm_status="skipped_company_unresolved",
                    ),
                    data={"message": out.message},
                    candidates=_candidate_dicts(out.candidates),
                    warnings=[out.message],
                )
            target_comp = out.company
            resolved_labels = [target_comp.canonical_name]
            company_filter_ids = [target_comp.id]
        ev_obj = session.get(Event, event_id) if event_id is not None else None
        payload = build_report_payload(
            session,
            report_type=rtype,
            window=window,
            company=target_comp,
            event=ev_obj,
            sector=sector,
            series_ids=series_ids,
            research_question=query,
            max_documents=settings.research_max_documents_per_analysis,
        )
        payload.pop("_meta", None)
        data = payload
        evidence_count = len(payload.get("references", []))
        sources = ["research_engine", "documents", "events", "economic_observations"]
        synthesis_query = query or str(payload["cover"]["title"])

    else:
        raise ValueError(f"Unsupported research_type: {research_type}")

    # Optional grounded cloud-LLM synthesis strictly via Phase 6 AssistantService.
    llm_synthesis: dict[str, Any] | None = None
    llm_used = False
    llm_status = "disabled"
    if use_llm and synthesis_query:
        if evidence_count == 0:
            llm_status = "skipped_insufficient_evidence"
            warnings.append(
                "LLM synthesis skipped because no supporting evidence was found in storage."
            )
        else:
            llm_synthesis, llm_used, llm_status = await _run_optional_llm_synthesis(
                session,
                settings=settings,
                llm_provider=llm_provider,
                quota_manager=quota_manager,
                response_cache=response_cache,
                query=synthesis_query,
                answer_style=answer_style,
                company_ids=company_filter_ids,
            )
            if not llm_used and llm_status not in ("disabled",):
                warnings.append(
                    f"LLM synthesis unavailable ({llm_status}); returned structured evidence."
                )

    plan = ResearchPlan(
        research_type=research_type,
        objective=synthesis_query or f"Execute {research_type}",
        resolved_entities=resolved_labels,
        period_label=window.period_label,
        dimensions=list(dimensions or []),
        data_sources_consulted=sources,
        evidence_retrieved=evidence_count,
        missing_information=missing,
        llm_requested=use_llm,
        llm_used=llm_used,
        llm_status=llm_status,
    )

    final_status: Literal[
        "completed",
        "completed_with_limitations",
        "insufficient_evidence",
    ]
    if evidence_count == 0:
        final_status = "insufficient_evidence"
    elif warnings or missing:
        final_status = "completed_with_limitations"
    else:
        final_status = "completed"

    return OrchestratedResearchResult(
        status=final_status,
        research_type=research_type,
        plan=plan,
        data=data,
        llm_synthesis=llm_synthesis,
        warnings=warnings,
    )
