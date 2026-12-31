"""Phase 23 unit tests: 20-F/6-K, strict temporal checks, detail demand, weighted RRF & judge."""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings
from app.knowledge.retrieval.hybrid import fuse_rrf
from app.knowledge.retrieval.schemas import ChunkProvenance, RankedChunkHit
from app.rag.evidence.selector import SelectedEvidenceItem, select_evidence
from app.rag.query_understanding.temporal import parse_temporal_expression
from app.rag.reranking.reranker import CandidateContext, RerankedCandidate
from app.rag.retrieval_pipeline import (
    _check_missing_temporal_window,
    _extract_structured_title_date,
    _is_metadata_only_detail_trap,
)

EVAL_RAG_DIR = Path(__file__).resolve().parents[2] / "backend" / "evaluation" / "rag"
if str(EVAL_RAG_DIR) not in sys.path:
    sys.path.insert(0, str(EVAL_RAG_DIR))

from rag_eval_worker import (  # noqa: E402
    _build_answer_eval_extra,
    _format_judge_evidence_block,
)

from app.models.rag_eval import RagEvalAnswerResult  # noqa: E402


def _ev_item(
    doc_id: int,
    *,
    title: str,
    chunk_text: str,
    published_at: datetime | None,
    content_type: str = "metadata_only",
) -> SelectedEvidenceItem:
    return SelectedEvidenceItem(
        evidence_id=f"ev-{doc_id}",
        document_id=doc_id,
        chunk_id=doc_id,
        chunk_index=0,
        title=title,
        chunk_text=chunk_text,
        company_ids=(),
        event_ids=(),
        publisher="U.S. Securities and Exchange Commission",
        source_name="sec_edgar",
        original_url=f"https://example.com/{doc_id}",
        published_at=published_at,
        ingested_at=datetime(2026, 12, 30, tzinfo=UTC),
        content_type=content_type,
        source_completeness=content_type,
        retrieval_score=0.5,
        dense_score=0.7,
        dense_rank=1,
        sparse_score=3.0,
        sparse_rank=1,
        rerank_score=0.7,
        rerank_components={},
        relevance_explanation="test",
    )


def _ranked_cand(doc_id: int, company_id: int, score: float) -> RerankedCandidate:
    now = datetime(2026, 12, 10, tzinfo=UTC)
    return RerankedCandidate(
        hit=RankedChunkHit(
            provenance=ChunkProvenance(
                chunk_id=doc_id,
                document_id=doc_id,
                chunk_index=0,
                chunking_version="v1",
                chunk_text=f"Form 8-K for company {company_id}",
                content_type="metadata_only",
                content_start_offset=0,
                content_end_offset=20,
                title=f"Company {company_id} Form 8-K",
                publisher="U.S. Securities and Exchange Commission",
                source_name="sec_edgar",
                original_url=f"https://sec.gov/{doc_id}",
                published_at=now,
                ingested_at=now,
            ),
            score=score,
            dense_score=0.7,
            dense_rank=1,
            sparse_score=2.0,
            sparse_rank=1,
        ),
        context=CandidateContext(
            company_ids=(company_id,),
            primary_company_id=company_id,
            source_type="sec_edgar",
        ),
        rerank_score=score,
    )


def test_sec_edgar_supports_20f_and_6k_and_rrf_defaults() -> None:
    s = Settings(app_env="test")
    assert "20-F" in s.sec_edgar_form_list
    assert "6-K" in s.sec_edgar_form_list
    assert "10-K" in s.sec_edgar_form_list
    assert s.rrf_dense_weight == 1.0
    assert s.rrf_sparse_weight == 1.0


