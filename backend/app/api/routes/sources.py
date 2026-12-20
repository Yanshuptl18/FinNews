"""Public endpoints for data source registry and connector health."""

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.ingestion.registry import build_default_registry
from app.ingestion.scheduler import INGESTION_SCHEDULE_INFO
from app.models.data_source import DataSource
from app.models.ingestion_run import IngestionRun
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
