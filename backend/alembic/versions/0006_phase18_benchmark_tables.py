"""Create Phase 18 cloud sentiment benchmark tables (isolated from production sentiment).

Revision ID: 0006_phase18_benchmark_tables
Revises: 0005_phase15_lifecycle_tables
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0006_phase18_benchmark_tables"
down_revision: str | None = "0005_phase15_lifecycle_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "benchmark_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_uid", sa.String(length=64), nullable=False),
        sa.Column("stage", sa.String(length=24), nullable=False),
        sa.Column("dataset_id", sa.String(length=128), nullable=False),
        sa.Column("dataset_hash", sa.String(length=64), nullable=False),
        sa.Column("code_version", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("execution_backend", sa.String(length=40), nullable=False),
        sa.Column("selected_models", JSON_TYPE, nullable=False),
        sa.Column("current_model", sa.String(length=64), nullable=True),
        sa.Column("total_samples", sa.Integer(), nullable=False),
        sa.Column("completed_samples", sa.Integer(), nullable=False),
        sa.Column("successful_predictions", sa.Integer(), nullable=False),
        sa.Column("failed_predictions", sa.Integer(), nullable=False),
        sa.Column("api_quota_errors", sa.Integer(), nullable=False),
        sa.Column("resumed_from_run_id", sa.Integer(), nullable=True),
        sa.Column("workflow_run_id", sa.String(length=64), nullable=True),
        sa.Column("lock_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "stage IN ('smoke10', 'pilot30', 'full450', 'finnews17')",
            name=op.f("ck_benchmark_runs_stage_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'partially_completed', "
            "'failed', 'cancelled', 'stale_recovered')",
            name=op.f("ck_benchmark_runs_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_runs")),
        sa.UniqueConstraint("run_uid", name=op.f("uq_benchmark_runs_run_uid")),
    )
    op.create_index("ix_benchmark_runs_status", "benchmark_runs", ["status"])
    op.create_index("ix_benchmark_runs_created_at", "benchmark_runs", ["created_at"])

    op.create_table(
        "benchmark_models",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("model_id", sa.String(length=160), nullable=False),
        sa.Column("display_name", sa.String(length=160), nullable=False),
        sa.Column("model_version", sa.String(length=160), nullable=True),
        sa.Column("model_type", sa.String(length=32), nullable=False),
        sa.Column("three_class", sa.Boolean(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("samples_completed", sa.Integer(), nullable=False),
        sa.Column("samples_total", sa.Integer(), nullable=False),
        sa.Column("successful_predictions", sa.Integer(), nullable=False),
        sa.Column("failed_predictions", sa.Integer(), nullable=False),
        sa.Column("api_quota_errors", sa.Integer(), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("peak_ram_mb", sa.Float(), nullable=True),
        sa.Column("download_size_mb", sa.Float(), nullable=True),
        sa.Column("load_time_seconds", sa.Float(), nullable=True),
        sa.Column("cost_inr", sa.Float(), nullable=False),
        sa.Column("license", sa.String(length=128), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["benchmark_runs.id"],
            name=op.f("fk_benchmark_models_run_id_benchmark_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_models")),
        sa.UniqueConstraint("run_id", "model_key", name="uq_benchmark_models_run_model"),
    )
    op.create_index("ix_benchmark_models_run_id", "benchmark_models", ["run_id"])

    op.create_table(
        "benchmark_predictions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("sample_id", sa.String(length=64), nullable=False),
        sa.Column("dataset_id", sa.String(length=64), nullable=False),
        sa.Column("true_label", sa.String(length=16), nullable=True),
        sa.Column("predicted_label", sa.String(length=16), nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("probabilities", JSON_TYPE, nullable=True),
        sa.Column("evidence_phrase", sa.Text(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("error_category", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["benchmark_runs.id"],
            name=op.f("fk_benchmark_predictions_run_id_benchmark_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_predictions")),
        sa.UniqueConstraint(
            "run_id", "model_key", "sample_id", name="uq_benchmark_predictions_run_model_sample"
        ),
    )
    op.create_index(
        "ix_benchmark_predictions_run_model", "benchmark_predictions", ["run_id", "model_key"]
    )

    op.create_table(
        "benchmark_metrics",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("split_name", sa.String(length=32), nullable=False),
        sa.Column("n_samples", sa.Integer(), nullable=False),
        sa.Column("accuracy", sa.Float(), nullable=False),
        sa.Column("macro_precision", sa.Float(), nullable=False),
        sa.Column("macro_recall", sa.Float(), nullable=False),
        sa.Column("macro_f1", sa.Float(), nullable=False),
        sa.Column("macro_f1_ci_low", sa.Float(), nullable=True),
        sa.Column("macro_f1_ci_high", sa.Float(), nullable=True),
        sa.Column("weighted_f1", sa.Float(), nullable=False),
        sa.Column("balanced_accuracy", sa.Float(), nullable=False),
        sa.Column("mcc", sa.Float(), nullable=False),
        sa.Column("pos_f1", sa.Float(), nullable=True),
        sa.Column("neg_f1", sa.Float(), nullable=True),
        sa.Column("neu_f1", sa.Float(), nullable=True),
        sa.Column("median_latency_ms", sa.Float(), nullable=True),
        sa.Column("p95_latency_ms", sa.Float(), nullable=True),
        sa.Column("roc_auc_ovr", sa.Float(), nullable=True),
        sa.Column("log_loss", sa.Float(), nullable=True),
        sa.Column("brier_score", sa.Float(), nullable=True),
        sa.Column("ece", sa.Float(), nullable=True),
        sa.Column("confusion_matrix", JSON_TYPE, nullable=False),
        sa.Column("per_class", JSON_TYPE, nullable=False),
        sa.Column("pairwise_stats", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["benchmark_runs.id"],
            name=op.f("fk_benchmark_metrics_run_id_benchmark_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_metrics")),
        sa.UniqueConstraint(
            "run_id", "model_key", "split_name", name="uq_benchmark_metrics_run_model_split"
        ),
    )
    op.create_index("ix_benchmark_metrics_run_id", "benchmark_metrics", ["run_id"])

    op.create_table(
        "benchmark_errors",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("run_id", sa.Integer(), nullable=False),
        sa.Column("model_key", sa.String(length=64), nullable=False),
        sa.Column("sample_id", sa.String(length=64), nullable=False),
        sa.Column("sample_text", sa.Text(), nullable=False),
        sa.Column("true_label", sa.String(length=16), nullable=False),
        sa.Column("predicted_label", sa.String(length=16), nullable=False),
        sa.Column("error_category", sa.String(length=64), nullable=False),
        sa.Column("probabilities", JSON_TYPE, nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["benchmark_runs.id"],
            name=op.f("fk_benchmark_errors_run_id_benchmark_runs"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_benchmark_errors")),
        sa.UniqueConstraint(
            "run_id", "model_key", "sample_id", name="uq_benchmark_errors_run_model_sample"
        ),
    )
    op.create_index("ix_benchmark_errors_run_model", "benchmark_errors", ["run_id", "model_key"])


def downgrade() -> None:
    op.drop_index("ix_benchmark_errors_run_model", table_name="benchmark_errors")
    op.drop_table("benchmark_errors")
    op.drop_index("ix_benchmark_metrics_run_id", table_name="benchmark_metrics")
    op.drop_table("benchmark_metrics")
    op.drop_index("ix_benchmark_predictions_run_model", table_name="benchmark_predictions")
    op.drop_table("benchmark_predictions")
    op.drop_index("ix_benchmark_models_run_id", table_name="benchmark_models")
    op.drop_table("benchmark_models")
    op.drop_index("ix_benchmark_runs_created_at", table_name="benchmark_runs")
    op.drop_index("ix_benchmark_runs_status", table_name="benchmark_runs")
    op.drop_table("benchmark_runs")