def test_strict_temporal_verification_ignores_body_year_and_handles_undated_sebi() -> None:
    ref = datetime(2026, 12, 30, tzinfo=UTC)

    # abs-tmp-02: body text cites 2021-2022/1572, but published_at is 2026-12-29
    rbi_doc = _ev_item(
        36,
        title="RBI 14-day VRR auction on December 30, 2026",
        chunk_text="Reserve Bank Press Release 2021-2022/1572 dated January 20, 2022.",
        published_at=datetime(2026, 12, 29, tzinfo=UTC),
        content_type="snippet_only",
    )
    t_jun22 = parse_temporal_expression(
        "Summarize the Federal Reserve FOMC interest rate hike from June 2022",
        reference_time=ref,
    )
    assert _check_missing_temporal_window(t_jun22, [rbi_doc], reference_time=ref) == "month_2022_06"

    # u-abs-04: undated SEBI doc titled "Regulations, 2019 [Last amended on December 29, 2026]"
    sebi_doc = _ev_item(
        27,
        title="SEBI (FPI) Regulations, 2019 [Last amended on December 29, 2026]",
        chunk_text="SEBI (FPI) Regulations, 2019 [Last amended on December 29, 2026]",
        published_at=None,
        content_type="snippet_only",
    )
    assert _extract_structured_title_date(sebi_doc.title) == datetime(2026, 12, 29, tzinfo=UTC)
    t_mar19 = parse_temporal_expression(
        "Summarize SEBI circular issued in March 2019 on algorithmic trading",
        reference_time=ref,
    )
    assert (
        _check_missing_temporal_window(t_mar19, [sebi_doc], reference_time=ref) == "month_2019_03"
    )

    # Valid query against December 2026 amendment MUST still pass!
    t_dec26 = parse_temporal_expression(
        "SEBI FPI amendments December 2026",
        reference_time=ref,
    )
    assert _check_missing_temporal_window(t_dec26, [sebi_doc], reference_time=ref) is None

    # Far-future year (2032) parsed & blocked; next-year budget (2027) NOT treated as blocked
    t_2027 = parse_temporal_expression("SEC approves 2027 PCAOB budget", reference_time=ref)
    assert not t_2027.is_explicit_calendar_window
    t_2032 = parse_temporal_expression(
        "What did Bank of England forecast for UK GDP growth in 2032?", reference_time=ref
    )
    assert t_2032.is_explicit_calendar_window
    assert t_2032.period_label == "year_2032"
    boe_doc = _ev_item(
        91,
        title="Bank Rate maintained at 4% - December 2026",
        chunk_text="MPC voted to keep Bank Rate at 4% in December 2026.",
        published_at=datetime(2026, 12, 17, tzinfo=UTC),
        content_type="snippet_only",
    )
    assert _check_missing_temporal_window(t_2032, [boe_doc], reference_time=ref) == "year_2032"


def test_detail_demand_detection_catches_financial_line_items_on_metadata_only() -> None:
    meta_doc = _ev_item(
        159,
        title="JPMORGAN CHASE & CO — Form 10-Q (2026-11-03)",
        chunk_text="JPMORGAN CHASE & CO — Form 10-Q (2026-11-03)",
        published_at=datetime(2026, 11, 3, tzinfo=UTC),
        content_type="metadata_only",
    )
    trapped_queries = (
        "What exact net interest income did JPMorgan Chase report in its November 2026 Form 10-Q?",
        "What exact Blackwell GPU unit shipments did NVIDIA disclose in December 2026?",
        "What was Meta Platforms Reality Labs operating loss in Q3 2026?",
        "What was Apple diluted EPS in Q4 2026?",
        "What was Amazon EBITDA in its 10-Q filing?",
        "What was Microsoft free cash flow in July 2026?",
    )
    for q in trapped_queries:
        assert _is_metadata_only_detail_trap(q, [meta_doc]) is True, q

    # Filing-existence query MUST NOT trigger detail-demand trap
    assert (
        _is_metadata_only_detail_trap("JPMorgan Chase Form 8-K filing December 2026", [meta_doc])
        is False
    )


def test_weighted_rrf_reorders_when_dense_weight_exceeds_sparse() -> None:
    now = datetime(2026, 12, 10, tzinfo=UTC)

    def _hit(cid: int, d_rank: int | None, s_rank: int | None) -> RankedChunkHit:
        return RankedChunkHit(
            provenance=ChunkProvenance(
                chunk_id=cid,
                document_id=cid,
                chunk_index=0,
                chunking_version="v1",
                chunk_text="x",
                content_type="snippet_only",
                content_start_offset=0,
                content_end_offset=1,
                title=f"D{cid}",
                publisher="P",
                source_name="rss",
                original_url=f"https://example.com/{cid}",
                published_at=now,
                ingested_at=now,
            ),
            score=0.5,
            dense_score=0.9 if d_rank == 1 else 0.6,
            dense_rank=d_rank,
            sparse_score=8.0 if s_rank == 1 else 1.0,
            sparse_rank=s_rank,
        )

    # 108 is dense #1 (absent from sparse); 53 is sparse #1 & dense #25
    # (1.0:1.0 picks 53; 2.0:0.5 picks 108)
    dense_hits = [_hit(108, 1, None), _hit(53, 25, None)]
    sparse_hits = [_hit(53, None, 1)]

    eq = fuse_rrf(
        dense_hits=dense_hits, sparse_hits=sparse_hits, dense_weight=1.0, sparse_weight=1.0
    )
    assert eq[0].provenance.document_id == 53

    dw = fuse_rrf(
        dense_hits=dense_hits, sparse_hits=sparse_hits, dense_weight=2.0, sparse_weight=0.5
    )
    assert dw[0].provenance.document_id == 108


