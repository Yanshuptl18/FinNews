"""Unit tests for corroboration, contradictions, evidence selection, and sufficiency."""

from datetime import UTC, datetime

from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit
from app.rag.evidence.contradictions import ClaimDocument, detect_contradictions
from app.rag.evidence.corroboration import assess_corroboration
from app.rag.evidence.selector import select_evidence
from app.rag.evidence.sufficiency import assess_evidence_sufficiency
from app.rag.reranking.reranker import CandidateContext, RerankedCandidate


def _cand(
    chunk_id: int,
    doc_id: int,
    publisher: str,
    score: float,
    *,
    company_ids: tuple[int, ...] = (),
    event_ids: tuple[int, ...] = (),
    syndicated: bool = False,
) -> RerankedCandidate:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    hit = RankedChunkHit(
        provenance=ChunkProvenance(
            chunk_id=chunk_id,
            document_id=doc_id,
            chunk_index=0,
            chunking_version="chunk-v1",
            chunk_text=f"Evidence {chunk_id}",
            content_type="snippet_only",
            content_start_offset=0,
            content_end_offset=10,
            title=f"Doc {doc_id}",
            publisher=publisher,
            source_name="rss",
            original_url=f"https://example.com/{doc_id}",
            published_at=now,
            ingested_at=now,
        ),
        score=score,
    )
    return RerankedCandidate(
        hit=hit,
        context=CandidateContext(
            company_ids=company_ids,
            event_ids=event_ids,
            is_likely_syndicated=syndicated,
        ),
        rerank_score=score,
    )


def test_corroboration_labels_distinguish_independence_and_syndication() -> None:
    single = assess_corroboration([_cand(1, 1, "Pub A", 0.9)])
    assert single.label == "single_source"

    same_pub = assess_corroboration([_cand(1, 1, "Pub A", 0.9), _cand(2, 2, "Pub A", 0.8)])
    assert same_pub.label == "multiple_reports_same_publisher"

    synd = assess_corroboration(
        [_cand(1, 1, "Pub A", 0.9), _cand(2, 2, "Pub B", 0.8, syndicated=True)]
    )
    assert synd.label == "multiple_publishers_possible_syndication"

    indep = assess_corroboration([_cand(1, 1, "Pub A", 0.9), _cand(2, 2, "Pub B", 0.8)])
    assert indep.label == "multiple_apparently_independent_sources"
    assert indep.independent_source_estimate == 2


def test_contradiction_detection_separates_conflicts_periods_and_currencies() -> None:
    now = datetime(2026, 12, 20, tzinfo=UTC)

    # Real numeric contradiction (same currency USD, same period Q3 2026).
    real_conflict = detect_contradictions(
        [
            ClaimDocument(
                1, 1, "Pub A", now, "Acme reported Q3 2026 revenue of $10 billion.", (1,)
            ),
            ClaimDocument(
                2, 2, "Pub B", now, "Acme reported Q3 2026 revenue of $14 billion.", (1,)
            ),
        ]
    )
    assert len(real_conflict) == 1
    assert real_conflict[0].label == "potential_contradiction"
    assert real_conflict[0].strength is not None

    # Different reporting period -> NOT a contradiction.
    diff_period = detect_contradictions(
        [
            ClaimDocument(
                1, 1, "Pub A", now, "Acme reported Q2 2026 revenue of $10 billion.", (1,)
            ),
            ClaimDocument(
                2, 2, "Pub B", now, "Acme reported Q3 2026 revenue of $14 billion.", (1,)
            ),
        ]
    )
    assert diff_period[0].label == "different_reporting_period"

    # Different currencies -> NOT a direct contradiction.
    diff_curr = detect_contradictions(
        [
            ClaimDocument(
                1, 1, "Pub A", now, "Acme reported Q3 2026 revenue of $10 billion.", (1,)
            ),
            ClaimDocument(2, 2, "Pub B", now, "Acme reported Q3 2026 revenue of €9 billion.", (1,)),
        ]
    )
    assert diff_curr[0].label == "possible_unit_or_currency_difference"

    # Missing unit/currency -> insufficient_information_to_compare.
    missing_unit = detect_contradictions(
        [
            ClaimDocument(1, 1, "Pub A", now, "Acme reported revenue of 10.", (1,)),
            ClaimDocument(2, 2, "Pub B", now, "Acme reported revenue of 14.", (1,)),
        ]
    )
    assert missing_unit[0].label == "insufficient_information_to_compare"

    # Directional rate decision conflict.
    rate_conflict = detect_contradictions(
        [
            ClaimDocument(3, 3, "Pub A", now, "The central bank announced a rate cut today."),
            ClaimDocument(4, 4, "Pub B", now, "The central bank delivered a rate hike today."),
        ]
    )
    assert any(c.label == "potential_contradiction" for c in rate_conflict)


