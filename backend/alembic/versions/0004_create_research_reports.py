"""Create Phase 7 research_reports table for persisted structured JSON reports.

Revision ID: 0004_create_research_reports
Revises: 0003_create_knowledge_base_schema
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0004_create_research_reports"
down_revision: str | None = "0003_create_knowledge_base_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "research_reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("report_uid", sa.String(length=64), nullable=False),
        sa.Column("report_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=400), nullable=False),
        sa.Column("subject_label", sa.String(length=255), nullable=False),
        sa.Column("primary_company_id", sa.Integer(), nullable=True),
        sa.Column("event_id", sa.Integer(), nullable=True),
        sa.Column("sector", sa.String(length=128), nullable=True),
        sa.Column("period_label", sa.String(length=64), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=40),
            nullable=False,
            server_default="completed",
        ),
        sa.Column("evidence_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("citation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("llm_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("model_name", sa.String(length=128), nullable=True),
        sa.Column("executive_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("payload", JSON_TYPE, nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "report_type IN ("
            "'company_intelligence', 'company_financial_news', 'competitor_comparison', "
            "'financial_event_analysis', 'risk_and_opportunity', "
            "'macroeconomic_intelligence', 'sector_intelligence'"
            ")",
            name=op.f("ck_research_reports_report_type_valid"),
        ),
        sa.CheckConstraint(
            "status IN ('completed', 'completed_with_limitations', 'insufficient_evidence')",
            name=op.f("ck_research_reports_status_valid"),
        ),
        sa.CheckConstraint(
            "llm_used IN (0, 1)",
            name=op.f("ck_research_reports_llm_used_bool"),
        ),
        sa.CheckConstraint(
            "size_bytes >= 0",
            name=op.f("ck_research_reports_size_bytes_nonneg"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_research_reports")),
        sa.UniqueConstraint("report_uid", name=op.f("uq_research_reports_report_uid")),
    )
    op.create_index("ix_research_reports_report_type", "research_reports", ["report_type"])
    op.create_index(
        "ix_research_reports_primary_company_id", "research_reports", ["primary_company_id"]
    )
    op.create_index("ix_research_reports_event_id", "research_reports", ["event_id"])
    op.create_index("ix_research_reports_generated_at", "research_reports", ["generated_at"])


def downgrade() -> None:
    op.drop_index("ix_research_reports_generated_at", table_name="research_reports")
    op.drop_index("ix_research_reports_event_id", table_name="research_reports")
    op.drop_index("ix_research_reports_primary_company_id", table_name="research_reports")
    op.drop_index("ix_research_reports_report_type", table_name="research_reports")
    op.drop_table("research_reports")
