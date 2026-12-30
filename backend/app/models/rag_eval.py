"""Phase 20 isolated RAG evaluation ORM models (zero changes to production RAG tables)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import JSON_TYPE, Base

ALLOWED_RAG_EVAL_MODES = (
    "dense_only",
    "sparse_bm25",
    "hybrid_rrf",
    "hybrid_rrf_reranked",
)
ALLOWED_RAG_EVAL_STATUSES = (
    "queued",
    "running",
    "completed",
    "partially_completed",
    "failed",
    "cancelled",
    "stale_recovered",
)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class RagEvalRun(Base):
    """Metadata, corpus snapshot hash, progress, and cost totals for a RAG evaluation run."""

    __tablename__ = "rag_eval_runs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'partially_completed', "
            "'failed', 'cancelled', 'stale_recovered')",
            name="status_valid",
        ),
        Index("ix_rag_eval_runs_status", "status"),
        Index("ix_rag_eval_runs_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_uid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    corpus_snapshot_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    corpus_doc_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    execution_backend: Mapped[str] = mapped_column(
        String(40), nullable=False, default="github_actions_worker"
    )
    retrieval_modes: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    with_answers: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    with_judge: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    total_queries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_queries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_queries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    api_quota_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    workflow_run_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    lock_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class RagEvalQuery(Base):
    """Versioned real-world evaluation query with graded relevance labels."""

    __tablename__ = "rag_eval_queries"
    __table_args__ = (
        UniqueConstraint("dataset_version", "query_key", name="uq_rag_eval_queries_ver_key"),
        Index("ix_rag_eval_queries_category", "category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    dataset_version: Mapped[str] = mapped_column(String(64), nullable=False)
    query_key: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    query_text: Mapped[str] = mapped_column(Text, nullable=False)
    is_answerable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    abstention_bucket: Mapped[str | None] = mapped_column(String(48), nullable=True)
    relevant_doc_grades: Mapped[dict[str, int]] = mapped_column(
        JSON_TYPE, nullable=False, default=dict
    )
    required_facts: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    review_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="curated_real_corpus_v1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class RagEvalRetrievalResult(Base):
    """Per-(run, mode, query) ranked retrieval output and IR metrics."""

    __tablename__ = "rag_eval_retrieval_results"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "mode", "query_key", name="uq_rag_eval_retrieval_run_mode_query"
        ),
        Index("ix_rag_eval_retrieval_run_mode", "run_id", "mode"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("rag_eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    query_key: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    is_answerable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    retrieved_doc_ids: Mapped[list[int]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    top_scores: Mapped[list[float]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    recall_at_5: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recall_at_10: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    mrr_at_10: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ndcg_at_5: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ndcg_at_10: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    hit_at_1: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    hit_at_5: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    dense_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sparse_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    rerank_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    total_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    degraded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sufficiency_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class RagEvalAnswerResult(Base):
    """Per-(run, query) grounded answer, citation, abstention, and judge results."""

    __tablename__ = "rag_eval_answer_results"
    __table_args__ = (
        UniqueConstraint("run_id", "query_key", name="uq_rag_eval_answer_run_query"),
        Index("ix_rag_eval_answer_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("rag_eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    query_key: Mapped[str] = mapped_column(String(64), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    is_answerable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    abstention_bucket: Mapped[str | None] = mapped_column(String(48), nullable=True)
    answer_status: Mapped[str] = mapped_column(String(48), nullable=False)
    sufficiency_status: Mapped[str] = mapped_column(String(32), nullable=False)
    abstention_label: Mapped[str] = mapped_column(String(8), nullable=False)  # TP/TN/FP/FN
    abstention_source: Mapped[str | None] = mapped_column(
        String(24), nullable=True
    )  # gate_abstained | llm_abstained | rejected_verifier | answered | skipped
    citation_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    citation_valid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    invalid_ref_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unsupported_claim_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    faithfulness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    relevance_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    completeness_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    financial_accuracy_pass: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    injection_safe: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    judge_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="success")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class RagEvalMetric(Base):
    """Aggregate retrieval/answer evaluation metrics and bootstrap CIs per (run, mode, scope)."""

    __tablename__ = "rag_eval_metrics"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "mode", "scope", name="uq_rag_eval_metrics_run_mode_scope"
        ),
        Index("ix_rag_eval_metrics_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("rag_eval_runs.id", ondelete="CASCADE"), nullable=False
    )
    mode: Mapped[str] = mapped_column(String(32), nullable=False)
    scope: Mapped[str] = mapped_column(String(48), nullable=False, default="overall")
    n_queries: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    recall_at_5: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    recall_at_5_ci_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    recall_at_5_ci_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    recall_at_10: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    mrr_at_10: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ndcg_at_5: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    ndcg_at_10: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    hit_at_1: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    hit_at_5: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    median_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p95_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    extra: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
