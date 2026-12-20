"""Public FastAPI routes for Phase 7 Advanced Financial Research Engine."""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.routes.assistant import get_quota_manager, get_response_cache
from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, extract_client_ip
from app.db.session import get_db
from app.llm.cache.response_cache import LLMResponseCache
from app.llm.factory import build_llm_provider
from app.llm.quota.manager import QuotaManager
from app.models.company import Company
from app.models.document import Document
from app.models.intelligence import Event, EventDocument
from app.models.research import ResearchReport
from app.research.common import (
    ResearchPeriod,
    resolve_company_query,
    resolve_time_window,
)
from app.research.company_intelligence.service import build_company_intelligence_profile
from app.research.competitor_intelligence.service import compare_companies
from app.research.event_analysis.service import analyze_event_impact
from app.research.macro_intelligence.service import analyze_macro_indicators
from app.research.orchestrator.service import (
    _run_optional_llm_synthesis,
    execute_research_workflow,
)
from app.research.reports.service import (
    build_report_payload,
    get_persisted_report,
    list_persisted_reports,
    persist_report,
)
from app.research.risk_opportunity.service import extract_company_findings
from app.schemas.ingestion import PaginatedResponse
from app.schemas.intelligence import EventDetail, EventDocumentRead, EventRead
from app.schemas.research import (
    CompanyCompareRequest,
    EventAnalyzeRequest,
    FindingsExtractRequest,
    MacroAnalyzeRequest,
    ReportDetailRead,
    ReportGenerateRequest,
    ReportSummaryRead,
    ResearchExecuteRequest,
    ResearchExecuteResponse,
)

router = APIRouter(prefix="/research", tags=["Financial Research Engine"])

_research_limiters: dict[int, SlidingWindowLimiter] = {}


def _enforce_research_rate_limit(request: Request, settings: Settings) -> None:
    if not settings.rate_limit_enabled:
        return
    limit = settings.research_rate_limit_per_minute
    limiter = _research_limiters.get(limit)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=limit, window_seconds=60)
        _research_limiters[limit] = limiter
    client_ip = extract_client_ip(request, settings.trusted_proxy_count)
    allowed, retry_after = limiter.allow(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Research API rate limit exceeded. Retry after {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


def _json_safe(obj: Any) -> Any:
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    return obj


def _get_company_or_404(db: Session, company_id: int) -> Company:
    comp = db.get(Company, company_id)
    if comp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company {company_id} not found.",
        )
    return comp


def _get_event_or_404(db: Session, event_id: int) -> Event:
    ev = db.get(Event, event_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} not found.",
        )
    return ev


def _report_summary(row: ResearchReport) -> ReportSummaryRead:
    return ReportSummaryRead(
        id=row.id,
        report_uid=row.report_uid,
        report_type=row.report_type,
        title=row.title,
        subject_label=row.subject_label,
        primary_company_id=row.primary_company_id,
        event_id=row.event_id,
        sector=row.sector,
        period_label=row.period_label,
        status=row.status,
        evidence_count=row.evidence_count,
        citation_count=row.citation_count,
        source_count=row.source_count,
        llm_used=bool(row.llm_used),
        model_name=row.model_name,
        executive_summary=row.executive_summary,
        size_bytes=row.size_bytes,
        generated_at=row.generated_at,
    )


# ---------------------------------------------------------------------------
# Module A: Company Intelligence Profile
# ---------------------------------------------------------------------------


