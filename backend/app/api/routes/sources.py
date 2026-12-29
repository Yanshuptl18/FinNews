"""Public endpoints for data source registry, catalog, refresh, and storage monitoring."""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import desc, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import extract_client_ip
from app.db.session import get_db
from app.ingestion.manual_refresh import (
    get_refresh_status,
    launch_manual_refresh_thread,
    reserve_manual_refresh,
)
from app.ingestion.registry import build_default_registry
from app.ingestion.scheduler import INGESTION_SCHEDULE_INFO
from app.ingestion.source_catalog import SOURCE_CATALOG, SourceCatalogEntry
from app.jobs.cleanup_expired_data import run_retention_cleanup
from app.models.company import Company
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.economic import EconomicObservation, EconomicSeries
from app.models.ingestion_run import IngestionRun
from app.models.intelligence import DocumentProcessingState, Event, SentimentResult
from app.models.knowledge import Bm25Posting, Bm25Term, DocumentChunk, EmbeddingCache
from app.models.lifecycle import CleanupRun
from app.models.research import ResearchReport
from app.schemas.ingestion import DataSourceRead, SourceHealthItem, SourcesHealthResponse

router = APIRouter(prefix="/sources", tags=["Sources"])


class ManualRefreshRequestPayload(BaseModel):
    """Strict empty payload so public refresh callers cannot inject unbounded options."""

    model_config = ConfigDict(extra="forbid")


def _classify_catalog_health(
    entry: SourceCatalogEntry,
    *,
    last_status: str | None,
    configured: bool,
) -> str:
    if entry.licensing_status in ("restricted", "permission_required"):
        return "license_verification_required"
    if not entry.enabled:
        return "disabled"
    if not configured:
        return "disabled"
    if last_status == "failed":
        return "temporarily_unavailable"
    if last_status == "partially_completed":
        return "degraded"
    return "healthy"


def _compute_retry_after_seconds(reset_at_iso: str | None) -> int:
    if not reset_at_iso:
        return 60
    try:
        reset_dt = datetime.fromisoformat(reset_at_iso)
        if reset_dt.tzinfo is None:
            reset_dt = reset_dt.replace(tzinfo=UTC)
        delta = int((reset_dt - datetime.now(UTC)).total_seconds())
        return max(1, delta)
    except ValueError:
        return 60


