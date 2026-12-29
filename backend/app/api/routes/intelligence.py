"""Public endpoints for intelligence processing status and rate-limited triggers."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, extract_client_ip
from app.db.session import get_db
from app.ingestion.errors import ProviderConfigError, ProviderResponseError
from app.intelligence.companies import SecCompanyTickerLoader, upsert_company_records
from app.intelligence.pipeline import IntelligencePipeline, global_processing_lock
from app.intelligence.sentiment import SENTIMENT_DISCLAIMER, build_sentiment_analyzer
from app.models.company import Company
from app.models.document import Document
from app.models.intelligence import DocumentProcessingState, Event, SentimentResult
from app.schemas.intelligence import (
    CompanySeedRequest,
    CompanySeedResponse,
    IntelligenceProcessRequest,
    IntelligenceProcessResponse,
    IntelligenceStatusResponse,
)

router = APIRouter(prefix="/intelligence", tags=["Intelligence"])

_process_limiters: dict[int, SlidingWindowLimiter] = {}


def _get_process_limiter(limit_per_minute: int) -> SlidingWindowLimiter:
    limiter = _process_limiters.get(limit_per_minute)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=limit_per_minute, window_seconds=60)
        _process_limiters[limit_per_minute] = limiter
    return limiter


@router.get(
    "/status",
    response_model=IntelligenceStatusResponse,
    summary="Get intelligence processing status",
)
def intelligence_status(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> IntelligenceStatusResponse:
    """Return aggregate Phase 3 processing counts and configuration metadata."""
    docs_total = db.scalar(select(func.count(Document.id))) or 0
    docs_completed = (
        db.scalar(
            select(func.count(DocumentProcessingState.id)).where(
                DocumentProcessingState.status == "completed"
            )
        )
        or 0
    )
    docs_failed = (
        db.scalar(
            select(func.count(DocumentProcessingState.id)).where(
                DocumentProcessingState.status == "failed"
            )
        )
        or 0
    )
    docs_pending = max(0, docs_total - docs_completed - docs_failed)
    companies_total = db.scalar(select(func.count(Company.id))) or 0
    events_total = db.scalar(select(func.count(Event.id))) or 0
    sentiments_total = db.scalar(select(func.count(SentimentResult.id))) or 0

    return IntelligenceStatusResponse(
        processing_version=settings.intelligence_processing_version,
        sentiment_backend=settings.sentiment_backend,
        is_processing=global_processing_lock.is_running(),
        documents_total=docs_total,
        documents_completed=docs_completed,
        documents_failed=docs_failed,
        documents_pending=docs_pending,
        companies_total=companies_total,
        events_total=events_total,
        sentiment_results_total=sentiments_total,
        disclaimer=SENTIMENT_DISCLAIMER,
    )


@router.post(
    "/companies/seed",
    response_model=CompanySeedResponse,
    summary="Seed canonical companies from SEC EDGAR company_tickers.json (bounded)",
)
def seed_companies(
    payload: CompanySeedRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> CompanySeedResponse:
    """Idempotently seed authoritative SEC company identifiers (rate-limited)."""
    if settings.rate_limit_enabled:
        limiter = _get_process_limiter(settings.intelligence_process_rate_limit_per_minute)
        client_ip = extract_client_ip(request, settings.trusted_proxy_count)
        allowed, retry_after = limiter.allow(client_ip)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Company seeding rate limit exceeded. Retry after {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    loader = SecCompanyTickerLoader(
        user_agent=settings.sec_edgar_user_agent,
        cache_path=settings.sec_tickers_cache_path,
        cache_ttl_hours=settings.sec_tickers_cache_ttl_hours,
        timeout_seconds=settings.ingestion_timeout_seconds,
    )
    try:
        target_ciks = {c.strip() for c in payload.ciks if c.strip()} or None
        try:
            records = loader.load(max_records=payload.max_records, target_ciks=target_ciks)
        except ProviderConfigError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
            ) from exc
        except ProviderResponseError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
            ) from exc
    finally:
        loader.close()

    inserted, updated, idents = upsert_company_records(db, records)
    return CompanySeedResponse(
        loaded=len(records),
        companies_inserted=inserted,
        companies_updated=updated,
        identifiers_inserted=idents,
    )


@router.post(
    "/process",
    response_model=IntelligenceProcessResponse,
    summary="Process a bounded batch of documents (rate-limited)",
)
def process_intelligence(
    payload: IntelligenceProcessRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> IntelligenceProcessResponse:
    """Run bounded Phase 3 processing while preventing abuse and overlapping runs."""
    if settings.rate_limit_enabled:
        limiter = _get_process_limiter(settings.intelligence_process_rate_limit_per_minute)
        client_ip = extract_client_ip(request, settings.trusted_proxy_count)
        allowed, retry_after = limiter.allow(client_ip)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Intelligence processing rate limit exceeded. Retry after {retry_after}s.",
                headers={"Retry-After": str(retry_after)},
            )

    with global_processing_lock.try_acquire() as acquired:
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An intelligence processing batch is already running.",
            )

        pipeline = IntelligencePipeline(
            processing_version=settings.intelligence_processing_version,
            sentiment_analyzer=build_sentiment_analyzer(settings.sentiment_backend),
            cluster_window_hours=settings.event_cluster_window_hours,
            cluster_similarity_threshold=settings.event_cluster_similarity_threshold,
        )
        stats = pipeline.process_batch(
            db,
            batch_size=payload.batch_size,
            document_ids=payload.document_ids or None,
            retry_failed=payload.retry_failed,
            force=payload.force,
        )
        return IntelligenceProcessResponse(
            processing_version=settings.intelligence_processing_version,
            sentiment_backend=settings.sentiment_backend,
            documents_selected=stats.documents_selected,
            documents_processed=stats.documents_processed,
            documents_skipped=stats.documents_skipped,
            documents_failed=stats.documents_failed,
            entities_saved=stats.entities_saved,
            events_created=stats.events_created,
            events_clustered=stats.events_clustered,
            sentiments_saved=stats.sentiments_saved,
            errors=stats.errors,
        )
