"""Public endpoints for canonical companies, company news, events, and sentiment."""

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import ColumnElement, asc, desc, func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.intelligence.sentiment import SENTIMENT_DISCLAIMER
from app.models.company import Company, CompanyIdentifier
from app.models.document import Document
from app.models.intelligence import (
    DocumentEntity,
    DocumentProcessingState,
    Event,
    EventDocument,
    SentimentResult,
)
from app.schemas.ingestion import PaginatedResponse
from app.schemas.intelligence import (
    CompanyDetail,
    CompanyIdentifierRead,
    CompanyNewsItem,
    CompanyRead,
    EventRead,
    SentimentBucket,
    SentimentDistribution,
)

router = APIRouter(prefix="/companies", tags=["Companies"])


def _get_company_or_404(db: Session, company_id: int) -> Company:
    company = db.get(Company, company_id)
    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Company {company_id} not found.",
        )
    return company


@router.get(
    "",
    response_model=PaginatedResponse[CompanyRead],
    summary="List canonical companies",
)
def list_companies(
    q: str | None = Query(default=None, max_length=200),
    sector: str | None = Query(default=None, max_length=128),
    country_code: str | None = Query(default=None, max_length=16),
    exchange: str | None = Query(default=None, max_length=64),
    sort: str = Query(default="name", max_length=32),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CompanyRead]:
    """Search, filter, and paginate canonical companies."""
    stmt = select(Company)
    count_stmt = select(func.count(Company.id))

    if q:
        pattern = f"%{q.strip()}%"
        clause = or_(
            Company.canonical_name.ilike(pattern),
            Company.primary_ticker.ilike(pattern),
            Company.cik.ilike(pattern),
        )
        stmt = stmt.where(clause)
        count_stmt = count_stmt.where(clause)
    if sector:
        stmt = stmt.where(Company.sector.ilike(sector.strip()))
        count_stmt = count_stmt.where(Company.sector.ilike(sector.strip()))
    if country_code:
        code = country_code.strip().upper()
        stmt = stmt.where(Company.country_code == code)
        count_stmt = count_stmt.where(Company.country_code == code)
    if exchange:
        ex = exchange.strip().upper()
        stmt = stmt.where(func.upper(Company.exchange) == ex)
        count_stmt = count_stmt.where(func.upper(Company.exchange) == ex)

    order_map = {
        "name": asc(Company.canonical_name),
        "ticker": asc(Company.primary_ticker),
        "updated": desc(Company.updated_at),
    }
    order_clause = order_map.get(sort.lower(), asc(Company.canonical_name))

    total = db.scalar(count_stmt) or 0
    rows = db.scalars(
        stmt.order_by(order_clause).offset((page - 1) * page_size).limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[
            CompanyRead(
                id=c.id,
                canonical_name=c.canonical_name,
                legal_name=c.legal_name,
                primary_ticker=c.primary_ticker,
                exchange=c.exchange,
                country_code=c.country_code,
                industry=c.industry,
                sector=c.sector,
                cik=c.cik,
                isin=c.isin,
                website=c.website,
                description=c.description,
                updated_at=c.updated_at,
            )
            for c in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get("/{company_id}", response_model=CompanyDetail, summary="Get company profile")
def get_company(company_id: int, db: Session = Depends(get_db)) -> CompanyDetail:
    """Return canonical company details and all linked identifiers/aliases."""
    company = _get_company_or_404(db, company_id)
    identifiers = db.scalars(
        select(CompanyIdentifier)
        .where(CompanyIdentifier.company_id == company.id)
        .order_by(CompanyIdentifier.identifier_type, CompanyIdentifier.identifier_value)
    ).all()
    return CompanyDetail(
        id=company.id,
        canonical_name=company.canonical_name,
        legal_name=company.legal_name,
        primary_ticker=company.primary_ticker,
        exchange=company.exchange,
        country_code=company.country_code,
        industry=company.industry,
        sector=company.sector,
        cik=company.cik,
        isin=company.isin,
        website=company.website,
        description=company.description,
        updated_at=company.updated_at,
        identifiers=[
            CompanyIdentifierRead(
                id=ident.id,
                identifier_type=ident.identifier_type,
                identifier_value=ident.identifier_value,
                source=ident.source,
                confidence=ident.confidence,
            )
            for ident in identifiers
        ],
    )


@router.get(
    "/{company_id}/news",
    response_model=PaginatedResponse[CompanyNewsItem],
    summary="List documents mentioning a company",
)
def get_company_news(
    company_id: int,
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[CompanyNewsItem]:
    """Return paginated news documents resolved to this company."""
    _get_company_or_404(db, company_id)

    base_filter = [
        DocumentEntity.company_id == company_id,
        DocumentEntity.resolution_status == "resolved",
    ]
    if since is not None:
        base_filter.append(Document.published_at >= since)
    if until is not None:
        base_filter.append(Document.published_at <= until)

    total = (
        db.scalar(
            select(func.count(func.distinct(Document.id)))
            .join(DocumentEntity, DocumentEntity.document_id == Document.id)
            .where(*base_filter)
        )
        or 0
    )

    rows = db.execute(
        select(Document, DocumentEntity, DocumentProcessingState)
        .join(DocumentEntity, DocumentEntity.document_id == Document.id)
        .outerjoin(
            DocumentProcessingState, DocumentProcessingState.document_id == Document.id
        )
        .where(*base_filter)
        .order_by(desc(Document.published_at), desc(DocumentEntity.relevance_score))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        CompanyNewsItem(
            document_id=doc.id,
            title=doc.title,
            publisher=doc.publisher,
            original_url=doc.original_url,
            published_at=doc.published_at,
            content_completeness=doc.content_completeness,
            relevance_score=ent.relevance_score,
            confidence=ent.confidence,
            is_primary_company=ent.is_primary_company,
            summary_text=state.summary_text if state else None,
            summary_type=state.summary_type if state else None,
        )
        for doc, ent, state in rows
    ]
    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get(
    "/{company_id}/events",
    response_model=PaginatedResponse[EventRead],
    summary="List financial events for a company",
)
def get_company_events(
    company_id: int,
    event_type: str | None = Query(default=None, max_length=64),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[EventRead]:
    """Return canonical financial events where this company is the primary company."""
    _get_company_or_404(db, company_id)

    filters = [Event.primary_company_id == company_id]
    if event_type:
        filters.append(Event.event_type == event_type.strip().lower())
    if since is not None:
        filters.append(Event.first_reported_at >= since)
    if until is not None:
        filters.append(Event.first_reported_at <= until)

    total = db.scalar(select(func.count(Event.id)).where(*filters)) or 0
    events = db.scalars(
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
            .where(EventDocument.event_id.in_([e.id for e in events] or [-1]))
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
            for e in events
        ],
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get(
    "/{company_id}/sentiment",
    response_model=SentimentDistribution,
    summary="Get sentiment distribution for a company",
)
def get_company_sentiment(
    company_id: int,
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    db: Session = Depends(get_db),
) -> SentimentDistribution:
    """Aggregate company-specific sentiment scores with daily buckets."""
    _get_company_or_404(db, company_id)

    filters: list[ColumnElement[bool]] = [SentimentResult.company_id == company_id]
    if since is not None:
        filters.append(SentimentResult.analyzed_at >= since)
    if until is not None:
        filters.append(SentimentResult.analyzed_at <= until)

    rows = db.scalars(
        select(SentimentResult).where(*filters).order_by(SentimentResult.analyzed_at.asc())
    ).all()
    return _build_sentiment_distribution(rows)


def _build_sentiment_distribution(rows: Sequence[SentimentResult]) -> SentimentDistribution:
    items: list[SentimentResult] = list(rows)
    if not items:
        return SentimentDistribution(
            total=0,
            positive=0,
            negative=0,
            neutral=0,
            average_positive_score=0.0,
            average_negative_score=0.0,
            average_neutral_score=0.0,
            analysis_method="financial_lexicon",
            model_version="finnews-lexicon-v1",
            disclaimer=SENTIMENT_DISCLAIMER,
            timeline=[],
        )

    pos = sum(1 for r in items if r.sentiment_label == "positive")
    neg = sum(1 for r in items if r.sentiment_label == "negative")
    neu = sum(1 for r in items if r.sentiment_label == "neutral")
    total = len(items)

    buckets: dict[str, dict[str, int]] = defaultdict(
        lambda: {"positive": 0, "negative": 0, "neutral": 0}
    )
    for row in items:
        day_key = row.analyzed_at.date().isoformat()
        buckets[day_key][row.sentiment_label] += 1

    timeline = [
        SentimentBucket(
            date=day,
            positive=counts["positive"],
            negative=counts["negative"],
            neutral=counts["neutral"],
        )
        for day, counts in sorted(buckets.items())
    ]

    latest = items[-1]
    return SentimentDistribution(
        total=total,
        positive=pos,
        negative=neg,
        neutral=neu,
        average_positive_score=round(sum(r.positive_score for r in items) / total, 4),
        average_negative_score=round(sum(r.negative_score for r in items) / total, 4),
        average_neutral_score=round(sum(r.neutral_score for r in items) / total, 4),
        analysis_method=latest.analysis_method,
        model_version=latest.model_version,
        disclaimer=SENTIMENT_DISCLAIMER,
        timeline=timeline,
    )
