"""End-to-end grounded assistant orchestrator combining Phase 5 RAG + Phase 6 Cloud LLM."""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.knowledge.embeddings.factory import build_embedding_provider
from app.knowledge.retrieval.schemas import RetrievalFilters
from app.llm.base import BaseLLMProvider
from app.llm.cache.response_cache import LLMResponseCache, build_cache_key
from app.llm.context.assembler import assemble_evidence_context
from app.llm.exceptions import LLMBillingRequiredError, LLMError, LLMQuotaError
from app.llm.generation.generator import generate_grounded_answer
from app.llm.generation.prompts import PROMPT_VERSION
from app.llm.models import (
    AnswerStatus,
    AnswerStyle,
    FinancialMetricItem,
    ServerCitationRecord,
    TokenUsage,
    VerifiedClaimRecord,
)
from app.llm.observability import global_llm_metrics
from app.llm.quota.manager import QuotaManager
from app.llm.verification.claim_verifier import verify_model_answer
from app.rag.citations.validator import CitationInput, validate_citations
from app.rag.retrieval_pipeline import RagPipelineResult, run_rag_pipeline


@dataclass
class AssistantAnswerResult:
    """Structured final response containing either grounded answer or evidence-only fallback."""

    answer_status: AnswerStatus
    answer_style: AnswerStyle
    provider_name: str
    model_name: str
    prompt_version: str
    cache_hit: bool
    answer: str | None
    executive_summary: str | None
    key_findings: list[VerifiedClaimRecord]
    company_analysis: list[str]
    event_analysis: list[str]
    financial_metrics: list[FinancialMetricItem]
    risks: list[str]
    opportunities: list[str]
    contradictions_summary: list[str]
    limitations: list[str]
    citations: list[ServerCitationRecord]
    usage: TokenUsage
    rag_result: RagPipelineResult
    warnings: list[str] = field(default_factory=list)
    generation_latency_ms: float = 0.0
    end_to_end_latency_ms: float = 0.0
    disclaimer: str = (
        "FinNews provides evidence-grounded research assistance, not financial advice. "
        "No paid billing fallback or local LLM inference is enabled."
    )


def _citations_still_valid(session: Session, citations: list[ServerCitationRecord]) -> bool:
    if not citations:
        return True
    inputs = [
        CitationInput(
            citation_id=c.citation_id,
            document_id=c.document_id,
            chunk_id=c.chunk_id,
            source_url=c.source_url,
            content_type=c.content_type,
        )
        for c in citations
    ]
    report = validate_citations(session, inputs)
    return report.invalid_count == 0


def _evidence_only_result(
    *,
    status: AnswerStatus,
    answer_style: AnswerStyle,
    provider: BaseLLMProvider,
    rag_result: RagPipelineResult,
    reason: str,
    start_time: float,
    warnings: list[str] | None = None,
) -> AssistantAnswerResult:
    e2e_ms = round((time.perf_counter() - start_time) * 1000, 2)
    suff = rag_result.sufficiency
    limits = list(suff.limitations) if suff else []
    limits.append(reason)
    global_llm_metrics.record_request(suff.status if suff else "unknown", e2e_ms)
    return AssistantAnswerResult(
        answer_status=status,
        answer_style=answer_style,
        provider_name=provider.provider_name,
        model_name=provider.model_name,
        prompt_version=PROMPT_VERSION,
        cache_hit=False,
        answer=None,
        executive_summary=None,
        key_findings=[],
        company_analysis=[],
        event_analysis=[],
        financial_metrics=[],
        risks=[],
        opportunities=[],
        contradictions_summary=[c.explanation for c in rag_result.contradictions[:5]],
        limitations=limits,
        citations=[],
        usage=TokenUsage(),
        rag_result=rag_result,
        warnings=warnings or [reason],
        end_to_end_latency_ms=e2e_ms,
    )