@router.get(
    "/companies/{company_id}/profile",
    summary="Build an evidence-grounded company intelligence profile",
)
def company_intelligence_profile(
    company_id: int,
    request: Request,
    period: ResearchPeriod = Query(default="last_30_days"),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Return overview, developments, metrics, sentiment, events, risks, and opportunities."""
    _enforce_research_rate_limit(request, settings)
    company = _get_company_or_404(db, company_id)
    try:
        window = resolve_time_window(period, since=since, until=until)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    profile = build_company_intelligence_profile(
        db,
        company=company,
        window=window,
        max_documents=settings.research_max_documents_per_analysis,
    )
    return _json_safe(asdict(profile))  # type: ignore[no-any-return]


# ---------------------------------------------------------------------------
# Module B: Competitor Intelligence & Comparison
# ---------------------------------------------------------------------------


@router.post(
    "/companies/compare",
    summary="Compare multiple companies with strict metric compatibility checks",
)
async def compare_companies_endpoint(
    payload: CompanyCompareRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    quota_manager: QuotaManager = Depends(get_quota_manager),
    cache: LLMResponseCache = Depends(get_response_cache),
) -> dict[str, Any]:
    """Compare 2 to N companies without unsupported winner rankings."""
    _enforce_research_rate_limit(request, settings)
    if len(payload.companies) > settings.research_max_compare_companies:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Maximum {settings.research_max_compare_companies} companies allowed.",
        )
    try:
        window = resolve_time_window(payload.period, since=payload.since, until=payload.until)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    resolved: list[Company] = []
    for token in payload.companies:
        out = resolve_company_query(db, query=token)
        if out.status == "ambiguous":
            return {
                "status": "ambiguous_company",
                "unresolved_token": token,
                "message": out.message,
                "candidates": [asdict(c) for c in out.candidates],
            }
        if out.status == "not_found" or out.company is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Company '{token}' not found.",
            )
        if all(c.id != out.company.id for c in resolved):
            resolved.append(out.company)

    if len(resolved) < 2:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Provide at least 2 distinct companies to compare.",
        )

    result = compare_companies(
        db,
        companies=resolved,
        window=window,
        dimensions=payload.dimensions or None,
        include_sector_candidates=payload.include_sector_candidates,
    )
    response_body: dict[str, Any] = _json_safe(asdict(result))
    response_body["status"] = "completed"

    if payload.use_llm and result.references:
        provider = build_llm_provider(settings)
        try:
            synth, used, llm_status = await _run_optional_llm_synthesis(
                db,
                settings=settings,
                llm_provider=provider,
                quota_manager=quota_manager,
                response_cache=cache,
                query=(
                    f"Compare {' and '.join(c.canonical_name for c in resolved)} "
                    "on developments, metrics, sentiment, and risks."
                ),
                answer_style=payload.answer_style,
                company_ids=[c.id for c in resolved],
            )
            response_body["llm_synthesis"] = synth
            response_body["llm_used"] = used
            response_body["llm_status"] = llm_status
        finally:
            await provider.aclose()
    return response_body


# ---------------------------------------------------------------------------
# Module C: Event Impact Analysis
# ---------------------------------------------------------------------------


@router.get(
    "/events",
    response_model=PaginatedResponse[EventRead],
    summary="List financial events available for research analysis",
)
def research_list_events(
    event_type: str | None = Query(default=None, max_length=64),
    company_id: int | None = Query(default=None, ge=1),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EventRead]:
    """Paginated list of clustered events reusing Phase 3 Event records."""
    filters = []
    if event_type:
        filters.append(Event.event_type == event_type.strip().lower())
    if company_id is not None:
        filters.append(Event.primary_company_id == company_id)
    if since is not None:
        filters.append(Event.first_reported_at >= since)
    if until is not None:
        filters.append(Event.first_reported_at <= until)

    total = db.scalar(select(func.count(Event.id)).where(*filters)) or 0
    rows = db.scalars(
        select(Event)
        .where(*filters)
        .order_by(desc(Event.last_updated_at), desc(Event.importance_score))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    counts = {
        eid: cnt
        for eid, cnt in db.execute(
            select(EventDocument.event_id, func.count(EventDocument.id))
            .where(EventDocument.event_id.in_([e.id for e in rows] or [-1]))
            .group_by(EventDocument.event_id)
        ).all()
    }
    return PaginatedResponse(
        items=[
            EventRead(
                id=e.id,
                event_type=e.event_type,
                title=e.title,
                description=e.description,
                primary_company_id=e.primary_company_id,
                event_date=e.event_date,
                first_reported_at=e.first_reported_at,
                last_updated_at=e.last_updated_at,
                confidence=e.confidence,
                importance_score=e.importance_score,
                status=e.status,
                document_count=counts.get(e.id, 0),
            )
            for e in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get(
    "/events/{event_id}",
    response_model=EventDetail,
    summary="Get event metadata and linked documents",
)
def research_get_event(event_id: int, db: Session = Depends(get_db)) -> EventDetail:
    """Return canonical event details and all linked publisher documents."""
    event = _get_event_or_404(db, event_id)
    linked = db.execute(
        select(EventDocument, Document)
        .join(Document, EventDocument.document_id == Document.id)
        .where(EventDocument.event_id == event.id)
        .order_by(desc(EventDocument.relevance_score), desc(Document.published_at))
    ).all()
    return EventDetail(
        id=event.id,
        event_type=event.event_type,
        title=event.title,
        description=event.description,
        primary_company_id=event.primary_company_id,
        event_date=event.event_date,
        first_reported_at=event.first_reported_at,
        last_updated_at=event.last_updated_at,
        confidence=event.confidence,
        importance_score=event.importance_score,
        status=event.status,
        document_count=len(linked),
        metadata=event.extra_metadata,
        documents=[
            EventDocumentRead(
                document_id=doc.id,
                title=doc.title,
                publisher=doc.publisher,
                original_url=doc.original_url,
                published_at=doc.published_at,
                content_completeness=doc.content_completeness,
                relationship_type=link.relationship_type,
                relevance_score=link.relevance_score,
            )
            for link, doc in linked
        ],
    )


@router.post(
    "/events/{event_id}/analyze",
    summary="Run qualitative evidence-grounded impact analysis for an event",
)
async def research_analyze_event(
    event_id: int,
    request: Request,
    payload: EventAnalyzeRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    quota_manager: QuotaManager = Depends(get_quota_manager),
    cache: LLMResponseCache = Depends(get_response_cache),
) -> dict[str, Any]:
    """Analyze a canonical financial event without claiming unverified market-price impact."""
    _enforce_research_rate_limit(request, settings)
    event = _get_event_or_404(db, event_id)
    analysis = analyze_event_impact(db, event=event)
    body: dict[str, Any] = _json_safe(asdict(analysis))

    opts = payload or EventAnalyzeRequest()
    if opts.use_llm and analysis.references:
        provider = build_llm_provider(settings)
        try:
            synth, used, llm_status = await _run_optional_llm_synthesis(
                db,
                settings=settings,
                llm_provider=provider,
                quota_manager=quota_manager,
                response_cache=cache,
                query=f"Analyze the financial event: {event.title}",
                answer_style=opts.answer_style,
                company_ids=[event.primary_company_id] if event.primary_company_id else None,
            )
            body["llm_synthesis"] = synth
            body["llm_used"] = used
            body["llm_status"] = llm_status
        finally:
            await provider.aclose()
    return body


# ---------------------------------------------------------------------------
# Module D: Risk & Opportunity Intelligence
# ---------------------------------------------------------------------------


@router.post(
    "/companies/{company_id}/risks",
    summary="Extract evidence-grounded risk findings for a company",
)
def company_risks(
    company_id: int,
    request: Request,
    payload: FindingsExtractRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Identify deduplicated, event-linked risk findings for a company."""
    _enforce_research_rate_limit(request, settings)
    company = _get_company_or_404(db, company_id)
    opts = payload or FindingsExtractRequest()
    try:
        window = resolve_time_window(opts.period, since=opts.since, until=opts.until)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    result = extract_company_findings(
        db,
        company=company,
        window=window,
        finding_filter="risk",
        max_documents=min(opts.max_documents, settings.research_max_documents_per_analysis),
    )
    return _json_safe(asdict(result))  # type: ignore[no-any-return]


@router.post(
    "/companies/{company_id}/opportunities",
    summary="Extract evidence-grounded opportunity findings for a company",
)
def company_opportunities(
    company_id: int,
    request: Request,
    payload: FindingsExtractRequest | None = None,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Identify deduplicated, event-linked opportunity findings for a company."""
    _enforce_research_rate_limit(request, settings)
    company = _get_company_or_404(db, company_id)
    opts = payload or FindingsExtractRequest()
    try:
        window = resolve_time_window(opts.period, since=opts.since, until=opts.until)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    result = extract_company_findings(
        db,
        company=company,
        window=window,
        finding_filter="opportunity",
        max_documents=min(opts.max_documents, settings.research_max_documents_per_analysis),
    )
    return _json_safe(asdict(result))  # type: ignore[no-any-return]


@router.get(
    "/companies/{company_id}/findings",
    summary="List paginated risk and opportunity findings for a company",
)
def company_findings_paginated(
    company_id: int,
    finding_type: str | None = Query(default=None, max_length=20),
    period: ResearchPeriod = Query(default="last_90_days"),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    """Return paginated combined findings with evidence references."""
    company = _get_company_or_404(db, company_id)
    ftype: Any = None
    if finding_type:
        norm = finding_type.strip().lower()
        if norm not in ("risk", "opportunity"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="finding_type must be 'risk' or 'opportunity'.",
            )
        ftype = norm
    try:
        window = resolve_time_window(period, since=since, until=until)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    result = extract_company_findings(
        db,
        company=company,
        window=window,
        finding_filter=ftype,
        max_documents=settings.research_max_documents_per_analysis,
    )
    combined = [*result.risks, *result.opportunities]
    total = len(combined)
    start = (page - 1) * page_size
    page_items = combined[start : start + page_size]
    return {
        "company_id": company.id,
        "company_name": company.canonical_name,
        "period_label": window.period_label,
        "items": _json_safe([asdict(i) for i in page_items]),
        "total": total,
        "page": page,
        "page_size": page_size,
        "has_next": (start + page_size) < total,
        "references": _json_safe([asdict(r) for r in result.references]),
        "disclaimer": result.disclaimer,
    }


# ---------------------------------------------------------------------------
# Module E: Macroeconomic Intelligence
# ---------------------------------------------------------------------------


@router.post(
    "/macro/analyze",
    summary="Analyze ingested World Bank and FRED economic indicator series",
)
async def macro_analyze_endpoint(
    payload: MacroAnalyzeRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    quota_manager: QuotaManager = Depends(get_quota_manager),
    cache: LLMResponseCache = Depends(get_response_cache),
) -> dict[str, Any]:
    """Analyze verified macroeconomic series without interpolating missing values."""
    _enforce_research_rate_limit(request, settings)
    try:
        window = resolve_time_window(payload.period, since=payload.since, until=payload.until)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    result = analyze_macro_indicators(
        db,
        series_ids=payload.series_ids or None,
        since=window.since.date() if window.since else None,
        until=window.until.date() if window.until else None,
        research_question=payload.research_question,
        sector_context=payload.sector_context,
    )
    body: dict[str, Any] = _json_safe(asdict(result))

    has_obs = any(i.observation_count > i.missing_observation_count for i in result.indicators)
    if payload.use_llm and has_obs and payload.research_question:
        provider = build_llm_provider(settings)
        try:
            synth, used, llm_status = await _run_optional_llm_synthesis(
                db,
                settings=settings,
                llm_provider=provider,
                quota_manager=quota_manager,
                response_cache=cache,
                query=payload.research_question,
                answer_style=payload.answer_style,
            )
            body["llm_synthesis"] = synth
            body["llm_used"] = used
            body["llm_status"] = llm_status
        finally:
            await provider.aclose()
    elif payload.use_llm and not has_obs:
        body["llm_used"] = False
        body["llm_status"] = "skipped_insufficient_evidence"
    return body


# ---------------------------------------------------------------------------
# Module F: Automated Research Report Engine
# ---------------------------------------------------------------------------


@router.post(
    "/reports/generate",
    summary="Generate and optionally persist a structured JSON FinNews research report",
)
async def generate_report_endpoint(
    payload: ReportGenerateRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    quota_manager: QuotaManager = Depends(get_quota_manager),
    cache: LLMResponseCache = Depends(get_response_cache),
) -> dict[str, Any]:
    """Generate one of the 7 structured research report types with validated references."""
    _enforce_research_rate_limit(request, settings)
    try:
        window = resolve_time_window(payload.period, since=payload.since, until=payload.until)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    target_company: Company | None = None
    if payload.report_type in (
        "company_intelligence",
        "company_financial_news",
        "risk_and_opportunity",
    ):
        out = resolve_company_query(db, company_id=payload.company_id, query=payload.company)
        if out.status == "ambiguous":
            return {
                "status": "ambiguous_company",
                "message": out.message,
                "candidates": [asdict(c) for c in out.candidates],
            }
        if out.status == "not_found" or out.company is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=out.message)
        target_company = out.company

    compare_list: list[Company] | None = None
    if payload.report_type == "competitor_comparison":
        if len(payload.companies) < 2:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="At least 2 companies are required for competitor_comparison reports.",
            )
        if len(payload.companies) > settings.research_max_compare_companies:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Maximum {settings.research_max_compare_companies} companies allowed.",
            )
        compare_list = []
        for tok in payload.companies:
            out = resolve_company_query(db, query=tok)
            if out.status != "resolved" or out.company is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=out.message)
            compare_list.append(out.company)

    target_event: Event | None = None
    if payload.report_type == "financial_event_analysis":
        if payload.event_id is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="event_id is required for financial_event_analysis reports.",
            )
        target_event = _get_event_or_404(db, payload.event_id)

    if payload.report_type == "sector_intelligence" and not (
        payload.sector and payload.sector.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="sector is required for sector_intelligence reports.",
        )

    llm_synth: dict[str, Any] | None = None
    if payload.use_llm:
        synth_query = payload.research_question or (
            target_company.canonical_name
            if target_company
            else (payload.sector or payload.report_type)
        )
        provider = build_llm_provider(settings)
        try:
            synth, used, _ = await _run_optional_llm_synthesis(
                db,
                settings=settings,
                llm_provider=provider,
                quota_manager=quota_manager,
                response_cache=cache,
                query=f"Produce a concise grounded brief on: {synth_query}",
                answer_style=payload.answer_style,
                company_ids=[target_company.id] if target_company else None,
            )
            if used:
                llm_synth = synth
        finally:
            await provider.aclose()

    try:
        report_payload = build_report_payload(
            db,
            report_type=payload.report_type,
            window=window,
            company=target_company,
            compare_companies_list=compare_list,
            event=target_event,
            sector=payload.sector,
            series_ids=payload.series_ids or None,
            research_question=payload.research_question,
            llm_synthesis=llm_synth,
            max_documents=settings.research_max_documents_per_analysis,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc

    if payload.persist:
        try:
            saved = persist_report(
                db,
                payload=report_payload,
                max_report_bytes=settings.research_max_report_bytes,
                max_reports_stored=settings.research_max_reports_stored,
            )
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE, detail=str(exc)
            ) from exc
        return {
            "id": saved.id,
            "report_uid": saved.report_uid,
            "persisted": True,
            "size_bytes": saved.size_bytes,
            "report": saved.payload,
        }

    report_payload.pop("_meta", None)
    return {
        "id": None,
        "report_uid": report_payload["cover"]["report_uid"],
        "persisted": False,
        "size_bytes": None,
        "report": report_payload,
    }


@router.get(
    "/reports",
    response_model=PaginatedResponse[ReportSummaryRead],
    summary="List persisted FinNews research reports",
)
def list_reports_endpoint(
    report_type: str | None = Query(default=None, max_length=64),
    company_id: int | None = Query(default=None, ge=1),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ReportSummaryRead]:
    """Return paginated metadata for persisted structured research reports."""
    rows, total = list_persisted_reports(
        db,
        report_type=report_type,
        company_id=company_id,
        page=page,
        page_size=page_size,
    )
    return PaginatedResponse(
        items=[_report_summary(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get(
    "/reports/{report_id}",
    response_model=ReportDetailRead,
    summary="Retrieve a persisted FinNews research report by numeric ID or report_uid",
)
def get_report_endpoint(report_id: str, db: Session = Depends(get_db)) -> ReportDetailRead:
    """Return the full structured JSON report and validated references."""
    row = get_persisted_report(db, report_id)
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research report '{report_id}' not found.",
        )
    summary = _report_summary(row)
    return ReportDetailRead(**summary.model_dump(), payload=row.payload)


# ---------------------------------------------------------------------------
# Module G: Unified Research Orchestrator
# ---------------------------------------------------------------------------


@router.post(
    "/execute",
    response_model=ResearchExecuteResponse,
    summary="Execute a unified, bounded multi-module financial research workflow",
)
async def execute_research_endpoint(
    payload: ResearchExecuteRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    quota_manager: QuotaManager = Depends(get_quota_manager),
    cache: LLMResponseCache = Depends(get_response_cache),
) -> ResearchExecuteResponse:
    """Coordinate intent routing, resolution, planning, retrieval, and optional Gemini synthesis."""
    _enforce_research_rate_limit(request, settings)
    provider = build_llm_provider(settings)
    try:
        res = await execute_research_workflow(
            db,
            settings=settings,
            research_type=payload.research_type,
            query=payload.query,
            company=payload.company,
            company_id=payload.company_id,
            companies=payload.companies or None,
            event_id=payload.event_id,
            sector=payload.sector,
            series_ids=payload.series_ids or None,
            period=payload.period,
            since=payload.since,
            until=payload.until,
            dimensions=payload.dimensions or None,
            report_type=payload.report_type,
            answer_style=payload.answer_style,
            use_llm=payload.use_llm,
            llm_provider=provider,
            quota_manager=quota_manager,
            response_cache=cache,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc)
        ) from exc
    finally:
        await provider.aclose()

    return ResearchExecuteResponse(
        status=res.status,
        research_type=res.research_type,
        plan=asdict(res.plan),
        data=res.data,
        candidates=res.candidates,
        llm_synthesis=res.llm_synthesis,
        warnings=res.warnings,
        disclaimer=res.disclaimer,
    )
