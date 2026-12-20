"""Public endpoints for canonical financial events and overall sentiment analytics."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, desc, func, or_, select
from sqlalchemy.orm import Session

from app.api.routes.companies import _build_sentiment_distribution
from app.db.session import get_db
from app.models.document import Document
from app.models.intelligence import Event, EventDocument, SentimentResult
from app.schemas.ingestion import PaginatedResponse
from app.schemas.intelligence import (
    EventDetail,
    EventDocumentRead,
    EventRead,
    SentimentDistribution,
)

router = APIRouter(tags=["Events & Sentiment"])


@router.get(
    "/events",
    response_model=PaginatedResponse[EventRead],
    summary="List clustered financial events",
)
def list_events(
    event_type: str | None = Query(default=None, max_length=64),
    company_id: int | None = Query(default=None, ge=1),
    event_status: str | None = Query(default=None, alias="status", max_length=32),
    q: str | None = Query(default=None, max_length=200),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    sort: str = Query(default="recent", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EventRead]:
    """Return paginated canonical financial events with filtering and sorting."""
    filters = []
    if event_type:
        filters.append(Event.event_type == event_type.strip().lower())
    if company_id is not None:
        filters.append(Event.primary_company_id == company_id)
    if event_status:
        filters.append(Event.status == event_status.strip().lower())
    if q:
        pattern = f"%{q.strip()}%"
        filters.append(or_(Event.title.ilike(pattern), Event.description.ilike(pattern)))
    if since is not None:
        filters.append(Event.first_reported_at >= since)
    if until is not None:
        filters.append(Event.first_reported_at <= until)

    total = db.scalar(select(func.count(Event.id)).where(*filters)) or 0
    order_clause = (
        desc(Event.importance_score)
        if sort.lower() == "importance"
        else desc(Event.last_updated_at)
    )
    rows = db.scalars(
        select(Event)
        .where(*filters)
        .order_by(order_clause, desc(Event.id))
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


@router.get("/events/{event_id}", response_model=EventDetail, summary="Get event detail")
def get_event(event_id: int, db: Session = Depends(get_db)) -> EventDetail:
    """Return canonical event details with all linked publisher documents."""
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Event {event_id} not found.",
        )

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


@router.get(
    "/sentiment/overview",
    response_model=SentimentDistribution,
    summary="Overall document sentiment overview",
)
def sentiment_overview(
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> SentimentDistribution:
    """Aggregate document-level sentiment distribution across ingested documents."""
    filters: list[ColumnElement[bool]] = [SentimentResult.company_id.is_(None)]
    if since is not None:
        filters.append(SentimentResult.analyzed_at >= since)
    if until is not None:
        filters.append(SentimentResult.analyzed_at <= until)

    rows = db.scalars(
        select(SentimentResult).where(*filters).order_by(SentimentResult.analyzed_at.asc())
    ).all()
    return _build_sentiment_distribution(rows)
