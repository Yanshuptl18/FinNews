"""Create Phase 15 manual refresh quota and retention cleanup tracking tables.

Revision ID: 0005_phase15_lifecycle_tables
Revises: 0004_create_research_reports
Create Date: 2026-12-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_phase15_lifecycle_tables"
down_revision: str | None = "0004_create_research_reports"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "manual_refresh_requests",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("trigger_source", sa.String(length=32), nullable=False),
        sa.Column("execution_mode", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("client_ip_hash", sa.String(length=32), nullable=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lock_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ingestion_run_ids", JSON_TYPE, nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("summary", JSON_TYPE, nullable=False),
        sa.CheckConstraint(
            "status IN ('accepted', 'queued', 'running', 'completed', "
            "'partially_completed', 'failed', 'stale_recovered')",
            name=op.f("ck_manual_refresh_requests_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_manual_refresh_requests")),
    )
    op.create_index(
        "ix_manual_refresh_requests_requested_at",
        "manual_refresh_requests",
        ["requested_at"],
    )
    op.create_index(
        "ix_manual_refresh_requests_status",
        "manual_refresh_requests",
        ["status"],
    )

    op.create_table(
        "cleanup_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expired_news_docs", sa.Integer(), nullable=False),
        sa.Column("expired_sec_docs", sa.Integer(), nullable=False),
        sa.Column("protected_docs_skipped", sa.Integer(), nullable=False),
        sa.Column("chunks_deleted", sa.Integer(), nullable=False),
        sa.Column("embeddings_deleted", sa.Integer(), nullable=False),
        sa.Column("bm25_postings_deleted", sa.Integer(), nullable=False),
        sa.Column("bm25_terms_deleted", sa.Integer(), nullable=False),
        sa.Column("events_deleted", sa.Integer(), nullable=False),
        sa.Column("sentiments_deleted", sa.Integer(), nullable=False),
        sa.Column("entities_deleted", sa.Integer(), nullable=False),
        sa.Column("ingestion_runs_deleted", sa.Integer(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("details", JSON_TYPE, nullable=False),
        sa.CheckConstraint(
            "mode IN ('dry_run', 'execute')",
            name=op.f("ck_cleanup_runs_mode_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('running', 'completed', 'failed')",
            name=op.f("ck_cleanup_runs_status_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cleanup_runs")),
    )
    op.create_index("ix_cleanup_runs_started_at", "cleanup_runs", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_cleanup_runs_started_at", table_name="cleanup_runs")
    op.drop_table("cleanup_runs")
    op.drop_index("ix_manual_refresh_requests_status", table_name="manual_refresh_requests")
    op.drop_index("ix_manual_refresh_requests_requested_at", table_name="manual_refresh_requests")
    op.drop_table("manual_refresh_requests")