@router.get("", response_model=list[DataSourceRead], summary="List financial data sources")
def list_sources(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> list[DataSourceRead]:
    """Return registered providers with configuration status (no secrets exposed)."""
    registry = build_default_registry(settings)
    try:
        db_sources: dict[str, DataSource] = {}
        try:
            for row in db.scalars(select(DataSource)).all():
                db_sources[row.name] = row
        except SQLAlchemyError:
            db_sources = {}

        items: list[DataSourceRead] = []
        for provider in registry.all():
            definition = provider.source_definition
            configured, note = provider.is_configured()
            db_row = db_sources.get(definition.name)
            items.append(
                DataSourceRead(
                    id=db_row.id if db_row else None,
                    name=definition.name,
                    provider_type=definition.provider_type,
                    base_url=definition.base_url,
                    description=definition.description,
                    is_enabled=db_row.is_enabled if db_row else True,
                    polling_interval_minutes=(
                        db_row.polling_interval_minutes
                        if db_row
                        else definition.polling_interval_minutes
                    ),
                    configured=configured,
                    configuration_note=note,
                    requires_api_key=definition.requires_api_key,
                    license_notes=definition.license_notes,
                    last_success_at=db_row.last_success_at if db_row else None,
                    last_attempt_at=db_row.last_attempt_at if db_row else None,
                )
            )
        return items
    finally:
        registry.close_all()


@router.get(
    "/health",
    response_model=SourcesHealthResponse,
    summary="Data source health summary",
)
def sources_health(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> SourcesHealthResponse:
    """Return health and last execution outcome for every registered connector."""
    registry = build_default_registry(settings)
    try:
        db_available = True
        db_sources: dict[str, DataSource] = {}
        latest_runs: dict[int, IngestionRun] = {}
        try:
            for row in db.scalars(select(DataSource)).all():
                db_sources[row.name] = row
                latest_run = db.scalar(
                    select(IngestionRun)
                    .where(IngestionRun.source_id == row.id)
                    .order_by(desc(IngestionRun.started_at), desc(IngestionRun.id))
                    .limit(1)
                )
                if latest_run is not None:
                    latest_runs[row.id] = latest_run
        except SQLAlchemyError:
            db_available = False

        items: list[SourceHealthItem] = []
        configured_count = 0
        for provider in registry.all():
            definition = provider.source_definition
            configured, note = provider.is_configured()
            if configured:
                configured_count += 1
            db_row = db_sources.get(definition.name)
            run = latest_runs.get(db_row.id) if db_row else None
            items.append(
                SourceHealthItem(
                    name=definition.name,
                    provider_type=definition.provider_type,
                    is_enabled=db_row.is_enabled if db_row else True,
                    configured=configured,
                    configuration_note=note,
                    last_status=run.status if run else None,
                    last_attempt_at=db_row.last_attempt_at if db_row else None,
                    last_success_at=db_row.last_success_at if db_row else None,
                    last_error=run.error_message if run else None,
                )
            )

        return SourcesHealthResponse(
            total_sources=len(items),
            configured_sources=configured_count,
            database_available=db_available,
            schedule=INGESTION_SCHEDULE_INFO,
            sources=items,
        )
    finally:
        registry.close_all()


@router.get(
    "/pipeline-status",
    summary="Operational monitoring snapshot for automated ingestion and RAG readiness",
)
def pipeline_status(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return zero-cost monitoring metrics built strictly from existing DB tables."""
    registry = build_default_registry(settings)
    try:
        providers_summary: list[dict[str, Any]] = []
        db_sources = {row.name: row for row in db.scalars(select(DataSource)).all()}

        for provider in registry.all():
            definition = provider.source_definition
            configured, note = provider.is_configured()
            db_row = db_sources.get(definition.name)
            last_run: IngestionRun | None = None
            last_failed_run: IngestionRun | None = None
            totals = (0, 0, 0)
            if db_row is not None:
                last_run = db.scalar(
                    select(IngestionRun)
                    .where(IngestionRun.source_id == db_row.id)
                    .order_by(desc(IngestionRun.started_at), desc(IngestionRun.id))
                    .limit(1)
                )
                last_failed_run = db.scalar(
                    select(IngestionRun)
                    .where(
                        IngestionRun.source_id == db_row.id,
                        IngestionRun.status == "failed",
                    )
                    .order_by(desc(IngestionRun.started_at), desc(IngestionRun.id))
                    .limit(1)
                )
                agg = db.execute(
                    select(
                        func.coalesce(func.sum(IngestionRun.records_inserted), 0),
                        func.coalesce(func.sum(IngestionRun.records_skipped), 0),
                        func.coalesce(func.sum(IngestionRun.records_failed), 0),
                    ).where(IngestionRun.source_id == db_row.id)
                ).one()
                totals = (int(agg[0]), int(agg[1]), int(agg[2]))

            duration_s: float | None = None
            if last_run and last_run.started_at and last_run.completed_at:
                duration_s = round(
                    (last_run.completed_at - last_run.started_at).total_seconds(), 2
                )

            providers_summary.append(
                {
                    "name": definition.name,
                    "configured": configured,
                    "configuration_note": note,
                    "last_status": last_run.status if last_run else None,
                    "last_attempt_at": db_row.last_attempt_at if db_row else None,
                    "last_success_at": db_row.last_success_at if db_row else None,
                    "last_failed_at": last_failed_run.started_at if last_failed_run else None,
                    "last_error": last_run.error_message if last_run else None,
                    "last_duration_seconds": duration_s,
                    "records_inserted_total": totals[0],
                    "duplicates_skipped_total": totals[1],
                    "records_failed_total": totals[2],
                }
            )

        docs_total = db.scalar(select(func.count(Document.id))) or 0
        docs_processed = (
            db.scalar(
                select(func.count(DocumentProcessingState.id)).where(
                    DocumentProcessingState.status == "completed"
                )
            )
            or 0
        )
        processing_failures = (
            db.scalar(
                select(func.count(DocumentProcessingState.id)).where(
                    DocumentProcessingState.status == "failed"
                )
            )
            or 0
        )
        chunks_total = db.scalar(select(func.count(DocumentChunk.id))) or 0
        chunks_embedded = (
            db.scalar(
                select(func.count(DocumentChunk.id)).where(
                    DocumentChunk.embedding_status == "completed"
                )
            )
            or 0
        )
        embedding_failures = (
            db.scalar(
                select(func.count(DocumentChunk.id)).where(
                    DocumentChunk.embedding_status == "failed"
                )
            )
            or 0
        )

        return {
            "schedule": INGESTION_SCHEDULE_INFO,
            "quota_protection": {
                "paid_fallback_enabled": False,
                "local_llm_enabled": False,
                "embedding_provider": settings.embedding_provider,
                "embedding_model": settings.embedding_model,
                "embedding_dimensions": settings.embedding_dimensions,
                "llm_max_requests_per_minute": settings.llm_max_requests_per_minute,
                "llm_max_requests_per_day": settings.llm_max_requests_per_day,
            },
            "backlog": {
                "documents_awaiting_processing": max(
                    0, docs_total - docs_processed - processing_failures
                ),
                "processing_failures": processing_failures,
                "chunks_awaiting_embedding": max(
                    0, chunks_total - chunks_embedded - embedding_failures
                ),
                "embedding_failures": embedding_failures,
            },
            "counts": {
                "documents": docs_total,
                "document_chunks": chunks_total,
                "chunks_embedded": chunks_embedded,
                "embedding_cache": db.scalar(select(func.count(EmbeddingCache.id))) or 0,
                "bm25_terms": db.scalar(select(func.count(Bm25Term.term))) or 0,
                "bm25_postings": db.scalar(select(func.count(Bm25Posting.chunk_id))) or 0,
                "companies": db.scalar(select(func.count(Company.id))) or 0,
                "events": db.scalar(select(func.count(Event.id))) or 0,
                "sentiment_results": db.scalar(select(func.count(SentimentResult.id))) or 0,
                "economic_series": db.scalar(select(func.count(EconomicSeries.id))) or 0,
                "economic_observations": db.scalar(select(func.count(EconomicObservation.id))) or 0,
                "research_reports": db.scalar(select(func.count(ResearchReport.id))) or 0,
                "ingestion_runs": db.scalar(select(func.count(IngestionRun.id))) or 0,
            },
            "providers": providers_summary,
        }
    finally:
        registry.close_all()


@router.get(
    "/catalog",
    summary="Global & Indian financial source catalog with licensing and health status",
)
def source_catalog(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return every enabled and audited-disabled source without exposing credentials."""
    registry = build_default_registry(settings)
    try:
        provider_configured: dict[str, bool] = {}
        for provider in registry.all():
            configured, _ = provider.is_configured()
            provider_configured[provider.name] = configured

        db_sources: dict[str, DataSource] = {}
        latest_runs: dict[int, IngestionRun] = {}
        try:
            for row in db.scalars(select(DataSource)).all():
                db_sources[row.name] = row
                latest_run = db.scalar(
                    select(IngestionRun)
                    .where(IngestionRun.source_id == row.id)
                    .order_by(desc(IngestionRun.started_at), desc(IngestionRun.id))
                    .limit(1)
                )
                if latest_run is not None:
                    latest_runs[row.id] = latest_run
        except SQLAlchemyError:
            db.rollback()
            db_sources = {}
            latest_runs = {}

        entries: list[dict[str, Any]] = []
        for entry in SOURCE_CATALOG:
            db_row = db_sources.get(entry.provider_type)
            latest_run = latest_runs.get(db_row.id) if db_row is not None else None
            configured = provider_configured.get(entry.provider_type, False)
            health_status = _classify_catalog_health(
                entry,
                last_status=latest_run.status if latest_run else None,
                configured=configured,
            )
            entries.append(
                {
                    "source_id": entry.source_id,
                    "name": entry.name,
                    "provider_type": entry.provider_type,
                    "country": entry.country,
                    "region": entry.region,
                    "category": entry.category,
                    "url": entry.url,
                    "enabled": entry.enabled,
                    "configured": configured,
                    "licensing_status": entry.licensing_status,
                    "priority": entry.priority,
                    "official_institution": entry.official_institution,
                    "feed_verified": entry.feed_verified,
                    "health_status": health_status,
                    "last_status": latest_run.status if latest_run else None,
                    "last_success_at": (
                        db_row.last_success_at.isoformat()
                        if db_row and db_row.last_success_at
                        else None
                    ),
                    "last_attempt_at": (
                        db_row.last_attempt_at.isoformat()
                        if db_row and db_row.last_attempt_at
                        else None
                    ),
                    "license_notes": entry.license_notes,
                }
            )

        enabled_entries = [e for e in entries if e["enabled"]]
        return {
            "summary": {
                "total_catalog_sources": len(entries),
                "enabled_sources": len(enabled_entries),
                "indian_enabled_sources": sum(
                    1 for e in enabled_entries if e["country"] == "IN"
                ),
                "global_enabled_sources": sum(
                    1 for e in enabled_entries if e["country"] != "IN"
                ),
                "disabled_sources": len(entries) - len(enabled_entries),
                "restricted_or_license_required": sum(
                    1
                    for e in entries
                    if e["licensing_status"] in ("restricted", "permission_required")
                ),
            },
            "sources": entries,
        }
    finally:
        registry.close_all()


@router.get(
    "/refresh/status",
    summary="Public manual refresh quota and execution status",
)
def manual_refresh_status(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return global rolling-hour manual refresh quota without exposing visitor IPs."""
    try:
        return get_refresh_status(db, settings=settings)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Manual refresh tracking table is temporarily unavailable.",
        ) from exc


@router.post(
    "/refresh",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger a bounded public manual financial data update (5/hour global limit)",
)
def trigger_manual_refresh(
    request: Request,
    payload: ManualRefreshRequestPayload | None = None,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> JSONResponse:
    """Atomically reserve one global manual refresh slot and launch a bounded update."""
    _ = payload
    client_ip = extract_client_ip(request, settings.trusted_proxy_count)
    try:
        outcome, row, snapshot = reserve_manual_refresh(
            db,
            settings=settings,
            client_ip=client_ip,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Manual refresh coordinator is temporarily unavailable.",
        ) from exc

    if outcome == "conflict":
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content={
                "accepted": False,
                "reason": "already_running",
                "message": "An update is already running. Please wait for it to finish.",
                "status": snapshot,
            },
        )
    if outcome in ("global_limit", "ip_limit"):
        retry_after = _compute_retry_after_seconds(snapshot.get("quota_reset_at"))
        msg = (
            "Hourly manual update limit reached (5 updates/hour globally). "
            "Please wait until the quota resets."
            if outcome == "global_limit"
            else "Too many manual update requests from this client. Please retry later."
        )
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(retry_after)},
            content={
                "accepted": False,
                "reason": outcome,
                "message": msg,
                "retry_after_seconds": retry_after,
                "status": snapshot,
            },
        )

    assert row is not None
    launch_manual_refresh_thread(row.id, settings)
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        content={
            "accepted": True,
            "request_id": row.id,
            "execution_mode": row.execution_mode,
            "message": "Latest financial data update accepted and started.",
            "status": snapshot,
        },
    )


@router.get(
    "/storage-status",
    summary="Zero-cost database storage usage, retention policy, and cleanup history",
)
def storage_status(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Return PostgreSQL size metrics, age breakdown, and expired-data dry-run summary."""
    now = datetime.now(UTC)
    limit_bytes = settings.storage_limit_bytes
    db_size_bytes: int | None = None
    largest_tables: list[dict[str, Any]] = []

    bind = db.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        try:
            raw_size = db.execute(text("SELECT pg_database_size(current_database())")).scalar()
            if isinstance(raw_size, int) and not isinstance(raw_size, bool):
                db_size_bytes = raw_size
            elif isinstance(raw_size, (str, float)):
                db_size_bytes = int(raw_size)
            table_rows = db.execute(
                text(
                    "SELECT relname, pg_total_relation_size(relid) AS total_bytes "
                    "FROM pg_catalog.pg_statio_user_tables "
                    "ORDER BY total_bytes DESC LIMIT 10"
                )
            ).all()
            largest_tables = [
                {
                    "table": str(name),
                    "total_bytes": int(size) if isinstance(size, (int, float, str)) else 0,
                }
                for name, size in table_rows
            ]
        except SQLAlchemyError:
            db.rollback()
            db_size_bytes = None
            largest_tables = []

    usage_pct: float | None = None
    warning_level = "unknown"
    if db_size_bytes is not None and limit_bytes > 0:
        usage_pct = round((db_size_bytes / limit_bytes) * 100, 2)
        if usage_pct >= 90:
            warning_level = "critical"
        elif usage_pct >= 75:
            warning_level = "warning"
        elif usage_pct >= 60:
            warning_level = "info"
        else:
            warning_level = "ok"

    # Documents grouped by provider type and age buckets.
    cutoff_30 = now - timedelta(days=30)
    cutoff_90 = now - timedelta(days=90)
    by_provider: dict[str, int] = {}
    provider_rows = db.execute(
        select(DataSource.provider_type, func.count(Document.id))
        .join(Document, Document.source_id == DataSource.id)
        .group_by(DataSource.provider_type)
    ).all()
    for ptype, count in provider_rows:
        by_provider[str(ptype)] = int(count)

    doc_ts = func.coalesce(Document.published_at, Document.ingested_at)
    recent_30 = int(db.scalar(select(func.count(Document.id)).where(doc_ts >= cutoff_30)) or 0)
    between_30_90 = int(
        db.scalar(
            select(func.count(Document.id)).where(doc_ts < cutoff_30, doc_ts >= cutoff_90)
        )
        or 0
    )
    older_90 = int(db.scalar(select(func.count(Document.id)).where(doc_ts < cutoff_90)) or 0)

    expired_preview = run_retention_cleanup(
        db,
        execute=False,
        news_days=settings.retention_news_days,
        sec_days=settings.retention_sec_days,
        events_days=settings.retention_events_days,
        ingestion_runs_days=settings.retention_ingestion_runs_days,
        batch_size=settings.retention_batch_size,
        now=now,
    )

    recent_cleanups: list[dict[str, Any]] = []
    try:
        rows = db.scalars(
            select(CleanupRun).order_by(desc(CleanupRun.started_at), desc(CleanupRun.id)).limit(10)
        ).all()
        for row in rows:
            recent_cleanups.append(
                {
                    "id": row.id,
                    "mode": row.mode,
                    "status": row.status,
                    "started_at": row.started_at.isoformat(),
                    "completed_at": row.completed_at.isoformat() if row.completed_at else None,
                    "expired_news_docs": row.expired_news_docs,
                    "expired_sec_docs": row.expired_sec_docs,
                    "protected_docs_skipped": row.protected_docs_skipped,
                    "chunks_deleted": row.chunks_deleted,
                    "bm25_terms_deleted": row.bm25_terms_deleted,
                    "events_deleted": row.events_deleted,
                    "ingestion_runs_deleted": row.ingestion_runs_deleted,
                    "error_message": row.error_message,
                }
            )
    except SQLAlchemyError:
        db.rollback()
        recent_cleanups = []

    return {
        "database_size_bytes": db_size_bytes,
        "storage_limit_bytes": limit_bytes,
        "usage_percent": usage_pct,
        "warning_level": warning_level,
        "thresholds_percent": {"info": 60, "warning": 75, "critical": 90},
        "largest_tables": largest_tables,
        "documents_by_provider": by_provider,
        "documents_by_age": {
            "last_30_days": recent_30,
            "days_30_to_90": between_30_90,
            "older_than_90_days": older_90,
        },
        "retention_policy_days": {
            "general_news": settings.retention_news_days,
            "sec_edgar": settings.retention_sec_days,
            "events": settings.retention_events_days,
            "ingestion_runs": settings.retention_ingestion_runs_days,
            "macro_observations": "preserved",
            "companies": "preserved",
            "research_reports": "preserved",
        },
        "expired_candidates_preview": {
            "expired_news_docs": expired_preview["expired_news_docs"],
            "expired_sec_docs": expired_preview["expired_sec_docs"],
            "protected_docs_skipped": expired_preview["protected_docs_skipped"],
            "chunks_deleted": expired_preview["chunks_deleted"],
            "events_deleted": expired_preview["events_deleted"],
            "ingestion_runs_deleted": expired_preview["ingestion_runs_deleted"],
        },
        "recent_cleanup_runs": recent_cleanups,
    }
