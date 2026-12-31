"""Public API endpoints for Phase 5 Advanced RAG, evidence, contradictions, and citations."""

from dataclasses import asdict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, extract_client_ip
from app.db.session import get_db
from app.knowledge.embeddings.factory import build_embedding_provider
from app.knowledge.retrieval.schemas import RetrievalFilters
from app.rag.citations.validator import (
    CitationInput,
    CitationValidationReport,
    validate_citations,
)
from app.rag.evidence.contradictions import ClaimDocument, detect_contradictions
from app.rag.observability import global_rag_metrics
from app.rag.query_understanding.service import PreparedAdvancedQuery, understand_query
from app.rag.reranking.weights import RerankWeights
from app.rag.retrieval_pipeline import RagPipelineResult, run_rag_pipeline
from app.schemas.rag import (
    CitationsValidateRequest,
    CitationValidationItemRead,
    CitationValidationResponse,
    ContradictionCandidateRead,
    ContradictionsDetectRequest,
    CorroborationRead,
    EventCorroborationGroupRead,
    PreparedAdvancedQueryRead,
    RagPipelineResponse,
    RagQueryRequest,
    RagStatusResponse,
    SelectedEvidenceRead,
    StageTimingsRead,
    SubQueryRead,
    SufficiencyRead,
    ValidatedCitationRead,
)

router = APIRouter(prefix="/rag", tags=["Advanced RAG & Evidence"])

_rag_limiters: dict[int, SlidingWindowLimiter] = {}