def test_evidence_selector_keeps_company_coverage_and_contradictory_evidence() -> None:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    cands = [
        _cand(1, 1, "Pub A", 0.90, company_ids=(1,)),
        _cand(2, 2, "Pub A", 0.85, company_ids=(1,)),
        _cand(3, 3, "Pub B", 0.40, company_ids=(2,)),
        _cand(4, 4, "Pub C", 0.30, company_ids=(1,)),
    ]
    contradictions = detect_contradictions(
        [
            ClaimDocument(1, 1, "Pub A", now, "Acme Q3 2026 revenue was $10 billion.", (1,)),
            ClaimDocument(4, 4, "Pub C", now, "Acme Q3 2026 revenue was $15 billion.", (1,)),
        ]
    )
    selected = select_evidence(
        candidates=cands,
        evidence_limit=3,
        required_company_ids=(1, 2),
        contradictions=contradictions,
    )
    selected_ids = {item.chunk_id for item in selected}
    # Must cover company 2 (chunk 3) AND contradictory dissent (chunk 4).
    assert 3 in selected_ids
    assert 4 in selected_ids
    assert any(item.preserves_contradiction for item in selected)


def test_sufficiency_assessment_labels() -> None:
    unavail = assess_evidence_sufficiency(
        retrieval_unavailable=True,
        selected_count=0,
        valid_citation_count=0,
        distinct_publishers=0,
        top_rerank_score=0.0,
        required_company_ids=(),
        covered_company_ids=(),
        has_potential_contradictions=False,
        metadata_only_fraction=0.0,
        degraded=True,
    )
    assert unavail.status == "unavailable"

    insuff = assess_evidence_sufficiency(
        retrieval_unavailable=False,
        selected_count=0,
        valid_citation_count=0,
        distinct_publishers=0,
        top_rerank_score=0.0,
        required_company_ids=(1,),
        covered_company_ids=(),
        has_potential_contradictions=False,
        metadata_only_fraction=0.0,
        degraded=False,
    )
    assert insuff.status == "insufficient"

    suff = assess_evidence_sufficiency(
        retrieval_unavailable=False,
        selected_count=3,
        valid_citation_count=3,
        distinct_publishers=2,
        top_rerank_score=0.65,
        required_company_ids=(1,),
        covered_company_ids=(1,),
        has_potential_contradictions=False,
        metadata_only_fraction=0.0,
        degraded=False,
    )
    assert suff.status == "sufficient"

    partial = assess_evidence_sufficiency(
        retrieval_unavailable=False,
        selected_count=2,
        valid_citation_count=2,
        distinct_publishers=2,
        top_rerank_score=0.65,
        required_company_ids=(1, 2),
        covered_company_ids=(1,),
        has_potential_contradictions=False,
        metadata_only_fraction=0.0,
        degraded=False,
    )
    assert partial.status == "partially_sufficient"
    assert any("company_ids" in m for m in partial.missing_information)
