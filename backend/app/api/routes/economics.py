"""Public endpoints for macroeconomic indicator series and observations."""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.data_source import DataSource
from app.models.economic import EconomicObservation, EconomicSeries
from app.schemas.ingestion import (
    EconomicObservationRead,
    EconomicSeriesDetail,
    EconomicSeriesRead,
    PaginatedResponse,
)

router = APIRouter(prefix="/economics", tags=["Economics"])


@router.get(
    "/series",
    response_model=PaginatedResponse[EconomicSeriesRead],
    summary="List macroeconomic indicator series",
)
def list_economic_series(
    source: str | None = Query(default=None, max_length=64),
    country_code: str | None = Query(default=None, max_length=16),
    q: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EconomicSeriesRead]:
    """Return paginated macroeconomic series definitions from World Bank and FRED."""
    stmt = select(EconomicSeries, DataSource.name).join(
        DataSource, EconomicSeries.source_id == DataSource.id
    )
    count_stmt = select(func.count(EconomicSeries.id)).join(
        DataSource, EconomicSeries.source_id == DataSource.id
    )

    if source:
        clean_source = source.strip().lower()
        stmt = stmt.where(DataSource.name == clean_source)
        count_stmt = count_stmt.where(DataSource.name == clean_source)
    if country_code:
        clean_country = country_code.strip().upper()
        stmt = stmt.where(EconomicSeries.country_code == clean_country)
        count_stmt = count_stmt.where(EconomicSeries.country_code == clean_country)
    if q:
        pattern = f"%{q.strip()}%"
        clause = or_(
            EconomicSeries.series_code.ilike(pattern),
            EconomicSeries.name.ilike(pattern),
        )
        stmt = stmt.where(clause)
        count_stmt = count_stmt.where(clause)

    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(EconomicSeries.series_code, EconomicSeries.country_code)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        EconomicSeriesRead(
            id=series.id,
            source_id=series.source_id,
            source_name=source_name,
            series_code=series.series_code,
            name=series.name,
            description=series.description,
            country_code=series.country_code,
            unit=series.unit,
            frequency=series.frequency,
            metadata=series.extra_metadata,
            updated_at=series.updated_at,
        )
        for series, source_name in rows
    ]

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get(
    "/series/{series_id}",
    response_model=EconomicSeriesDetail,
    summary="Get macroeconomic series and observations",
)
def get_economic_series(
    series_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> EconomicSeriesDetail:
    """Return indicator metadata and paginated historical observations."""
    row = db.execute(
        select(EconomicSeries, DataSource.name)
        .join(DataSource, EconomicSeries.source_id == DataSource.id)
        .where(EconomicSeries.id == series_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Economic series {series_id} not found.",
        )

    series, source_name = row
    total_obs = (
        db.scalar(
            select(func.count(EconomicObservation.id)).where(
                EconomicObservation.series_id == series.id
            )
        )
        or 0
    )
    obs_rows = db.scalars(
        select(EconomicObservation)
        .where(EconomicObservation.series_id == series.id)
        .order_by(desc(EconomicObservation.observation_date))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return EconomicSeriesDetail(
        id=series.id,
        source_id=series.source_id,
        source_name=source_name,
        series_code=series.series_code,
        name=series.name,
        description=series.description,
        country_code=series.country_code,
        unit=series.unit,
        frequency=series.frequency,
        metadata=series.extra_metadata,
        updated_at=series.updated_at,
        observations=[
            EconomicObservationRead(
                id=obs.id,
                observation_date=obs.observation_date,
                value=obs.value,
                unit=obs.unit,
                retrieved_at=obs.retrieved_at,
                metadata=obs.extra_metadata,
            )
            for obs in obs_rows
        ],
        observations_total=total_obs,
        observations_page=page,
        observations_page_size=page_size,
    )