def _enforce_rag_limit(request: Request, settings: Settings) -> None:
    if not settings.rate_limit_enabled:
        return
    limit = settings.rag_rate_limit_per_minute
    limiter = _rag_limiters.get(limit)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=limit, window_seconds=60)
        _rag_limiters[limit] = limiter
    client_ip = extract_client_ip(request, settings.trusted_proxy_count)
    allowed, retry_after = limiter.allow(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"RAG endpoint rate limit exceeded. Retry after {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


def _to_prepared_read(prepared: PreparedAdvancedQuery) -> PreparedAdvancedQueryRead:
    return PreparedAdvancedQueryRead(
        original_query=prepared.original_query,
        normalized_query=prepared.normalized_query,
        primary_intent=prepared.intent.primary_intent,
        secondary_intents=list(prepared.intent.secondary_intents),
        matched_signals=list(prepared.intent.matched_signals),
        resolved_company_ids=list(prepared.resolved_company_ids),
        resolved_tickers=list(prepared.resolved_tickers),
        ambiguous_entities=list(prepared.ambiguous_entities),
        detected_event_types=list(prepared.detected_event_types),
        source_hints=list(prepared.source_hints),
        temporal_period_label=prepared.temporal.period_label,
        since=prepared.merged_filters.since,
        until=prepared.merged_filters.until,
        subqueries=[
            SubQueryRead(
                subquery_id=sq.subquery_id,
                query_text=sq.query_text,
                parent_query=sq.parent_query,
                company_id=sq.company_id,
                company_label=sq.company_label,
                aspect=sq.aspect,
            )
            for sq in prepared.subqueries
        ],
    )


def _to_citation_response(report: CitationValidationReport) -> CitationValidationResponse:
    return CitationValidationResponse(
        total_checked=report.total_checked,
        valid_count=report.valid_count,
        invalid_count=report.invalid_count,
        validity_rate=report.validity_rate,
        results=[
            CitationValidationItemRead(
                citation_id=item.citation_id,
                document_id=item.document_id,
                chunk_id=item.chunk_id,
                is_valid=item.is_valid,
                errors=list(item.errors),
                citation=(
                    ValidatedCitationRead(**asdict(item.citation))
                    if item.citation is not None
                    else None
                ),
            )
            for item in report.results
        ],
    )


def _to_pipeline_response(result: RagPipelineResult) -> RagPipelineResponse:
    assert result.corroboration is not None
    assert result.citation_validation is not None
    assert result.sufficiency is not None
    corr = result.corroboration
    suff = result.sufficiency
    return RagPipelineResponse(
        query_understanding=_to_prepared_read(result.query_understanding),
        retrieval_mode=result.retrieval_mode,
        degraded=result.degraded,
        degraded_reason=result.degraded_reason,
        candidate_count=result.candidate_count,
        evidence=[
            SelectedEvidenceRead(
                evidence_id=item.evidence_id,
                document_id=item.document_id,
                chunk_id=item.chunk_id,
                chunk_index=item.chunk_index,
                title=item.title,
                chunk_text=item.chunk_text,
                company_ids=list(item.company_ids),
                event_ids=list(item.event_ids),
                publisher=item.publisher,
                source_name=item.source_name,
                original_url=item.original_url,
                published_at=item.published_at,  # type: ignore[arg-type]
                ingested_at=item.ingested_at,  # type: ignore[arg-type]
                content_type=item.content_type,
                source_completeness=item.source_completeness,
                retrieval_score=item.retrieval_score,
                dense_score=item.dense_score,
                dense_rank=item.dense_rank,
                sparse_score=item.sparse_score,
                sparse_rank=item.sparse_rank,
                rerank_score=item.rerank_score,
                rerank_components=item.rerank_components,
                relevance_explanation=item.relevance_explanation,
                preserves_contradiction=item.preserves_contradiction,
            )
            for item in result.selected_evidence
        ],
        corroboration=CorroborationRead(
            label=corr.label,
            total_documents=corr.total_documents,
            distinct_publishers=corr.distinct_publishers,
            independent_source_estimate=corr.independent_source_estimate,
            syndicated_count=corr.syndicated_count,
            event_groups=[
                EventCorroborationGroupRead(
                    event_id=g.event_id,
                    publishers=list(g.publishers),
                    document_ids=list(g.document_ids),
                    has_possible_syndication=g.has_possible_syndication,
                )
                for g in corr.event_groups
            ],
            explanation=corr.explanation,
        ),
        contradictions=[
            ContradictionCandidateRead(**asdict(c)) for c in result.contradictions
        ],
        citation_validation=_to_citation_response(result.citation_validation),
        sufficiency=SufficiencyRead(
            status=suff.status,
            score=suff.score,
            explanation=suff.explanation,
            missing_information=list(suff.missing_information),
            limitations=list(suff.limitations),
        ),
        timings=StageTimingsRead(
            query_preparation_ms=result.timings.query_preparation_ms,
            dense_retrieval_ms=result.timings.dense_retrieval_ms,
            sparse_retrieval_ms=result.timings.sparse_retrieval_ms,
            fusion_ms=result.timings.fusion_ms,
            reranking_ms=result.timings.reranking_ms,
            evidence_selection_ms=result.timings.evidence_selection_ms,
            citation_validation_ms=result.timings.citation_validation_ms,
            contradiction_detection_ms=result.timings.contradiction_detection_ms,
            total_ms=result.timings.total_ms,
        ),
    )


def _execute_rag(
    payload: RagQueryRequest,
    settings: Settings,
    db: Session,
) -> RagPipelineResult:
    filters = RetrievalFilters(
        company_ids=tuple(payload.company_ids),
        event_types=tuple(payload.event_types),
        source_names=tuple(payload.source_names),
        publishers=tuple(payload.publishers),
        since=payload.since,
        until=payload.until,
        content_types=tuple(payload.content_types),
    )
    provider = build_embedding_provider(settings)
    try:
        return run_rag_pipeline(
            db,
            query=payload.query,
            embedding_provider=provider,
            explicit_filters=filters,
            candidate_k=payload.candidate_k,
            evidence_limit=payload.evidence_limit,
            max_chunks_per_document=payload.max_chunks_per_document,
            rrf_k=payload.rrf_k or settings.rrf_k,
            dense_weight=settings.rrf_dense_weight,
            sparse_weight=settings.rrf_sparse_weight,
            dynamic_rrf=settings.rrf_dynamic_enabled,
            bm25_k1=settings.bm25_k1,
            bm25_b=settings.bm25_b,
            max_subqueries=settings.rag_max_subqueries,
            recent_days=settings.rag_recent_days,
            apply_inferred_company_filter=payload.infer_company_filter,
        )
    finally:
        provider.close()


@router.get("/status", response_model=RagStatusResponse, summary="Phase 5 RAG status & metrics")
def rag_status(settings: Settings = Depends(get_settings)) -> RagStatusResponse:
    """Return RAG readiness, weights, and in-process latency/request counters."""
    provider = build_embedding_provider(settings)
    try:
        configured, detail = provider.health_check()
    finally:
        provider.close()

    return RagStatusResponse(
        phase=settings.app_phase,
        llm_answer_generation_enabled=bool(settings.gemini_api_key.strip()),
        embedding_configured=configured,
        embedding_status_detail=detail,
        metrics=global_rag_metrics.snapshot(),
        rerank_weights=asdict(RerankWeights()),
    )


@router.post(
    "/query/prepare",
    response_model=PreparedAdvancedQueryRead,
    summary="Deterministic query understanding & decomposition",
)
def rag_prepare_query(
    payload: RagQueryRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> PreparedAdvancedQueryRead:
    """Classify intent, resolve entities, parse temporal bounds, and decompose subqueries."""
    _enforce_rag_limit(request, settings)
    filters = RetrievalFilters(
        company_ids=tuple(payload.company_ids),
        event_types=tuple(payload.event_types),
        source_names=tuple(payload.source_names),
        publishers=tuple(payload.publishers),
        since=payload.since,
        until=payload.until,
        content_types=tuple(payload.content_types),
    )
    prepared = understand_query(
        db,
        payload.query,
        explicit_filters=filters,
        recent_days=settings.rag_recent_days,
        max_subqueries=settings.rag_max_subqueries,
        apply_inferred_company_filter=payload.infer_company_filter,
    )
    return _to_prepared_read(prepared)


@router.post(
    "/retrieve",
    response_model=RagPipelineResponse,
    summary="Multi-stage RAG retrieval, reranking, evidence, citations & sufficiency",
)
def rag_retrieve(
    payload: RagQueryRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> RagPipelineResponse:
    """Run full Phase 5 RAG evidence pipeline without generating an LLM answer."""
    _enforce_rag_limit(request, settings)
    return _to_pipeline_response(_execute_rag(payload, settings, db))


@router.post(
    "/evidence/select",
    response_model=RagPipelineResponse,
    summary="Select diverse, citation-validated evidence for a query",
)
def rag_select_evidence(
    payload: RagQueryRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> RagPipelineResponse:
    """Return curated evidence items with corroboration, contradictions, and sufficiency."""
    _enforce_rag_limit(request, settings)
    return _to_pipeline_response(_execute_rag(payload, settings, db))


@router.post(
    "/citations/validate",
    response_model=CitationValidationResponse,
    summary="Strictly validate citations against stored documents and chunks",
)
def rag_validate_citations(
    payload: CitationsValidateRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
) -> CitationValidationResponse:
    """Verify every citation maps to an existing eligible Document and DocumentChunk."""
    _enforce_rag_limit(request, settings)
    inputs = [
        CitationInput(
            citation_id=item.citation_id,
            document_id=item.document_id,
            chunk_id=item.chunk_id,
            source_url=item.source_url,
            content_type=item.content_type,
        )
        for item in payload.citations
    ]
    return _to_citation_response(validate_citations(db, inputs))


@router.post(
    "/contradictions/detect",
    response_model=list[ContradictionCandidateRead],
    summary="Detect potential numeric and directional contradictions across claims",
)
def rag_detect_contradictions(
    payload: ContradictionsDetectRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
) -> list[ContradictionCandidateRead]:
    """Compare supplied claims pairwise without claiming which source is correct."""
    _enforce_rag_limit(request, settings)
    docs = [
        ClaimDocument(
            document_id=item.document_id,
            chunk_id=item.chunk_id,
            publisher=item.publisher,
            published_at=item.published_at,
            text=item.text,
            company_ids=tuple(item.company_ids),
        )
        for item in payload.claims
    ]
    findings = detect_contradictions(docs, relative_tolerance=payload.relative_tolerance)
    return [ContradictionCandidateRead(**asdict(f)) for f in findings]
