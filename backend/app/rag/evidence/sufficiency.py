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
) -> SufficiencyAssessment:
    """Classify evidence sufficiency strictly from observable retrieval signals."""
    if retrieval_unavailable:
        return SufficiencyAssessment(
            status="unavailable",
            score=0.0,
            explanation="Retrieval backend is currently unavailable; cannot assess evidence.",
            missing_information=("retrieval_results",),
            limitations=("Retrieval service degraded or unconfigured.",),
        )

    if selected_count == 0 or valid_citation_count == 0:
        return SufficiencyAssessment(
            status="insufficient",
            score=0.0,
            explanation="No valid, cited evidence chunks matched the query.",
            missing_information=("supporting_documents", "verified_citations"),
            limitations=("Do not synthesize an answer without grounded evidence.",),
        )

    missing: list[str] = []
    limitations: list[str] = []

    req_set = set(required_company_ids)
    cov_set = set(covered_company_ids)
    uncovered = sorted(req_set - cov_set)
    if uncovered:
        missing.append(f"evidence_for_company_ids:{uncovered}")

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

    status: SufficiencyStatus
    if (
        valid_citation_count == selected_count
        and not uncovered
        and selected_count >= 2
        and distinct_publishers >= 2
        and top_rerank_score >= 0.35
        and not has_potential_contradictions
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