class AssistantService:
    """Orchestrates retrieval, gating, context, caching, quota, generation, and verification."""

    def __init__(
        self,
        *,
        settings: Settings,
        llm_provider: BaseLLMProvider,
        quota_manager: QuotaManager,
        response_cache: LLMResponseCache,
    ) -> None:
        self._settings = settings
        self._llm = llm_provider
        self._quota = quota_manager
        self._cache = response_cache

    async def answer(
        self,
        session: Session,
        *,
        query: str,
        answer_style: AnswerStyle = "detailed",
        candidate_k: int = 25,
        evidence_limit: int = 8,
        explicit_filters: RetrievalFilters | None = None,
        query_vector: list[float] | None = None,
        expected_dimensions: int | None = None,
        embedding_model: str | None = None,
    ) -> AssistantAnswerResult:
        start_time = time.perf_counter()

        # 1–2. Run Phase 5 retrieval pipeline (independent embedding provider).
        emb_provider = build_embedding_provider(self._settings)
        try:
            rag_result = run_rag_pipeline(
                session,
                query=query,
                embedding_provider=emb_provider,
                query_vector=query_vector,
                expected_dimensions=expected_dimensions,
                embedding_model=embedding_model,
                explicit_filters=explicit_filters,
                candidate_k=candidate_k,
                evidence_limit=evidence_limit,
                rrf_k=self._settings.rrf_k,
                dense_weight=self._settings.rrf_dense_weight,
                sparse_weight=self._settings.rrf_sparse_weight,
                dynamic_rrf=self._settings.rrf_dynamic_enabled,
                bm25_k1=self._settings.bm25_k1,
                bm25_b=self._settings.bm25_b,
                max_subqueries=self._settings.rag_max_subqueries,
                recent_days=self._settings.rag_recent_days,
            )
        finally:
            emb_provider.close()

        # 3–4. Evidence sufficiency gating — never call LLM on insufficient/unavailable evidence.
        suff = rag_result.sufficiency
        suff_status = suff.status if suff else "insufficient"
        if suff_status == "unavailable":
            return _evidence_only_result(
                status="evidence_only_unavailable",
                answer_style=answer_style,
                provider=self._llm,
                rag_result=rag_result,
                reason="Retrieval backend unavailable; LLM generation skipped.",
                start_time=start_time,
            )
        if suff_status == "insufficient":
            return _evidence_only_result(
                status="evidence_only_insufficient",
                answer_style=answer_style,
                provider=self._llm,
                rag_result=rag_result,
                reason=(
                    "Evidence is insufficient to support a grounded answer; "
                    "LLM generation skipped to conserve free-tier quota."
                ),
                start_time=start_time,
            )

        # 5. Assemble token-budgeted, injection-hardened evidence context.
        context = assemble_evidence_context(
            rag_result,
            max_context_tokens=self._settings.llm_max_context_tokens,
            answer_style=answer_style,
        )

        # 6. Check application-level LRU cache (and revalidate citations before returning!).
        cache_key = build_cache_key(
            normalized_query=rag_result.query_understanding.normalized_query,
            evidence_ids=list(context.included_evidence_ids),
            evidence_hashes=list(context.included_evidence_hashes),
            model_id=self._llm.model_name,
            prompt_version=PROMPT_VERSION,
            temperature=self._settings.llm_temperature,
            max_output_tokens=self._settings.llm_max_output_tokens,
            answer_style=answer_style,
        )
        cached: AssistantAnswerResult | None = self._cache.get(cache_key)
        if cached is not None and _citations_still_valid(session, cached.citations):
            global_llm_metrics.record_cache(hit=True)
            e2e_ms = round((time.perf_counter() - start_time) * 1000, 2)
            global_llm_metrics.record_request(suff_status, e2e_ms)
            return AssistantAnswerResult(
                answer_status=cached.answer_status,
                answer_style=cached.answer_style,
                provider_name=cached.provider_name,
                model_name=cached.model_name,
                prompt_version=cached.prompt_version,
                cache_hit=True,
                answer=cached.answer,
                executive_summary=cached.executive_summary,
                key_findings=cached.key_findings,
                company_analysis=cached.company_analysis,
                event_analysis=cached.event_analysis,
                financial_metrics=cached.financial_metrics,
                risks=cached.risks,
                opportunities=cached.opportunities,
                contradictions_summary=cached.contradictions_summary,
                limitations=cached.limitations,
                citations=cached.citations,
                usage=TokenUsage(),
                rag_result=rag_result,
                warnings=cached.warnings,
                generation_latency_ms=0.0,
                end_to_end_latency_ms=e2e_ms,
            )
        global_llm_metrics.record_cache(hit=False)

        # 7. Check provider config and local quota guard BEFORE calling remote API.
        configured, cfg_reason = self._llm.is_configured()
        if not configured:
            return _evidence_only_result(
                status="evidence_only_unavailable",
                answer_style=answer_style,
                provider=self._llm,
                rag_result=rag_result,
                reason=cfg_reason or "Cloud LLM provider is not configured.",
                start_time=start_time,
            )

        quota_check = self._quota.check_and_reserve()
        if not quota_check.allowed:
            global_llm_metrics.record_generation_failure(
                quota_check.category or "local_quota_exhausted"
            )
            fallback_status: AnswerStatus = (
                "evidence_only_billing_required"
                if quota_check.category == "paid_billing_required"
                else "evidence_only_quota_exceeded"
            )
            return _evidence_only_result(
                status=fallback_status,
                answer_style=answer_style,
                provider=self._llm,
                rag_result=rag_result,
                reason=quota_check.reason or "LLM quota unavailable; returning evidence only.",
                start_time=start_time,
            )

        # 8–9. Generate structured answer & independently validate via Pydantic.
        gen_start = time.perf_counter()
        try:
            model_answer, raw_resp = await generate_grounded_answer(
                provider=self._llm,
                context=context,
                answer_style=answer_style,
                temperature=self._settings.llm_temperature,
                max_output_tokens=self._settings.llm_max_output_tokens,
            )
            self._quota.record_usage(raw_resp.usage)
        except LLMBillingRequiredError as exc:
            self._quota.record_error(exc.category)
            global_llm_metrics.record_generation_failure(exc.category)
            return _evidence_only_result(
                status="evidence_only_billing_required",
                answer_style=answer_style,
                provider=self._llm,
                rag_result=rag_result,
                reason=str(exc),
                start_time=start_time,
            )
        except LLMQuotaError as exc:
            self._quota.record_error(exc.category)
            global_llm_metrics.record_generation_failure(exc.category)
            return _evidence_only_result(
                status="evidence_only_quota_exceeded",
                answer_style=answer_style,
                provider=self._llm,
                rag_result=rag_result,
                reason=str(exc),
                start_time=start_time,
            )
        except LLMError as exc:
            self._quota.record_error(exc.category)
            global_llm_metrics.record_generation_failure(exc.category)
            return _evidence_only_result(
                status="evidence_only_provider_error",
                answer_style=answer_style,
                provider=self._llm,
                rag_result=rag_result,
                reason=str(exc),
                start_time=start_time,
            )
        gen_latency_ms = round((time.perf_counter() - gen_start) * 1000, 2)

        # 10. Strict claim-level citation verification against persisted DB records.
        verification = verify_model_answer(
            session,
            model_answer=model_answer,
            supplied_evidence=context.included_evidence,
        )
        global_llm_metrics.record_generation_success(
            latency_ms=gen_latency_ms,
            input_tokens=raw_resp.usage.prompt_tokens,
            output_tokens=raw_resp.usage.output_tokens,
            unsupported_claims=verification.unsupported_claim_count,
            citation_failures=verification.citation_validation_failures,
        )

        warnings = list(verification.warnings)
        if context.truncated:
            warnings.append(
                f"Context token budget omitted evidence item(s): "
                f"{', '.join(context.omitted_evidence_ids)}."
            )

        if verification.should_reject:
            e2e_ms = round((time.perf_counter() - start_time) * 1000, 2)
            global_llm_metrics.record_request(suff_status, e2e_ms)
            return AssistantAnswerResult(
                answer_status="rejected_unverified_claims",
                answer_style=answer_style,
                provider_name=self._llm.provider_name,
                model_name=self._llm.model_name,
                prompt_version=PROMPT_VERSION,
                cache_hit=False,
                answer=None,
                executive_summary=None,
                key_findings=list(verification.verified_claims),
                company_analysis=[],
                event_analysis=[],
                financial_metrics=[],
                risks=[],
                opportunities=[],
                contradictions_summary=[c.explanation for c in rag_result.contradictions[:5]],
                limitations=[
                    "Generated answer was rejected because the majority of factual claims "
                    "could not be verified against supplied evidence.",
                    *(suff.limitations if suff else ()),
                ],
                citations=list(verification.server_citations),
                usage=raw_resp.usage,
                rag_result=rag_result,
                warnings=warnings,
                generation_latency_ms=gen_latency_ms,
                end_to_end_latency_ms=e2e_ms,
            )

        # Remove unsupported factual claims from the verified key_findings display cleanly.
        safe_findings = [
            c for c in verification.verified_claims if c.verification_status == "verified"
        ]
        if verification.unsupported_claim_count or verification.invalid_reference_count:
            warnings.append(
                f"Flagged {verification.unsupported_claim_count} unsupported claim(s) and "
                f"{verification.invalid_reference_count} invalid reference(s)."
            )

        combined_limitations = list(
            dict.fromkeys([*(model_answer.limitations or []), *(suff.limitations if suff else [])])
        )
        final_status: AnswerStatus = (
            "grounded_with_limitations"
            if (suff_status == "partially_sufficient" or warnings or combined_limitations)
            else "grounded"
        )
        e2e_ms = round((time.perf_counter() - start_time) * 1000, 2)
        global_llm_metrics.record_request(suff_status, e2e_ms)

        result = AssistantAnswerResult(
            answer_status=final_status,
            answer_style=answer_style,
            provider_name=self._llm.provider_name,
            model_name=self._llm.model_name,
            prompt_version=PROMPT_VERSION,
            cache_hit=False,
            answer=model_answer.answer,
            executive_summary=model_answer.executive_summary,
            key_findings=safe_findings,
            company_analysis=model_answer.company_analysis,
            event_analysis=model_answer.event_analysis,
            financial_metrics=model_answer.financial_metrics,
            risks=model_answer.risks,
            opportunities=model_answer.opportunities,
            contradictions_summary=model_answer.contradictions_summary,
            limitations=combined_limitations,
            citations=list(verification.server_citations),
            usage=raw_resp.usage,
            rag_result=rag_result,
            warnings=warnings,
            generation_latency_ms=gen_latency_ms,
            end_to_end_latency_ms=e2e_ms,
        )
        self._cache.set(cache_key, result)
        return result
