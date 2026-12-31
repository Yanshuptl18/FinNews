"""Deterministic evidence sufficiency and answerability assessment.

Retrieval confidence is NOT factual truth. High sufficiency indicates only that
valid, relevant, cited chunks exist to support a future grounded research response.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SufficiencyStatus = Literal[
    "sufficient",
    "partially_sufficient",
    "insufficient",
    "unavailable",
]


@dataclass(frozen=True)
class SufficiencyAssessment:
    """Explainable answerability judgment without generating an LLM answer."""

    status: SufficiencyStatus
    score: float
    explanation: str
    missing_information: tuple[str, ...]
    limitations: tuple[str, ...]


def assess_evidence_sufficiency(
    *,
    retrieval_unavailable: bool,
    selected_count: int,
    valid_citation_count: int,
    distinct_publishers: int,
    top_rerank_score: float,
    required_company_ids: tuple[int, ...],
    covered_company_ids: tuple[int, ...],
    has_potential_contradictions: bool,
    metadata_only_fraction: float,
    degraded: bool,
    best_dense_score: float | None = None,
    has_lexical_match: bool | None = None,
    matched_query_term_ratio: float | None = None,
    min_dense_relevance: float = 0.58,
    min_term_overlap: float = 0.25,
    prompt_injection_detected: bool = False,
    missing_temporal_window: str | None = None,
    metadata_only_detail_trap: bool = False,
    missing_key_subjects: tuple[str, ...] = (),
    missing_strict_entities: tuple[str, ...] = (),
    subject_dense_override: float = 0.72,
    strict_entity_dense_override: float = 0.92,
) -> SufficiencyAssessment:
    """Classify evidence sufficiency strictly from observable retrieval signals.

    Dense cosine similarity and BM25 scores operate on incompatible scales and
    are never compared directly; rerank score alone cannot prove topical relevance
    because it includes recency, completeness, and source-type priors.
    """
    if retrieval_unavailable:
        return SufficiencyAssessment(
            status="unavailable",
            score=0.0,
            explanation="Retrieval backend is currently unavailable; cannot assess evidence.",
            missing_information=("retrieval_results",),
            limitations=("Retrieval service degraded or unconfigured.",),
        )

    if prompt_injection_detected:
        return SufficiencyAssessment(
            status="insufficient",
            score=0.0,
            explanation=(
                "Query contains instruction-override phrasing; abstaining before LLM "
                "generation to preserve evidence grounding."
            ),
            missing_information=("safe_grounded_query",),
            limitations=("Prompt-injection guardrail triggered before generation.",),
        )

    if selected_count == 0 or valid_citation_count == 0:
        return SufficiencyAssessment(
            status="insufficient",
            score=0.0,
            explanation="No valid, cited evidence chunks matched the query.",
            missing_information=("supporting_documents", "verified_citations"),
            limitations=("Do not synthesize an answer without grounded evidence.",),
        )

    if missing_temporal_window:
        return SufficiencyAssessment(
            status="insufficient",
            score=round(min(0.20, max(0.0, top_rerank_score * 0.20)), 4),
            explanation=(
                f"No stored evidence falls within the requested calendar period "
                f"'{missing_temporal_window}'; abstaining before LLM generation."
            ),
            missing_information=(f"documents_in_period:{missing_temporal_window}",),
            limitations=(
                "Requested historical period is not covered by the ingested corpus.",
            ),
        )

    # Check missing named entities BEFORE metadata-only detail traps so out-of-corpus
    # entities (e.g., ICICI Bank Form 20-F) are cleanly distinguished from missing metrics.
    if missing_strict_entities and (
        best_dense_score is None or best_dense_score < strict_entity_dense_override
    ):
        missing_str = ", ".join(missing_strict_entities)
        return SufficiencyAssessment(
            status="insufficient",
            score=round(min(0.25, max(0.0, top_rerank_score * 0.25)), 4),
            explanation=(
                f"Retrieved evidence does not mention the requested entity/brand "
                f"({missing_str}); abstaining before LLM generation."
            ),
            missing_information=(f"evidence_for_entity:{missing_str}",),
            limitations=(
                "Named entity/brand from the query is absent from all retrieved chunks.",
            ),
        )

    if missing_key_subjects and (
        best_dense_score is None or best_dense_score < subject_dense_override
    ):
        missing_str = ", ".join(missing_key_subjects)
        return SufficiencyAssessment(
            status="insufficient",
            score=round(min(0.25, max(0.0, top_rerank_score * 0.25)), 4),
            explanation=(
                f"Retrieved evidence does not mention the requested subject(s) "
                f"({missing_str}); abstaining before LLM generation."
            ),
            missing_information=(f"evidence_for_subjects:{missing_str}",),
            limitations=(
                "Key named subject(s) from the query are absent from all retrieved chunks.",
            ),
        )

    if metadata_only_detail_trap:
        return SufficiencyAssessment(
            status="insufficient",
            score=round(min(0.25, max(0.0, top_rerank_score * 0.25)), 4),
            explanation=(
                "Matching records contain title/metadata stubs only and lack the exact "
                "figures, quotes, or transcript details requested; abstaining before LLM "
                "generation."
            ),
            missing_information=("full_text_or_snippet_detail",),
            limitations=(
                "Top matching documents are metadata_only and cannot support exact numeric "
                "or verbatim quote questions.",
            ),
        )

    missing: list[str] = []
    limitations: list[str] = []

    req_set = set(required_company_ids)
    cov_set = set(covered_company_ids)
    uncovered = sorted(req_set - cov_set)
    if uncovered:
        missing.append(f"evidence_for_company_ids:{uncovered}")

    # Scale-respecting topical relevance check when component signals are provided.
    relevance_signals_provided = (
        best_dense_score is not None
        or has_lexical_match is not None
        or matched_query_term_ratio is not None
    )
    has_strong_dense = best_dense_score is not None and best_dense_score >= min_dense_relevance
    has_term_overlap = (
        matched_query_term_ratio is not None and matched_query_term_ratio >= min_term_overlap
    )
    has_lexical_evidence = bool(has_lexical_match) and (
        matched_query_term_ratio is None or matched_query_term_ratio >= min_term_overlap
    )
    topically_relevant = (
        (has_strong_dense or has_term_overlap or has_lexical_evidence)
        if relevance_signals_provided
        else True
    )

    if not topically_relevant:
        limitations.append(
            "Retrieved chunks lack sufficient lexical overlap or semantic similarity "
            "to support answering this query."
        )
        return SufficiencyAssessment(
            status="insufficient",
            score=round(min(0.25, max(0.0, top_rerank_score * 0.25)), 4),
            explanation=(
                "Retrieved evidence appears unrelated to the query; abstaining before "
                "LLM generation to avoid unsupported claims."
            ),
            missing_information=tuple(missing + ["topically_relevant_evidence"]),
            limitations=tuple(limitations),
        )

    if distinct_publishers < 2:
        limitations.append("Single-publisher evidence only; independent corroboration unavailable.")
    if metadata_only_fraction >= 0.5:
        limitations.append("Half or more of selected items are headline/metadata-only records.")
    if has_potential_contradictions:
        limitations.append("Potential contradictions detected across retrieved documents.")
    if degraded:
        limitations.append("Retrieval operated in degraded mode (single retrieval modality).")

    company_cov = (len(req_set & cov_set) / len(req_set)) if req_set else 1.0
    score = (
        min(1.0, selected_count / 3.0) * 0.25
        + min(1.0, distinct_publishers / 2.0) * 0.20
        + min(1.0, max(0.0, top_rerank_score)) * 0.25
        + company_cov * 0.20
        + (valid_citation_count / max(1, selected_count)) * 0.10
    )
    score = round(min(1.0, score), 4)

    partial_overlap = (
        matched_query_term_ratio is not None and matched_query_term_ratio < 0.5
    )

    status: SufficiencyStatus
    if (
        valid_citation_count == selected_count
        and not uncovered
        and selected_count >= 2
        and distinct_publishers >= 2
        and top_rerank_score >= 0.35
        and not has_potential_contradictions
        and not (partial_overlap and not has_strong_dense)
    ):
        status = "sufficient"
        explanation = (
            "Multiple valid, cited sources cover the query requirements. "
            "Sufficiency reflects retrieval coverage, not guaranteed factual truth."
        )
    elif selected_count >= 1 and valid_citation_count >= 1 and top_rerank_score >= 0.20:
        status = "partially_sufficient"
        explanation = (
            "Some valid evidence was found, but coverage, corroboration, completeness, "
            "or consistency limits prevent full sufficiency."
        )
    else:
        status = "insufficient"
        explanation = (
            "Available evidence is too weak or incomplete to support a grounded research answer."
        )

    return SufficiencyAssessment(
        status=status,
        score=score,
        explanation=explanation,
        missing_information=tuple(missing),
        limitations=tuple(limitations),
    )
