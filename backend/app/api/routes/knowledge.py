"""Public endpoints for Phase 4 knowledge-base indexing and hybrid retrieval."""

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, extract_client_ip
from app.db.session import get_db
from app.knowledge.embeddings.exceptions import (
    EmbeddingConfigError,
    EmbeddingError,
    EmbeddingQuotaError,
)
from app.knowledge.embeddings.factory import build_embedding_provider
from app.knowledge.pipeline import KnowledgeBasePipeline, global_knowledge_lock
from app.knowledge.query import PreparedQuery, prepare_query
from app.knowledge.retrieval.dense import search_dense
from app.knowledge.retrieval.hybrid import search_hybrid
from app.knowledge.retrieval.schemas import RetrievalFilters, RetrievalResponseData
from app.knowledge.retrieval.sparse import search_sparse_bm25
from app.models.document import Document
from app.models.knowledge import Bm25Posting, Bm25Term, DocumentChunk, EmbeddingCache
from app.schemas.ingestion import PaginatedResponse
from app.schemas.knowledge import (
    DocumentChunkRead,
    KnowledgeIndexRequest,
    KnowledgeIndexResponse,
    KnowledgeStatusResponse,
    PreparedQueryMeta,
    RetrievalHitRead,
    RetrievalRequest,
    RetrievalResponse,
)

router = APIRouter(tags=["Knowledge Base & Retrieval"])

_index_limiters: dict[int, SlidingWindowLimiter] = {}
_retrieval_limiters: dict[int, SlidingWindowLimiter] = {}


def _enforce_rate_limit(
    request: Request,
    settings: Settings,
    buckets: dict[int, SlidingWindowLimiter],
    limit: int,
    label: str,
) -> None:
    if not settings.rate_limit_enabled:
        return
    limiter = buckets.get(limit)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=limit, window_seconds=60)
        buckets[limit] = limiter
    client_ip = extract_client_ip(request, settings.trusted_proxy_count)
    allowed, retry_after = limiter.allow(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"{label} rate limit exceeded. Retry after {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


def _to_retrieval_filters(payload: RetrievalRequest) -> RetrievalFilters:
    return RetrievalFilters(
        company_ids=tuple(payload.company_ids),
        event_types=tuple(payload.event_types),
        source_names=tuple(payload.source_names),
        publishers=tuple(payload.publishers),
        since=payload.since,
        until=payload.until,
        content_types=tuple(payload.content_types),
    )


def _to_retrieval_response(
    data: RetrievalResponseData,
    prepared: PreparedQuery,
) -> RetrievalResponse:
    return RetrievalResponse(
        query=data.query,
        mode=data.mode,
        total_returned=len(data.hits),
        latency_ms=data.latency_ms,
        degraded=data.degraded,
        degraded_reason=data.degraded_reason,
        query_analysis=PreparedQueryMeta(
            resolved_company_ids=list(prepared.resolved_company_ids),
            ambiguous_entities=list(prepared.ambiguous_entities),
            detected_event_types=list(prepared.detected_event_types),
            source_hints=list(prepared.source_hints),
            inferred_since=prepared.since,
            inferred_until=prepared.until,
        ),
        backend_info=data.backend_info,
        hits=[
            RetrievalHitRead(
                chunk_id=hit.provenance.chunk_id,
                document_id=hit.provenance.document_id,
                chunk_index=hit.provenance.chunk_index,
                chunking_version=hit.provenance.chunking_version,
                chunk_text=hit.provenance.chunk_text,
                content_type=hit.provenance.content_type,
                content_start_offset=hit.provenance.content_start_offset,
                content_end_offset=hit.provenance.content_end_offset,
                title=hit.provenance.title,
                publisher=hit.provenance.publisher,
                source_name=hit.provenance.source_name,
                original_url=hit.provenance.original_url,
                published_at=hit.provenance.published_at,
                ingested_at=hit.provenance.ingested_at,
                score=hit.score,
                dense_score=hit.dense_score,
                dense_rank=hit.dense_rank,
                sparse_score=hit.sparse_score,
                sparse_rank=hit.sparse_rank,
                matched_terms=list(hit.matched_terms),
            )
            for hit in data.hits
        ],
    )


@router.get(
    "/knowledge/status",
    response_model=KnowledgeStatusResponse,
    summary="Knowledge-base and embedding status",
)
def knowledge_status(
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> KnowledgeStatusResponse:
    """Return aggregate chunk, embedding cache, BM25 index, and provider status."""
    provider = build_embedding_provider(settings)
    try:
        configured, detail = provider.health_check()
    finally:
        provider.close()

    chunks_total = db.scalar(select(func.count(DocumentChunk.id))) or 0
    chunks_embedded = (
        db.scalar(
            select(func.count(DocumentChunk.id)).where(
                DocumentChunk.embedding_status == "completed"
            )
        )
        or 0
    )
    chunks_pending = (
        db.scalar(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.embedding_status == "pending")
        )
        or 0
    )
    chunks_failed = (
        db.scalar(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.embedding_status == "failed")
        )
        or 0
    )
    cache_entries = db.scalar(select(func.count(EmbeddingCache.id))) or 0
    bm25_terms = db.scalar(select(func.count(Bm25Term.term))) or 0
    bm25_postings = db.scalar(select(func.count(Bm25Posting.chunk_id))) or 0

    return KnowledgeStatusResponse(
        chunking_version=settings.chunking_version,
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model,
        embedding_dimensions=settings.embedding_dimensions,
        embedding_configured=configured,
        embedding_status_detail=detail,
        is_indexing=global_knowledge_lock.is_running(),
        chunks_total=chunks_total,
        chunks_embedded=chunks_embedded,
        chunks_pending=chunks_pending,
        chunks_failed=chunks_failed,
        embedding_cache_entries=cache_entries,
        bm25_unique_terms=bm25_terms,
        bm25_postings_total=bm25_postings,
    )


