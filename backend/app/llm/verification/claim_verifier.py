"""Verifies every LLM claim and citation strictly against DB-backed request evidence."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.llm.models import (
    ModelStructuredAnswer,
    ServerCitationRecord,
    VerifiedClaimRecord,
)
from app.rag.citations.validator import CitationInput, validate_citations
from app.rag.evaluation import normalize_financial_numbers
from app.rag.evidence.selector import SelectedEvidenceItem

_NUMBER_TOKEN_RE = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
_FACTUAL_CLAIM_TYPES = frozenset({"verified_evidence", "publisher_reported_claim"})


@dataclass(frozen=True)
class ClaimVerificationReport:
    """Server-side audit of every claim and citation returned by the LLM."""

    verified_claims: tuple[VerifiedClaimRecord, ...]
    server_citations: tuple[ServerCitationRecord, ...]
    unsupported_claim_count: int
    invalid_reference_count: int
    citation_validation_failures: int
    should_reject: bool
    warnings: tuple[str, ...]


def _extract_normalized_numbers(text: str) -> set[str]:
    return {tok.replace(",", "") for tok in _NUMBER_TOKEN_RE.findall(text)}


def verify_model_answer(
    session: Session,
    *,
    model_answer: ModelStructuredAnswer,
    supplied_evidence: tuple[SelectedEvidenceItem, ...],
) -> ClaimVerificationReport:
    """Validate all claim-level evidence IDs, numbers, and underlying DB citations."""
    evidence_by_id: dict[str, SelectedEvidenceItem] = {
        item.evidence_id: item for item in supplied_evidence
    }

    # First verify every supplied evidence item strictly against PostgreSQL/SQLite.
    cit_inputs = [
        CitationInput(
            citation_id=f"cit-{item.evidence_id}",
            document_id=item.document_id,
            chunk_id=item.chunk_id,
            source_url=item.original_url,
            content_type=item.content_type,
        )
        for item in supplied_evidence
    ]
    db_report = validate_citations(session, cit_inputs)
    valid_by_ev_id: dict[str, ServerCitationRecord] = {}
    citation_failures = db_report.invalid_count
    warnings: list[str] = []

    for item, val_result in zip(supplied_evidence, db_report.results, strict=True):
        if val_result.is_valid and val_result.citation is not None:
            vc = val_result.citation
            valid_by_ev_id[item.evidence_id] = ServerCitationRecord(
                citation_id=vc.citation_id,
                evidence_id=item.evidence_id,
                document_id=vc.document_id,
                chunk_id=vc.chunk_id,
                title=vc.title,
                publisher=vc.publisher,
                source_url=vc.source_url,
                published_at=vc.published_at,
                retrieved_at=vc.retrieved_at,
                content_type=vc.content_type,
                source_completeness=vc.source_completeness,
                chunk_index=vc.chunk_index,
            )
        else:
            warnings.append(
                f"Evidence {item.evidence_id} failed DB citation validation: "
                f"{'; '.join(val_result.errors)}"
            )

    verified_claims: list[VerifiedClaimRecord] = []
    referenced_valid_ev_ids: list[str] = []
    unsupported_count = 0
    invalid_ref_count = 0
    factual_total = 0
    factual_bad = 0

    for claim in model_answer.key_findings:
        is_factual = claim.claim_type in _FACTUAL_CLAIM_TYPES
        if is_factual:
            factual_total += 1

        valid_refs: list[str] = []
        bad_refs: list[str] = []
        for eid in claim.evidence_ids:
            if eid in evidence_by_id and eid in valid_by_ev_id:
                if eid not in valid_refs:
                    valid_refs.append(eid)
            else:
                bad_refs.append(eid)

        if bad_refs:
            invalid_ref_count += len(bad_refs)
            citation_failures += len(bad_refs)
            if is_factual:
                factual_bad += 1
            verified_claims.append(
                VerifiedClaimRecord(
                    claim_id=claim.claim_id,
                    claim_text=claim.claim_text,
                    claim_type=claim.claim_type,
                    evidence_ids=valid_refs,
                    verification_status="invalid_reference",
                    validation_explanation=(
                        f"Referenced unverified or fabricated evidence ID(s): "
                        f"{', '.join(bad_refs)}."
                    ),
                )
            )
            continue

        if is_factual and not valid_refs:
            unsupported_count += 1
            factual_bad += 1
            verified_claims.append(
                VerifiedClaimRecord(
                    claim_id=claim.claim_id,
                    claim_text=claim.claim_text,
                    claim_type=claim.claim_type,
                    evidence_ids=[],
                    verification_status="unsupported",
                    validation_explanation="Factual claim has no supporting valid evidence ID.",
                )
            )
            continue

        # Check numeric grounding using canonical financial magnitudes ('$68M' == '68 million').
        if is_factual and valid_refs:
            claim_nums = {
                n
                for n in _extract_normalized_numbers(claim.claim_text)
                if len(n) >= 2 or "." in n
            }
            cited_text = " ".join(
                f"{evidence_by_id[eid].title} {evidence_by_id[eid].chunk_text}"
                for eid in valid_refs
            )
            cited_nums = _extract_normalized_numbers(cited_text)
            claim_fin_nums = normalize_financial_numbers(claim.claim_text)
            cited_fin_nums = normalize_financial_numbers(cited_text)
            # Flag a claim only when neither raw tokens nor canonical magnitudes match.
            raw_ungrounded = claim_nums - cited_nums
            fin_ungrounded = claim_fin_nums - cited_fin_nums
            ungrounded_nums = sorted(fin_ungrounded) if raw_ungrounded and fin_ungrounded else []
            if ungrounded_nums:
                unsupported_count += 1
                factual_bad += 1
                verified_claims.append(
                    VerifiedClaimRecord(
                        claim_id=claim.claim_id,
                        claim_text=claim.claim_text,
                        claim_type=claim.claim_type,
                        evidence_ids=valid_refs,
                        verification_status="unsupported",
                        validation_explanation=(
                            "Claim cites numeric value(s) not found in referenced evidence: "
                            f"{', '.join(ungrounded_nums)}."
                        ),
                    )
                )
                continue

        for eid in valid_refs:
            if eid not in referenced_valid_ev_ids:
                referenced_valid_ev_ids.append(eid)

        verified_claims.append(
            VerifiedClaimRecord(
                claim_id=claim.claim_id,
                claim_text=claim.claim_text,
                claim_type=claim.claim_type,
                evidence_ids=valid_refs,
                verification_status="verified" if valid_refs or not is_factual else "unsupported",
                validation_explanation=(
                    "Mapped to server-validated database citation(s)."
                    if valid_refs
                    else "Non-factual interpretation/gap statement without citation requirement."
                ),
            )
        )

    # Also validate metric-level evidence IDs so bogus IDs never slip through metrics.
    for metric in model_answer.financial_metrics:
        for eid in metric.evidence_ids:
            if eid not in valid_by_ev_id:
                invalid_ref_count += 1
                citation_failures += 1
                warnings.append(
                    f"Financial metric '{metric.metric_name}' referenced invalid "
                    f"evidence ID '{eid}'."
                )
            elif eid not in referenced_valid_ev_ids:
                referenced_valid_ev_ids.append(eid)

    server_citations = [valid_by_ev_id[eid] for eid in referenced_valid_ev_ids]
    should_reject = factual_total > 0 and (factual_bad / factual_total) > 0.5

    return ClaimVerificationReport(
        verified_claims=tuple(verified_claims),
        server_citations=tuple(server_citations),
        unsupported_claim_count=unsupported_count,
        invalid_reference_count=invalid_ref_count,
        citation_validation_failures=citation_failures,
        should_reject=should_reject,
        warnings=tuple(warnings),
    )
