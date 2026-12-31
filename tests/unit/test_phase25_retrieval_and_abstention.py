"""Phase 25 unit tests: multi-company constraint preservation, abstention generalization,
evidence-limit consistency, and retention deferral during active RAG evaluations.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.base import Base
from app.jobs.cleanup_expired_data import run_retention_cleanup
from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit
from app.models.data_source import DataSource
from app.models.document import Document
from app.models.rag_eval import RagEvalRun
from app.rag.evidence.selector import SelectedEvidenceItem, select_evidence
from app.rag.evidence.sufficiency import assess_evidence_sufficiency
from app.rag.query_understanding.decomposer import decompose_query, extract_preserved_constraints
from app.rag.reranking.reranker import CandidateContext, RerankedCandidate
from app.rag.retrieval_pipeline import (
    _filter_strict_missing_entities,
    _find_missing_key_subjects,
    _is_metadata_only_detail_trap,
)

EVAL_RAG_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "rag"
if str(EVAL_RAG_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_RAG_DIR))

from rag_eval_worker import _is_llm_refusal  # noqa: E402


def _meta_ev(
    doc_id: int,
    title: str,
    text: str | None = None,
    *,
    dense: float = 0.75,
) -> SelectedEvidenceItem:
    now = datetime(2026, 7, 29, tzinfo=UTC)
    return SelectedEvidenceItem(
        evidence_id=f"ev-{doc_id}",
        document_id=doc_id,
        chunk_id=doc_id,
        chunk_index=0,
        title=title,
        chunk_text=text if text is not None else title,
        company_ids=(),
        event_ids=(),
        publisher="U.S. Securities and Exchange Commission",
        source_name="sec_edgar",
        original_url=f"https://sec.gov/{doc_id}",
        published_at=now,
        ingested_at=now,
        content_type="metadata_only",
        source_completeness="metadata_only",
        retrieval_score=0.03,
        dense_score=dense,
        dense_rank=1,
        sparse_score=2.0,
        sparse_rank=1,
        rerank_score=0.65,
        rerank_components={},
        relevance_explanation="test",
    )


def _cand(
    chunk_id: int,
    doc_id: int,
    publisher: str,
    score: float,
    *,
    company_ids: tuple[int, ...] = (),
    content_type: str = "snippet_only",
) -> RerankedCandidate:
    now = datetime(2026, 12, 20, tzinfo=UTC)
    return RerankedCandidate(
        hit=RankedChunkHit(
            provenance=ChunkProvenance(
                chunk_id=chunk_id,
                document_id=doc_id,
                chunk_index=0,
                chunking_version="v1",
                chunk_text=f"Evidence text for document {doc_id}",
                content_type=content_type,
                content_start_offset=0,
                content_end_offset=30,
                title=f"Document {doc_id}",
                publisher=publisher,
                source_name="rss",
                original_url=f"https://example.com/{doc_id}",
                published_at=now,
                ingested_at=now,
            ),
            score=score,
            dense_score=0.72,
            dense_rank=1,
            sparse_score=2.5,
            sparse_rank=1,
        ),
        context=CandidateContext(company_ids=company_ids),
        rerank_score=score,
    )


def test_decomposer_preserves_filing_forms_and_dates_for_multi_company_queries() -> None:
    # Exact cmp-adr-20f regression case
    sqs = decompose_query(
        original_query="Compare Form 20-F annual reports from Infosys, HDFC Bank, and Wipro",
        resolved_companies=[(1, "Infosys Ltd"), (2, "HDFC BANK LTD"), (3, "WIPRO LTD")],
        intents=("competitor_comparison",),
        max_subqueries=4,
    )
    assert len(sqs) == 3
    for sq in sqs:
        assert "Form 20-F" in sq.query_text
        assert "annual reports" in sq.query_text

    # All major SEC filing types + period preservation
    for form_label in ("Form 6-K", "Form 10-K", "Form 10-Q", "Form 8-K", "S-1", "DEF 14A"):
        q = f"Compare {form_label} filings from Apple and Microsoft in 2026"
        res = decompose_query(
            original_query=q,
            resolved_companies=[(10, "Apple Inc."), (20, "MICROSOFT CORP")],
            intents=("competitor_comparison",),
            max_subqueries=4,
        )
        assert len(res) == 2
        for sq in res:
            assert form_label.lower() in sq.query_text.lower()
            assert "2026" in sq.query_text

    # Amendment suffix (/A) preserved cleanly
    assert "Form 10-K/A" in extract_preserved_constraints("Compare Form 10-K/A for Apple and Meta")

    # Queries WITHOUT filing/period constraints must NOT gain spurious constraints
    plain = decompose_query(
        original_query="Compare Apple and Microsoft",
        resolved_companies=[(10, "Apple Inc."), (20, "MICROSOFT CORP")],
        intents=("competitor_comparison",),
        max_subqueries=4,
    )
    assert [sq.query_text for sq in plain] == [
        "Apple Inc. financial developments",
        "MICROSOFT CORP financial developments",
    ]

    # Single-company multi-aspect retains form/date constraints
    single_multi = decompose_query(
        original_query="Analyze earnings and risks in Apple Form 10-K FY2026",
        resolved_companies=[(10, "Apple Inc.")],
        intents=("earnings_analysis", "risk_research"),
        max_subqueries=4,
    )
    assert all("Form 10-K" in sq.query_text and "FY2026" in sq.query_text for sq in single_multi)


def test_abstention_generalization_for_v4_traps_without_false_positives() -> None:
    hdb_20f = _meta_ev(197, "HDFC BANK LTD — Form 20-F (2026-07-29)")
    infy_20f = _meta_ev(195, "Infosys Ltd — Form 20-F (2026-06-15)")

    # v4-abs-01: loan loss provision (and variants)
    for q in (
        "What was HDFC Bank loan loss provision in its 2026 Form 20-F?",
        "What credit loss provisions did HDFC Bank report in 2026?",
        "What was the provision for loan losses in the Form 20-F?",
    ):
        assert _is_metadata_only_detail_trap(q, [hdb_20f]) is True, q

    # v4-abs-02: attrition rate & workforce metrics
    for q in (
        "What was Infosys attrition rate disclosed in its June 2026 Form 20-F?",
        "What was Infosys headcount in its Form 20-F?",
        "What employee turnover rate was disclosed in the annual report?",
        "What was the utilization rate reported in 2026?",
    ):
        assert _is_metadata_only_detail_trap(q, [infy_20f]) is True, q

    # v4-abs-03: missing ALL-CAPS entity ICICI must be caught even at dense=0.73 (>= 0.72)
    icici_q = "What was ICICI Bank net profit in FY2026 Form 20-F?"
    missing_subj = _find_missing_key_subjects(icici_q, [hdb_20f])
    strict_ent = _filter_strict_missing_entities(missing_subj)
    assert "ICICI" in missing_subj
    assert "FY2026" not in missing_subj
    assert strict_ent == ("ICICI",)
    assert _is_metadata_only_detail_trap(icici_q, [hdb_20f]) is True

    # Sufficiency distinguishes missing entity from missing metric even when detail_trap=True
    suff_entity = assess_evidence_sufficiency(
        retrieval_unavailable=False,
        selected_count=2,
        valid_citation_count=2,
        distinct_publishers=1,
        top_rerank_score=0.66,
        required_company_ids=(),
        covered_company_ids=(),
        has_potential_contradictions=False,
        metadata_only_fraction=1.0,
        degraded=False,
        best_dense_score=0.73,
        metadata_only_detail_trap=True,
        missing_key_subjects=missing_subj,
        missing_strict_entities=strict_ent,
    )
    assert suff_entity.status == "insufficient"
    assert suff_entity.missing_information == ("evidence_for_entity:ICICI",)

    # Accent folding prevents false missing-subject flag for Boris Vujčić vs Vujcic
    ecb_ev = _meta_ev(85, "Christine Lagarde, Boris Vujčić: Monetary policy statement (with Q&A)")
    assert (
        _find_missing_key_subjects("Christine Lagarde Boris Vujcic ECB statement", [ecb_ev]) == ()
    )

    # Normal TitleCase words (e.g. Frankfurt) remain non-strict so dense>=0.72 stays safe
    assert _filter_strict_missing_entities(("Frankfurt", "Governor")) == ()

    # Legitimate answerable filing lookups stay non-traps
    assert not _is_metadata_only_detail_trap(
        "HDFC Bank Ltd SEC Form 20-F annual report", [hdb_20f]
    )
    assert not _is_metadata_only_detail_trap(
        "Infosys Ltd SEC Form 20-F annual report 2026", [infy_20f]
    )

    # Tightened LLM refusal detection matches all three Phase 24 honest refusals
    assert _is_llm_refusal(
        "HDFC Bank's loan loss provision in its 2026 Form 20-F are not provided."
    )
    assert _is_llm_refusal(
        "The specific attrition rate cannot be retrieved from the supplied excerpts."
    )
    assert _is_llm_refusal("There are no documents or data related to ICICI Bank's net profit.")


def test_evidence_limit_consistency_across_6_8_10_12() -> None:
    cands = [
        _cand(i, i, f"Publisher {i % 3}", round(0.85 - i * 0.03, 4), company_ids=(i % 2 + 1,))
        for i in range(1, 15)
    ]
    statuses: dict[int, str] = {}
    for limit in (6, 8, 10, 12):
        selected = select_evidence(candidates=cands, evidence_limit=limit)
        assert len(selected) == limit
        suff = assess_evidence_sufficiency(
            retrieval_unavailable=False,
            selected_count=len(selected),
            valid_citation_count=len(selected),
            distinct_publishers=len({item.publisher for item in selected}),
            top_rerank_score=selected[0].rerank_score,
            required_company_ids=(1, 2),
            covered_company_ids=tuple(
                sorted({cid for item in selected for cid in item.company_ids})
            ),
            has_potential_contradictions=False,
            metadata_only_fraction=0.0,
            degraded=False,
            best_dense_score=0.72,
            has_lexical_match=True,
            matched_query_term_ratio=0.75,
        )
        statuses[limit] = suff.status
    assert all(st == "sufficient" for st in statuses.values()), statuses


def test_retention_cleanup_defers_while_rag_eval_lock_is_active() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    now = datetime(2026, 12, 31, 9, 43, tzinfo=UTC)

    src = DataSource(
        name="sec_rss",
        provider_type="rss",
        base_url="https://www.sec.gov/rss",
        is_enabled=True,
    )
    session.add(src)
    session.flush()
    old_doc = Document(
        source_id=src.id,
        external_id="lit-2023-01",
        title="SEC Litigation Release July 2023",
        canonical_url="https://www.sec.gov/lit-2023-01",
        original_url="https://www.sec.gov/lit-2023-01",
        publisher="Litigation Releases",
        document_type="press_release",
        content_completeness="snippet_only",
        content_hash="abc123",
        published_at=datetime(2023, 7, 26, tzinfo=UTC),
        ingested_at=datetime(2026, 12, 30, tzinfo=UTC),
    )
    session.add(old_doc)
    session.add(
        RagEvalRun(
            run_uid="rageval-lock-test",
            dataset_version="finnews-live-200-v5",
            corpus_snapshot_hash="deadbeef",
            corpus_doc_count=200,
            status="running",
            lock_expires_at=now + timedelta(minutes=30),
        )
    )
    session.commit()

    report = run_retention_cleanup(session, execute=True, now=now)
    assert report["deferred_reason"] == "active_rag_eval_run"
    assert report["expired_news_docs"] == 0
    assert session.query(Document).count() == 1

    # Once the eval lock expires or completes, normal cleanup proceeds
    run_row = session.query(RagEvalRun).first()
    assert run_row is not None
    run_row.status = "completed"
    run_row.lock_expires_at = None
    session.commit()

    report_after = run_retention_cleanup(session, execute=True, now=now)
    assert report_after["expired_news_docs"] == 1
    assert session.query(Document).count() == 0

    session.close()
    engine.dispose()
