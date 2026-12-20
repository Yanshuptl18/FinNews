"""Public endpoints for normalized financial news and regulatory filings."""

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.data_source import DataSource
from app.models.document import Document
from app.schemas.ingestion import DocumentDetail, DocumentSummary, PaginatedResponse

router = APIRouter(prefix="/news", tags=["News"])


@router.get(
    "",
    response_model=PaginatedResponse[DocumentSummary],
    summary="List normalized financial documents",
)
def list_news(
    source: str | None = Query(default=None, max_length=64),
    document_type: str | None = Query(default=None, max_length=64),
    publisher: str | None = Query(default=None, max_length=255),
    completeness: str | None = Query(default=None, max_length=32),
    q: str | None = Query(default=None, max_length=200),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentSummary]:
    """Return paginated, filterable financial articles, releases, and filing metadata."""
    if completeness and completeness not in (
        "metadata_only",
        "snippet_only",
        "permitted_full_text",
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid completeness filter '{completeness}'.",
        )

    stmt = select(Document, DataSource.name).join(DataSource, Document.source_id == DataSource.id)
    count_stmt = select(func.count(Document.id)).join(
        DataSource, Document.source_id == DataSource.id
    )

    if source:
        clean_source = source.strip().lower()
        stmt = stmt.where(DataSource.name == clean_source)
        count_stmt = count_stmt.where(DataSource.name == clean_source)
    if document_type:
        stmt = stmt.where(Document.document_type == document_type.strip().lower())
        count_stmt = count_stmt.where(Document.document_type == document_type.strip().lower())
    if publisher:
        pattern = f"%{publisher.strip()}%"
        stmt = stmt.where(Document.publisher.ilike(pattern))
        count_stmt = count_stmt.where(Document.publisher.ilike(pattern))
    if completeness:
        stmt = stmt.where(Document.content_completeness == completeness)
        count_stmt = count_stmt.where(Document.content_completeness == completeness)
    if q:
        pattern = f"%{q.strip()}%"
        search_clause = or_(
            Document.title.ilike(pattern),
            Document.snippet.ilike(pattern),
            Document.publisher.ilike(pattern),
        )
        stmt = stmt.where(search_clause)
        count_stmt = count_stmt.where(search_clause)
    if since is not None:
        stmt = stmt.where(Document.published_at >= since)
        count_stmt = count_stmt.where(Document.published_at >= since)
    if until is not None:
        stmt = stmt.where(Document.published_at <= until)
        count_stmt = count_stmt.where(Document.published_at <= until)

    total = db.scalar(count_stmt) or 0
    rows = db.execute(
        stmt.order_by(desc(Document.published_at), desc(Document.ingested_at), desc(Document.id))
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        DocumentSummary(
            id=doc.id,
            source_id=doc.source_id,
            source_name=source_name,
            external_id=doc.external_id,
            document_type=doc.document_type,
            title=doc.title,
            description=doc.description,
            snippet=doc.snippet,
            original_url=doc.original_url,
            canonical_url=doc.canonical_url,
            publisher=doc.publisher,
            language=doc.language,
            published_at=doc.published_at,
            ingested_at=doc.ingested_at,
            content_completeness=doc.content_completeness,
            content_hash=doc.content_hash,
        )
        for doc, source_name in rows
    ]

    return PaginatedResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.get(
    "/{document_id}",
    response_model=DocumentDetail,
    summary="Get normalized document detail",
)
def get_news_document(
    document_id: int,
    db: Session = Depends(get_db),
) -> DocumentDetail:
    """Return full stored provenance and permitted metadata for a document."""
    row = db.execute(
        select(Document, DataSource.name)
        .join(DataSource, Document.source_id == DataSource.id)
        .where(Document.id == document_id)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found.",
        )

    doc, source_name = row
    return DocumentDetail(
        id=doc.id,
        source_id=doc.source_id,
        source_name=source_name,
        external_id=doc.external_id,
        document_type=doc.document_type,
        title=doc.title,
        description=doc.description,
        snippet=doc.snippet,
        original_url=doc.original_url,
        canonical_url=doc.canonical_url,
        publisher=doc.publisher,
        language=doc.language,
        published_at=doc.published_at,
        ingested_at=doc.ingested_at,
        content_completeness=doc.content_completeness,
        content_hash=doc.content_hash,
        permitted_content=doc.permitted_content,
        license_metadata=doc.license_metadata,
        metadata=doc.extra_metadata,
        updated_at=doc.updated_at,
        created_at=doc.created_at,
    )