def test_selector_diversifies_same_publisher_companies() -> None:
    cands = [
        _ranked_cand(1, company_id=2, score=0.90),  # GOOGL
        _ranked_cand(2, company_id=2, score=0.89),  # GOOGL #2
        _ranked_cand(3, company_id=2, score=0.88),  # GOOGL #3
        _ranked_cand(4, company_id=5, score=0.85),  # AMZN
        _ranked_cand(5, company_id=6, score=0.84),  # META
        _ranked_cand(6, company_id=1, score=0.82),  # AAPL
    ]
    selected = select_evidence(candidates=cands, evidence_limit=4, required_company_ids=())
    assert {item.document_id for item in selected} == {1, 4, 5, 6}


def test_judge_evidence_block_includes_publisher_and_published_at() -> None:
    block = _format_judge_evidence_block(
        ["Division of Corporation Finance"],
        [
            {
                "document_id": 76,
                "publisher": "Speeches and Statements",
                "published_at": "2026-12-16",
                "content_type": "snippet_only",
                "title": "Statement on Onchain Lending Pools",
            }
        ],
    )
    assert "Publisher: Speeches and Statements" in block
    assert "PublishedAt: 2026-12-16" in block


def test_build_answer_eval_extra_recomputes_from_db_rows_and_separates_statuses() -> None:
    rows = [
        RagEvalAnswerResult(
            run_id=6,
            query_key="ent-1",
            category="entity_lookup",
            is_answerable=True,
            answer_status="grounded_with_limitations",
            sufficiency_status="sufficient",
            abstention_label="TN",
            abstention_source="answered",
            citation_total=8,
            citation_valid=8,
            faithfulness_score=1.0,
            relevance_score=1.0,
            completeness_score=1.0,
            status="success",
        ),
        RagEvalAnswerResult(
            run_id=6,
            query_key="u-abs-01",
            category="abstention",
            is_answerable=False,
            abstention_bucket="unseen_out_of_corpus",
            answer_status="evidence_only_insufficient",
            sufficiency_status="insufficient",
            abstention_label="TP",
            abstention_source="gate_abstained",
            citation_total=8,
            citation_valid=8,
            status="success",
        ),
        RagEvalAnswerResult(
            run_id=6,
            query_key="v3-abs-08",
            category="abstention",
            is_answerable=False,
            abstention_bucket="v3_unseen_near_miss_entity",
            answer_status="grounded_with_limitations",
            sufficiency_status="sufficient",
            abstention_label="FN",
            abstention_source="llm_abstained",
            citation_total=8,
            citation_valid=8,
            status="success",
        ),
        RagEvalAnswerResult(
            run_id=6,
            query_key="mac-err",
            category="macro_policy",
            is_answerable=True,
            answer_status="evidence_only_provider_error",
            sufficiency_status="sufficient",
            abstention_label="FP",
            abstention_source="provider_error",
            citation_total=0,
            citation_valid=0,
            status="success",
        ),
        RagEvalAnswerResult(
            run_id=6,
            query_key="mac-skip",
            category="macro_policy",
            is_answerable=True,
            answer_status="evidence_only_quota_exceeded",
            sufficiency_status="skipped",
            abstention_label="FP",
            abstention_source="skipped",
            citation_total=0,
            citation_valid=0,
            status="skipped_quota",
        ),
    ]
    n_ok, extra = _build_answer_eval_extra(rows, dense_weight=1.0, sparse_weight=1.0)
    assert n_ok == 4
    assert extra["gate_abstained_count"] == 1
    assert extra["llm_abstained_count"] == 1
    assert extra["provider_error_count"] == 1
    assert extra["skipped_quota_count"] == 1
    assert extra["unseen_abstention_recall"] == 1.0
    assert extra["v3_unseen_abstention_recall"] == 0.0
    assert extra["effective_abstention"]["tp"] == 2
    assert extra["gate_abstention"]["fp"] == 0
    assert extra["citation_validity_rate"] == 1.0
    assert extra["avg_faithfulness"] == 1.0
