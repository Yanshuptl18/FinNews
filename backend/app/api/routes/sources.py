"""Public endpoints for data source registry and connector health."""

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import desc, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.ingestion.registry import build_default_registry
from app.ingestion.scheduler import INGESTION_SCHEDULE_INFO
from app.models.company import Company
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.economic import EconomicObservation, EconomicSeries
from app.models.ingestion_run import IngestionRun
from app.models.intelligence import DocumentProcessingState, Event, SentimentResult
from app.models.knowledge import Bm25Posting, Bm25Term, DocumentChunk, EmbeddingCache
from app.models.research import ResearchReport
from app.schemas.ingestion import DataSourceRead, SourceHealthItem, SourcesHealthResponse

router = APIRouter(prefix="/sources", tags=["Sources"])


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
