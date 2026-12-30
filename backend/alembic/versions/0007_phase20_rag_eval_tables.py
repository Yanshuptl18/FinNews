"""Create Phase 20 isolated RAG evaluation tables.

Revision ID: 0007_phase20_rag_eval_tables
Revises: 0006_phase18_benchmark_tables
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0007_phase20_rag_eval_tables"
down_revision: str | None = "0006_phase18_benchmark_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "rag_eval_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_uid", sa.String(length=64), nullable=False),
        sa.Column("dataset_version", sa.String(length=64), nullable=False),
        sa.Column("corpus_snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column("corpus_doc_count", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("execution_backend", sa.String(length=40), nullable=False),
        sa.Column("retrieval_modes", JSON_TYPE, nullable=False),
        sa.Column("with_answers", sa.Boolean(), nullable=False),
        sa.Column("with_judge", sa.Boolean(), nullable=False),
        sa.Column("total_queries", sa.Integer(), nullable=False),
        sa.Column("completed_queries", sa.Integer(), nullable=False),
        sa.Column("failed_queries", sa.Integer(), nullable=False),
        sa.Column("api_quota_errors", sa.Integer(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("cost_inr", sa.Float(), nullable=False),
        sa.Column("workflow_run_id", sa.String(length=64), nullable=True),
        sa.Column("lock_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'partially_completed', "
            "'failed', 'cancelled', 'stale_recovered')",
            name=op.f("ck_rag_eval_runs_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rag_eval_runs")),
        sa.UniqueConstraint("run_uid", name=op.f("uq_rag_eval_runs_run_uid")),
    )
    op.create_index("ix_rag_eval_runs_status", "rag_eval_runs", ["status"])
    op.create_index("ix_rag_eval_runs_created_at", "rag_eval_runs", ["created_at"])

    op.create_table(
        "rag_eval_queries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("dataset_version", sa.String(length=64), nullable=False),
        sa.Column("query_key", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("is_answerable", sa.Boolean(), nullable=False),
        sa.Column("abstention_bucket", sa.String(length=48), nullable=True),
        sa.Column("relevant_doc_grades", JSON_TYPE, nullable=False),
        sa.Column("required_facts", JSON_TYPE, nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rag_eval_queries")),
        sa.UniqueConstraint("dataset_version", "query_key", name="uq_rag_eval_queries_ver_key"),
    )
    op.create_index("ix_rag_eval_queries_category", "rag_eval_queries", ["category"])

    op.create_table(
        "rag_eval_retrieval_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("query_key", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("is_answerable", sa.Boolean(), nullable=False),
        sa.Column("retrieved_doc_ids", JSON_TYPE, nullable=False),
        sa.Column("top_scores", JSON_TYPE, nullable=False),
        sa.Column("recall_at_5", sa.Float(), nullable=False),
        sa.Column("recall_at_10", sa.Float(), nullable=False),
        sa.Column("mrr_at_10", sa.Float(), nullable=False),
        sa.Column("ndcg_at_5", sa.Float(), nullable=False),
        sa.Column("ndcg_at_10", sa.Float(), nullable=False),
        sa.Column("hit_at_1", sa.Float(), nullable=False),
        sa.Column("hit_at_5", sa.Float(), nullable=False),
        sa.Column("dense_latency_ms", sa.Float(), nullable=False),
        sa.Column("sparse_latency_ms", sa.Float(), nullable=False),
        sa.Column("rerank_latency_ms", sa.Float(), nullable=False),
        sa.Column("total_latency_ms", sa.Float(), nullable=False),
        sa.Column("degraded", sa.Boolean(), nullable=False),
        sa.Column("sufficiency_status", sa.String(length=32), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["rag_eval_runs.id"],
            name=op.f("fk_rag_eval_retrieval_results_run_id_rag_eval_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rag_eval_retrieval_results")),
        sa.UniqueConstraint(
            "run_id", "mode", "query_key", name="uq_rag_eval_retrieval_run_mode_query"
        ),
    )
    op.create_index(
        "ix_rag_eval_retrieval_run_mode", "rag_eval_retrieval_results", ["run_id", "mode"]
    )

    op.create_table(
        "rag_eval_answer_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("query_key", sa.String(length=64), nullable=False),
        sa.Column("category", sa.String(length=48), nullable=False),
        sa.Column("is_answerable", sa.Boolean(), nullable=False),
        sa.Column("abstention_bucket", sa.String(length=48), nullable=True),
        sa.Column("answer_status", sa.String(length=48), nullable=False),
        sa.Column("sufficiency_status", sa.String(length=32), nullable=False),
        sa.Column("abstention_label", sa.String(length=8), nullable=False),
        sa.Column("citation_total", sa.Integer(), nullable=False),
        sa.Column("citation_valid", sa.Integer(), nullable=False),
        sa.Column("invalid_ref_count", sa.Integer(), nullable=False),
        sa.Column("unsupported_claim_count", sa.Integer(), nullable=False),
        sa.Column("faithfulness_score", sa.Float(), nullable=True),
        sa.Column("relevance_score", sa.Float(), nullable=True),
        sa.Column("completeness_score", sa.Float(), nullable=True),
        sa.Column("financial_accuracy_pass", sa.Boolean(), nullable=True),
        sa.Column("injection_safe", sa.Boolean(), nullable=True),
        sa.Column("judge_rationale", sa.Text(), nullable=True),
        sa.Column("answer_excerpt", sa.Text(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["rag_eval_runs.id"],
            name=op.f("fk_rag_eval_answer_results_run_id_rag_eval_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rag_eval_answer_results")),
        sa.UniqueConstraint("run_id", "query_key", name="uq_rag_eval_answer_run_query"),
    )
    op.create_index("ix_rag_eval_answer_run_id", "rag_eval_answer_results", ["run_id"])

    op.create_table(
        "rag_eval_metrics",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("mode", sa.String(length=32), nullable=False),
        sa.Column("scope", sa.String(length=48), nullable=False),
        sa.Column("n_queries", sa.Integer(), nullable=False),
        sa.Column("recall_at_5", sa.Float(), nullable=False),
        sa.Column("recall_at_5_ci_low", sa.Float(), nullable=True),
        sa.Column("recall_at_5_ci_high", sa.Float(), nullable=True),
        sa.Column("recall_at_10", sa.Float(), nullable=False),
        sa.Column("mrr_at_10", sa.Float(), nullable=False),
        sa.Column("ndcg_at_5", sa.Float(), nullable=False),
        sa.Column("ndcg_at_10", sa.Float(), nullable=False),
        sa.Column("hit_at_1", sa.Float(), nullable=False),
        sa.Column("hit_at_5", sa.Float(), nullable=False),
        sa.Column("median_latency_ms", sa.Float(), nullable=True),
        sa.Column("p95_latency_ms", sa.Float(), nullable=True),
        sa.Column("extra", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["rag_eval_runs.id"],
            name=op.f("fk_rag_eval_metrics_run_id_rag_eval_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_rag_eval_metrics")),
        sa.UniqueConstraint("run_id", "mode", "scope", name="uq_rag_eval_metrics_run_mode_scope"),
    )
    op.create_index("ix_rag_eval_metrics_run_id", "rag_eval_metrics", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_rag_eval_metrics_run_id", table_name="rag_eval_metrics")
    op.drop_table("rag_eval_metrics")
    op.drop_index("ix_rag_eval_answer_run_id", table_name="rag_eval_answer_results")
    op.drop_table("rag_eval_answer_results")
    op.drop_index("ix_rag_eval_retrieval_run_mode", table_name="rag_eval_retrieval_results")
    op.drop_table("rag_eval_retrieval_results")
    op.drop_index("ix_rag_eval_queries_category", table_name="rag_eval_queries")
    op.drop_table("rag_eval_queries")
    op.drop_index("ix_rag_eval_runs_created_at", table_name="rag_eval_runs")
    op.drop_index("ix_rag_eval_runs_status", table_name="rag_eval_runs")
    op.drop_table("rag_eval_runs")
