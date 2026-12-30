"""Add nullable abstention_source column to rag_eval_answer_results.

Revision ID: 0008_phase21_abstention_source
Revises: 0007_phase20_rag_eval_tables
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_phase21_abstention_source"
down_revision: str | None = "0007_phase20_rag_eval_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "rag_eval_answer_results",
        sa.Column("abstention_source", sa.String(length=24), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("rag_eval_answer_results", "abstention_source")
