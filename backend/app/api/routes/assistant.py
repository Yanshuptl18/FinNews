"""Public API endpoints for Phase 6 grounded cloud-LLM research assistant."""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import SlidingWindowLimiter, extract_client_ip
from app.db.session import get_db
from app.knowledge.retrieval.schemas import RetrievalFilters
from app.llm.cache.response_cache import LLMResponseCache
from app.llm.factory import build_llm_provider
from app.llm.health import build_llm_health_snapshot
from app.llm.observability import global_llm_metrics
from app.llm.quota.manager import QuotaManager
from app.llm.service import AssistantService
from app.schemas.assistant import (
    AssistantAnswerRequest,
    AssistantAnswerResponse,
    AssistantQuotaResponse,
    AssistantStatusResponse,
    TokenUsageRead,
)

router = APIRouter(prefix="/assistant", tags=["AI Research Assistant"])

_assistant_limiters: dict[int, SlidingWindowLimiter] = {}
_quota_manager: QuotaManager | None = None
_response_cache: LLMResponseCache | None = None


def get_quota_manager(settings: Settings = Depends(get_settings)) -> QuotaManager:
    global _quota_manager
    if _quota_manager is None:
        _quota_manager = QuotaManager(
            max_requests_per_minute=settings.llm_max_requests_per_minute,
            max_requests_per_day=settings.llm_max_requests_per_day,
            cooldown_seconds=settings.llm_cooldown_seconds,
        )
    return _quota_manager


def get_response_cache(settings: Settings = Depends(get_settings)) -> LLMResponseCache:
    global _response_cache
    if _response_cache is None:
        _response_cache = LLMResponseCache(
            ttl_seconds=settings.llm_cache_ttl_seconds,
            max_entries=settings.llm_cache_max_entries,
        )
    return _response_cache


def _enforce_assistant_rate_limit(request: Request, settings: Settings) -> None:
    if not settings.rate_limit_enabled:
        return
    limit = settings.assistant_rate_limit_per_minute
    limiter = _assistant_limiters.get(limit)
    if limiter is None:
        limiter = SlidingWindowLimiter(max_requests=limit, window_seconds=60)
        _assistant_limiters[limit] = limiter
    client_ip = extract_client_ip(request, settings.trusted_proxy_count)
    allowed, retry_after = limiter.allow(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Assistant rate limit exceeded. Retry after {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


@router.get(
    "/status",
    response_model=AssistantStatusResponse,
    summary="Cloud LLM assistant readiness and metrics",
)
def assistant_status(
    settings: Settings = Depends(get_settings),
    quota_manager: QuotaManager = Depends(get_quota_manager),
    cache: LLMResponseCache = Depends(get_response_cache),
) -> AssistantStatusResponse:
    """Return non-sensitive LLM health, zero-cost protections, and metrics."""
    provider = build_llm_provider(settings)
    return AssistantStatusResponse(
        llm=build_llm_health_snapshot(provider, quota_manager),
        metrics=global_llm_metrics.snapshot(),
        cache_entries=cache.size(),
        cache_max_entries=cache.max_entries,
        cache_ttl_seconds=cache.ttl_seconds,
    )


@router.get(
    "/quota",
    response_model=AssistantQuotaResponse,
    summary="Free-tier LLM quota and billing-protection status",
)
def assistant_quota(
    settings: Settings = Depends(get_settings),
    quota_manager: QuotaManager = Depends(get_quota_manager),
) -> AssistantQuotaResponse:
    """Return local conservative quota usage and cooldown state (no credentials)."""
    return AssistantQuotaResponse(
        provider=settings.llm_provider,
        model=settings.gemini_generation_model,
        quota=quota_manager.snapshot(),
    )


@router.post(
    "/answer",
    response_model=AssistantAnswerResponse,
    summary="Generate a grounded, citation-verified financial research answer",
)
async def assistant_answer(
    payload: AssistantAnswerRequest,
    request: Request,
    settings: Settings = Depends(get_settings),
    db: Session = Depends(get_db),
    quota_manager: QuotaManager = Depends(get_quota_manager),
    cache: LLMResponseCache = Depends(get_response_cache),
) -> AssistantAnswerResponse:
    """Run Phase 5 evidence retrieval, sufficiency gating, and verified cloud-LLM synthesis."""
    _enforce_assistant_rate_limit(request, settings)
    provider = build_llm_provider(settings)
    try:
        service = AssistantService(
            settings=settings,
            llm_provider=provider,
            quota_manager=quota_manager,
            response_cache=cache,
        )
        filters = RetrievalFilters(
            company_ids=tuple(payload.company_ids),
            event_types=tuple(payload.event_types),
            source_names=tuple(payload.source_names),
            publishers=tuple(payload.publishers),
            content_types=tuple(payload.content_types),
            since=payload.since,
            until=payload.until,
        )
        res = await service.answer(
            db,
            query=payload.query,
            answer_style=payload.answer_style,
            candidate_k=payload.candidate_k,
            evidence_limit=payload.evidence_limit,
            explicit_filters=filters,
        )
        suff = res.rag_result.sufficiency
        corr = res.rag_result.corroboration
        return AssistantAnswerResponse(
            answer_status=res.answer_status,
            answer_style=res.answer_style,
            provider_name=res.provider_name,
            model_name=res.model_name,
            prompt_version=res.prompt_version,
            cache_hit=res.cache_hit,
            answer=res.answer,
            executive_summary=res.executive_summary,
            key_findings=res.key_findings,
            company_analysis=res.company_analysis,
            event_analysis=res.event_analysis,
            financial_metrics=res.financial_metrics,
            risks=res.risks,
            opportunities=res.opportunities,
            contradictions_summary=res.contradictions_summary,
            limitations=res.limitations,
            citations=res.citations,
            evidence_sufficiency=suff.status if suff else "insufficient",
            evidence_count=len(res.rag_result.selected_evidence),
            corroboration_label=corr.label if corr else "single_source",
            retrieval_mode=res.rag_result.retrieval_mode,
            retrieval_degraded=res.rag_result.degraded,
            usage=TokenUsageRead(
                prompt_tokens=res.usage.prompt_tokens,
                output_tokens=res.usage.output_tokens,
                total_tokens=res.usage.total_tokens,
            ),
            warnings=res.warnings,
            generation_latency_ms=res.generation_latency_ms,
            end_to_end_latency_ms=res.end_to_end_latency_ms,
            disclaimer=res.disclaimer,
        )
    finally:
        await provider.aclose()
