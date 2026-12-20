"""Public endpoints for ingestion run monitoring and rate-limited manual triggers."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, extract_client_ip
from app.db.session import get_db
from app.ingestion.registry import build_default_registry
from app.ingestion.scheduler import global_ingestion_lock
from app.ingestion.schemas import FetchRequest
from app.ingestion.service import IngestionService, serialize_run_result
from app.models.data_source import DataSource
from app.models.ingestion_run import ALLOWED_INGESTION_STATUSES, IngestionRun
from app.schemas.ingestion import (
    IngestionRunRead,
    IngestionTriggerItem,
    IngestionTriggerRequest,
    IngestionTriggerResponse,
    PaginatedResponse,
)

router = APIRouter(prefix="/ingestion", tags=["Ingestion"])

# Dedicated strict limiter for manual ingestion trigger requests.
_trigger_limiters: dict[int, SlidingWindowLimiter] = {}


def _get_trigger_limiter(limit_per_minute: int) -> SlidingWindowLimiter:
    limiter = _trigger_limiters.get(limit_per_minute)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=limit_per_minute, window_seconds=60)
        _trigger_limiters[limit_per_minute] = limiter
    return limiter


@router.get(
    "/runs",
    response_model=PaginatedResponse[IngestionRunRead],
    summary="List ingestion runs",
)
def list_ingestion_runs(
    source: str | None = Query(default=None, max_length=64),
    run_status: str | None = Query(default=None, alias="status", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[IngestionRunRead]:
    """Return paginated ingestion execution history."""
    if run_status is not None and run_status not in ALLOWED_INGESTION_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid status filter '{run_status}'.",
        )

    stmt = select(IngestionRun, DataSource.name).join(
        DataSource, IngestionRun.source_id == DataSource.id
    )
    count_stmt = select(func.count(IngestionRun.id)).join(
        DataSource, IngestionRun.source_id == DataSource.id
    )

    if source:
        stmt = stmt.where(DataSource.name == source.strip().lower())
        count_stmt = count_stmt.where(DataSource.name == source.strip().lower())
    if run_status:
        stmt = stmt.where(IngestionRun.status == run_status)
        count_stmt = count_stmt.where(IngestionRun.status == run_status)

    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(desc(IngestionRun.started_at), desc(IngestionRun.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        IngestionRunRead(
            id=run.id,
            source_id=run.source_id,
            source_name=source_name,
            status=run.status,
            started_at=run.started_at,
            completed_at=run.completed_at,
            records_discovered=run.records_discovered,
            records_inserted=run.records_inserted,
            records_updated=run.records_updated,
            records_skipped=run.records_skipped,
            records_failed=run.records_failed,
            error_message=run.error_message,
            execution_metadata=run.execution_metadata,
        )
        for run, source_name in rows
    ]

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get(
    "/runs/{run_id}",
    response_model=IngestionRunRead,
    summary="Get ingestion run details",
)
def get_ingestion_run(
    run_id: int,
    db: Session = Depends(get_db),
) -> IngestionRunRead:
    """Return execution details for a single ingestion run."""
    row = db.execute(
        select(IngestionRun, DataSource.name)
        .join(DataSource, IngestionRun.source_id == DataSource.id)
        .where(IngestionRun.id == run_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ingestion run {run_id} not found.",
        )

    run, source_name = row
    return IngestionRunRead(
        id=run.id,
        source_id=run.source_id,
        source_name=source_name,
        status=run.status,
        started_at=run.started_at,
        completed_at=run.completed_at,
        records_discovered=run.records_discovered,
        records_inserted=run.records_inserted,
        records_updated=run.records_updated,
        records_skipped=run.records_skipped,
        records_failed=run.records_failed,
        error_message=run.error_message,
        execution_metadata=run.execution_metadata,
    )


@router.post(
    "/trigger",
    response_model=IngestionTriggerResponse,
    summary="Trigger ingestion run (strictly rate-limited)",
)
def trigger_ingestion(
    payload: IngestionTriggerRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> IngestionTriggerResponse:
    """Manually trigger bounded ingestion while preventing overlapping duplicate runs."""
    if settings.rate_limit_enabled:
        limiter = _get_trigger_limiter(settings.ingestion_trigger_rate_limit_per_minute)
        client_ip = extract_client_ip(request, settings.trusted_proxy_count)
        allowed, retry_after = limiter.allow(client_ip)
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Manual ingestion rate limit exceeded. Retry after {retry_after} seconds.",
                headers={"Retry-After": str(retry_after)},
            )

    with global_ingestion_lock.try_acquire() as acquired:
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An ingestion run is already in progress. Please wait for it to complete.",
            )

        registry = build_default_registry(settings)
        try:
            service = IngestionService(
                session=None if payload.dry_run else db,
                registry=registry,
            )
            fetch_req = FetchRequest(
                queries=tuple(q.strip() for q in payload.queries if q.strip()),
                max_records=payload.max_records,
            )
            try:
                results = service.run_all(
                    fetch_req,
                    provider_name=payload.source,
                    dry_run=payload.dry_run,
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=str(exc),
                ) from exc

            return IngestionTriggerResponse(
                dry_run=payload.dry_run,
                results=[
                    IngestionTriggerItem(**serialize_run_result(item)) for item in results
                ],
            )
        finally:
            registry.close_all()