@router.get(
    "/knowledge/documents/{document_id}/chunks",
    response_model=PaginatedResponse[DocumentChunkRead],
    summary="List chunks for a document",
)
def get_document_chunks(
    document_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[DocumentChunkRead]:
    """Return ordered, provenance-tagged chunks for a single document."""
    if db.get(Document, document_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Document {document_id} not found.",
        )

    total = (
        db.scalar(
            select(func.count(DocumentChunk.id)).where(DocumentChunk.document_id == document_id)
        )
        or 0
    )
    rows = db.scalars(
        select(DocumentChunk)
        .where(DocumentChunk.document_id == document_id)
        .order_by(DocumentChunk.chunking_version.desc(), DocumentChunk.chunk_index.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return PaginatedResponse(
        items=[
            DocumentChunkRead(
                id=chunk.id,
                document_id=chunk.document_id,
                chunk_index=chunk.chunk_index,
                chunking_version=chunk.chunking_version,
                chunk_text=chunk.chunk_text,
                chunk_hash=chunk.chunk_hash,
                token_count=chunk.token_count,
                character_count=chunk.character_count,
                content_type=chunk.content_type,
                content_start_offset=chunk.content_start_offset,
                content_end_offset=chunk.content_end_offset,
                embedding_model=chunk.embedding_model,
                embedding_dimensions=chunk.embedding_dimensions,
                embedding_status=chunk.embedding_status,
                embedding_error=chunk.embedding_error,
                updated_at=chunk.updated_at,
            )
            for chunk in rows
        ],
        total=total,
        page=page,
        page_size=page_size,
        has_next=(page * page_size) < total,
    )


@router.post(
    "/knowledge/index",
    response_model=KnowledgeIndexResponse,
    summary="Build chunks, BM25 postings, and cached embeddings (bounded)",
)
def index_knowledge_base(
    payload: KnowledgeIndexRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> KnowledgeIndexResponse:
    """Trigger bounded, overlap-guarded knowledge-base indexing."""
    _enforce_rate_limit(
        request,
        settings,
        _index_limiters,
        settings.knowledge_index_rate_limit_per_minute,
        "Knowledge indexing",
    )

    with global_knowledge_lock.try_acquire() as acquired:
        if not acquired:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A knowledge-base indexing job is already running.",
            )

        provider = build_embedding_provider(settings)
        try:
            pipeline = KnowledgeBasePipeline(
                embedding_provider=provider,
                chunking_version=settings.chunking_version,
                target_tokens=settings.chunk_target_tokens,
                overlap_tokens=settings.chunk_overlap_tokens,
                max_tokens=settings.chunk_max_tokens,
                embedding_batch_size=settings.embedding_batch_size,
            )
            stats = pipeline.run(
                db,
                batch_size=payload.batch_size,
                document_ids=payload.document_ids or None,
                retry_failed=payload.retry_failed,
                force=payload.force,
                dry_run=payload.dry_run,
                embed=(payload.embed and not payload.dry_run),
            )
            return KnowledgeIndexResponse(
                dry_run=stats.dry_run,
                chunking_version=settings.chunking_version,
                embedding_model=settings.embedding_model,
                embedding_dimensions=settings.embedding_dimensions,
                documents_selected=stats.documents_selected,
                documents_processed=stats.documents_processed,
                documents_skipped=stats.documents_skipped,
                chunks_created=stats.chunks_created,
                chunks_updated=stats.chunks_updated,
                cache_hits=stats.cache_hits,
                embeddings_generated=stats.embeddings_generated,
                embeddings_failed=stats.embeddings_failed,
                bm25_terms_indexed=stats.bm25_terms_indexed,
                errors=stats.errors,
            )
        finally:
            provider.close()


@router.post(
    "/retrieval/dense",
    response_model=RetrievalResponse,
    summary="Dense pgvector semantic retrieval",
)
def retrieval_dense(
    payload: RetrievalRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> RetrievalResponse:
    """Run cosine-similarity dense retrieval over embedded document chunks."""
    _enforce_rate_limit(
        request,
        settings,
        _retrieval_limiters,
        settings.retrieval_rate_limit_per_minute,
        "Retrieval",
    )
    prepared = prepare_query(
        db,
        payload.query,
        explicit_filters=_to_retrieval_filters(payload),
        apply_inferred_company_filter=payload.infer_company_filter,
    )
    provider = build_embedding_provider(settings)
    try:
        data = search_dense(
            db,
            query=prepared.raw_query,
            embedding_provider=provider,
            top_k=payload.top_k,
            filters=prepared.merged_filters,
        )
        return _to_retrieval_response(data, prepared)
    except (EmbeddingConfigError, EmbeddingQuotaError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except EmbeddingError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    finally:
        provider.close()


@router.post(
    "/retrieval/sparse",
    response_model=RetrievalResponse,
    summary="Genuine Okapi BM25 sparse retrieval",
)
def retrieval_sparse(
    payload: RetrievalRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> RetrievalResponse:
    """Run genuine SQL-backed Okapi BM25 keyword retrieval (not ts_rank)."""
    _enforce_rate_limit(
        request,
        settings,
        _retrieval_limiters,
        settings.retrieval_rate_limit_per_minute,
        "Retrieval",
    )
    prepared = prepare_query(
        db,
        payload.query,
        explicit_filters=_to_retrieval_filters(payload),
        apply_inferred_company_filter=payload.infer_company_filter,
    )
    data = search_sparse_bm25(
        db,
        query=prepared.raw_query,
        top_k=payload.top_k,
        filters=prepared.merged_filters,
        k1=settings.bm25_k1,
        b=settings.bm25_b,
    )
    return _to_retrieval_response(data, prepared)


@router.post(
    "/retrieval/hybrid",
    response_model=RetrievalResponse,
    summary="Hybrid dense + BM25 retrieval via Reciprocal Rank Fusion",
)
def retrieval_hybrid(
    payload: RetrievalRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> RetrievalResponse:
    """Combine dense and BM25 rankings using RRF with graceful degraded fallback."""
    _enforce_rate_limit(
        request,
        settings,
        _retrieval_limiters,
        settings.retrieval_rate_limit_per_minute,
        "Retrieval",
    )
    prepared = prepare_query(
        db,
        payload.query,
        explicit_filters=_to_retrieval_filters(payload),
        apply_inferred_company_filter=payload.infer_company_filter,
    )
    provider = build_embedding_provider(settings)
    try:
        data = search_hybrid(
            db,
            query=prepared.raw_query,
            embedding_provider=provider,
            top_k=payload.top_k,
            dense_candidates=payload.dense_candidates,
            sparse_candidates=payload.sparse_candidates,
            rrf_k=payload.rrf_k or settings.rrf_k,
            bm25_k1=settings.bm25_k1,
            bm25_b=settings.bm25_b,
            filters=prepared.merged_filters,
        )
        return _to_retrieval_response(data, prepared)
    finally:
        provider.close()
