"""Strict citation validation against stored Phase 2 documents and Phase 4 chunks.

Never fabricates citations or silently replaces invalid citations with another document.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.knowledge import DocumentChunk


@dataclass(frozen=True)
class CitationInput:
    """Citation reference submitted for strict provenance validation."""

    citation_id: str
    document_id: int
    chunk_id: int
    source_url: str | None = None
    content_type: str | None = None


@dataclass(frozen=True)
class ValidatedCitation:
    """Verified citation enriched exclusively from stored database records."""

    citation_id: str
    document_id: int
    chunk_id: int
    title: str
    publisher: str
    source_url: str
    published_at: datetime | None
    retrieved_at: datetime
    content_type: str
    source_completeness: str
    chunk_index: int


@dataclass(frozen=True)
class CitationValidationItem:
    """Per-citation pass/fail validation result with explicit error reasons."""

    citation_id: str
    document_id: int
    chunk_id: int
    is_valid: bool
    errors: tuple[str, ...]
    citation: ValidatedCitation | None = None


@dataclass(frozen=True)
class CitationValidationReport:
    """Aggregate report over a batch of citation checks."""

    total_checked: int
    valid_count: int
    invalid_count: int
    validity_rate: float
    results: tuple[CitationValidationItem, ...]


def validate_citations(
    session: Session,
    citations: list[CitationInput],
) -> CitationValidationReport:
    """Validate every citation strictly against persisted Document and DocumentChunk rows."""
    if not citations:
        return CitationValidationReport(
            total_checked=0,
            valid_count=0,
            invalid_count=0,
            validity_rate=1.0,
            results=(),
        )

    # Batch-fetch all referenced documents and chunks in 2 queries (eliminates N+1 RTTs).
    doc_ids = list({item.document_id for item in citations})
    chunk_ids = list({item.chunk_id for item in citations})
    docs_by_id = {
        doc.id: doc
        for doc in session.scalars(select(Document).where(Document.id.in_(doc_ids))).all()
    }
    chunks_by_id = {
        chunk.id: chunk
        for chunk in session.scalars(
            select(DocumentChunk).where(DocumentChunk.id.in_(chunk_ids))
        ).all()
    }

    results: list[CitationValidationItem] = []
    valid_count = 0

    for item in citations:
        errors: list[str] = []
        doc = docs_by_id.get(item.document_id)
        chunk = chunks_by_id.get(item.chunk_id)

        if doc is None:
            errors.append(f"Document {item.document_id} does not exist.")
        if chunk is None:
            errors.append(f"Chunk {item.chunk_id} does not exist.")
        if doc is not None and chunk is not None and chunk.document_id != doc.id:
            errors.append(
                f"Chunk {item.chunk_id} belongs to document {chunk.document_id}, "
                f"not document {doc.id}."
            )

        if doc is not None:
            if not doc.original_url or not doc.original_url.startswith(("http://", "https://")):
                errors.append("Document missing valid HTTP(S) original source URL.")
            elif item.source_url and item.source_url.strip() != doc.original_url.strip():
                errors.append("Supplied source_url does not match stored document original_url.")
            if not doc.publisher or not doc.publisher.strip():
                errors.append("Document missing publisher attribution.")

        if chunk is not None:
            if not chunk.chunk_text or not chunk.chunk_text.strip():
                errors.append("Chunk text is empty or ineligible for citation.")
            if doc is not None and chunk.content_type not in (
                "metadata_only",
                "snippet_only",
                "permitted_full_text",
            ):
                errors.append(f"Unsupported chunk content_type '{chunk.content_type}'.")
            if item.content_type and item.content_type != chunk.content_type:
                errors.append(
                    f"Supplied content_type '{item.content_type}' mismatches stored "
                    f"'{chunk.content_type}'."
                )

        if errors or doc is None or chunk is None:
            results.append(
                CitationValidationItem(
                    citation_id=item.citation_id,
                    document_id=item.document_id,
                    chunk_id=item.chunk_id,
                    is_valid=False,
                    errors=tuple(errors),
                    citation=None,
                )
            )
            continue

        valid_count += 1
        results.append(
            CitationValidationItem(
                citation_id=item.citation_id,
                document_id=doc.id,
                chunk_id=chunk.id,
                is_valid=True,
                errors=(),
                citation=ValidatedCitation(
                    citation_id=item.citation_id,
                    document_id=doc.id,
                    chunk_id=chunk.id,
                    title=doc.title,
                    publisher=doc.publisher,
                    source_url=doc.original_url,
                    published_at=doc.published_at,
                    retrieved_at=doc.ingested_at,
                    content_type=chunk.content_type,
                    source_completeness=doc.content_completeness,
                    chunk_index=chunk.chunk_index,
                ),
            )
        )

    total = len(citations)
    return CitationValidationReport(
        total_checked=total,
        valid_count=valid_count,
        invalid_count=total - valid_count,
        validity_rate=round(valid_count / total, 4) if total > 0 else 1.0,
        results=tuple(results),
    )
