"""Phase 18 cloud sentiment benchmark ORM models (isolated from production sentiment)."""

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

ALLOWED_BENCHMARK_STAGES = ("smoke10", "pilot30", "full450", "finnews17")
ALLOWED_BENCHMARK_RUN_STATUSES = (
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


class BenchmarkRun(Base):
    """Metadata and live progress for a single cloud sentiment benchmark execution."""

    __tablename__ = "benchmark_runs"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('smoke10', 'pilot30', 'full450', 'finnews17')",
            name="stage_valid",
        ),
        CheckConstraint(
            "status IN ('queued', 'running', 'completed', 'partially_completed', "
            "'failed', 'cancelled', 'stale_recovered')",
            name="status_valid",
        ),
        Index("ix_benchmark_runs_status", "status"),
        Index("ix_benchmark_runs_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_uid: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    stage: Mapped[str] = mapped_column(String(24), nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(128), nullable=False)
    dataset_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    code_version: Mapped[str] = mapped_column(String(64), nullable=False, default="unknown")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    execution_backend: Mapped[str] = mapped_column(
        String(40), nullable=False, default="github_actions_worker"
    )
    selected_models: Mapped[list[str]] = mapped_column(JSON_TYPE, nullable=False, default=list)
    current_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    total_samples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completed_samples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    successful_predictions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_predictions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    api_quota_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    resumed_from_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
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


class BenchmarkModel(Base):
    """Per-model execution status, resource usage, and token totals within a run."""

    __tablename__ = "benchmark_models"
    __table_args__ = (
        UniqueConstraint("run_id", "model_key", name="uq_benchmark_models_run_model"),
        Index("ix_benchmark_models_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False
    )
    model_key: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(160), nullable=False)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    model_version: Mapped[str | None] = mapped_column(String(160), nullable=True)
    model_type: Mapped[str] = mapped_column(String(32), nullable=False, default="transformer")
    three_class: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="pending")
    samples_completed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    samples_total: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    successful_predictions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_predictions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    api_quota_errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    peak_ram_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    download_size_mb: Mapped[float | None] = mapped_column(Float, nullable=True)
    load_time_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_inr: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    license: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class BenchmarkPrediction(Base):
    """Individual model prediction per sample (unique per run/model/sample for resumability)."""

    __tablename__ = "benchmark_predictions"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "model_key", "sample_id", name="uq_benchmark_predictions_run_model_sample"
        ),
        Index("ix_benchmark_predictions_run_model", "run_id", "model_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False
    )
    model_key: Mapped[str] = mapped_column(String(64), nullable=False)
    sample_id: Mapped[str] = mapped_column(String(64), nullable=False)
    dataset_id: Mapped[str] = mapped_column(String(64), nullable=False)
    true_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    predicted_label: Mapped[str | None] = mapped_column(String(16), nullable=True)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    probabilities: Mapped[dict[str, float] | None] = mapped_column(JSON_TYPE, nullable=True)
    evidence_phrase: Mapped[str | None] = mapped_column(Text, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="success")
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class BenchmarkMetric(Base):
    """Aggregate classification metrics, CIs, confusion matrix & pairwise stats per model/split."""

    __tablename__ = "benchmark_metrics"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "model_key", "split_name", name="uq_benchmark_metrics_run_model_split"
        ),
        Index("ix_benchmark_metrics_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False
    )
    model_key: Mapped[str] = mapped_column(String(64), nullable=False)
    split_name: Mapped[str] = mapped_column(String(32), nullable=False, default="full_450")
    n_samples: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    macro_precision: Mapped[float] = mapped_column(Float, nullable=False)
    macro_recall: Mapped[float] = mapped_column(Float, nullable=False)
    macro_f1: Mapped[float] = mapped_column(Float, nullable=False)
    macro_f1_ci_low: Mapped[float | None] = mapped_column(Float, nullable=True)
    macro_f1_ci_high: Mapped[float | None] = mapped_column(Float, nullable=True)
    weighted_f1: Mapped[float] = mapped_column(Float, nullable=False)
    balanced_accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    mcc: Mapped[float] = mapped_column(Float, nullable=False)
    pos_f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    neg_f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    neu_f1: Mapped[float | None] = mapped_column(Float, nullable=True)
    median_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    p95_latency_ms: Mapped[float | None] = mapped_column(Float, nullable=True)
    roc_auc_ovr: Mapped[float | None] = mapped_column(Float, nullable=True)
    log_loss: Mapped[float | None] = mapped_column(Float, nullable=True)
    brier_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    ece: Mapped[float | None] = mapped_column(Float, nullable=True)
    confusion_matrix: Mapped[dict[str, Any]] = mapped_column(
        JSON_TYPE, nullable=False, default=dict
    )
    per_class: Mapped[dict[str, Any]] = mapped_column(JSON_TYPE, nullable=False, default=dict)
    pairwise_stats: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON_TYPE, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class BenchmarkError(Base):
    """Sample-level error records for diagnostic inspection and disagreement comparison."""

    __tablename__ = "benchmark_errors"
    __table_args__ = (
        UniqueConstraint(
            "run_id", "model_key", "sample_id", name="uq_benchmark_errors_run_model_sample"
        ),
        Index("ix_benchmark_errors_run_model", "run_id", "model_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("benchmark_runs.id", ondelete="CASCADE"), nullable=False
    )
    model_key: Mapped[str] = mapped_column(String(64), nullable=False)
    sample_id: Mapped[str] = mapped_column(String(64), nullable=False)
    sample_text: Mapped[str] = mapped_column(Text, nullable=False)
    true_label: Mapped[str] = mapped_column(String(16), nullable=False)
    predicted_label: Mapped[str] = mapped_column(String(16), nullable=False)
    error_category: Mapped[str] = mapped_column(String(64), nullable=False)
    probabilities: Mapped[dict[str, float] | None] = mapped_column(JSON_TYPE, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
