"""Create Phase 3 financial intelligence schema.

Revision ID: 0002_create_intelligence_schema
Revises: 0001_create_ingestion_schema
Create Date: 2026-12-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002_create_intelligence_schema"
down_revision: str | None = "0001_create_ingestion_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

JSON_TYPE = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("canonical_name", sa.String(length=255), nullable=False),
        sa.Column("legal_name", sa.String(length=255), nullable=True),
        sa.Column("primary_ticker", sa.String(length=32), nullable=True),
        sa.Column("exchange", sa.String(length=64), nullable=True),
        sa.Column("country_code", sa.String(length=16), nullable=True),
        sa.Column("industry", sa.String(length=128), nullable=True),
        sa.Column("sector", sa.String(length=128), nullable=True),
        sa.Column("cik", sa.String(length=16), nullable=True),
        sa.Column("isin", sa.String(length=32), nullable=True),
        sa.Column("website", sa.String(length=500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_companies")),
        sa.UniqueConstraint("cik", name=op.f("uq_companies_cik")),
        sa.UniqueConstraint("isin", name=op.f("uq_companies_isin")),
    )
    op.create_index("ix_companies_canonical_name", "companies", ["canonical_name"])
    op.create_index("ix_companies_primary_ticker", "companies", ["primary_ticker"])
    op.create_index("ix_companies_country_code", "companies", ["country_code"])
    op.create_index("ix_companies_sector", "companies", ["sector"])

    op.create_table(
        "company_identifiers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=False),
        sa.Column("identifier_type", sa.String(length=32), nullable=False),
        sa.Column("identifier_value", sa.String(length=255), nullable=False),
        sa.Column("normalized_value", sa.String(length=255), nullable=False),
        sa.Column("source", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_company_identifiers_company_id_companies"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_company_identifiers")),
        sa.UniqueConstraint(
            "company_id",
            "identifier_type",
            "normalized_value",
            name="uq_company_identifiers_company_type_norm",
        ),
    )
    op.create_index(
        "ix_company_identifiers_type_norm",
        "company_identifiers",
        ["identifier_type", "normalized_value"],
    )

    op.create_table(
        "document_entities",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("entity_text", sa.String(length=255), nullable=False),
        sa.Column("entity_type", sa.String(length=32), nullable=False),
        sa.Column("extraction_method", sa.String(length=64), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("relevance_score", sa.Float(), nullable=False),
        sa.Column("is_primary_company", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("resolution_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "resolution_status IN ('resolved', 'ambiguous', 'unresolved')",
            name=op.f("ck_document_entities_resolution_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_entities_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_document_entities_company_id_companies"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_entities")),
        sa.UniqueConstraint(
            "document_id",
            "entity_text",
            "entity_type",
            name="uq_document_entities_doc_text_type",
        ),
    )
    op.create_index("ix_document_entities_company_id", "document_entities", ["company_id"])
    op.create_index(
        "ix_document_entities_resolution_status", "document_entities", ["resolution_status"]
    )

    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("primary_company_id", sa.Integer(), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=True),
        sa.Column("first_reported_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("importance_score", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("metadata", JSON_TYPE, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('active', 'updated', 'archived')",
            name=op.f("ck_events_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["primary_company_id"],
            ["companies.id"],
            name=op.f("fk_events_primary_company_id_companies"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_events")),
    )
    op.create_index("ix_events_event_type", "events", ["event_type"])
    op.create_index("ix_events_primary_company_id", "events", ["primary_company_id"])
    op.create_index("ix_events_event_date", "events", ["event_date"])
    op.create_index("ix_events_importance_score", "events", ["importance_score"])

    op.create_table(
        "event_documents",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("relationship_type", sa.String(length=32), nullable=False),
        sa.Column("relevance_score", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["event_id"],
            ["events.id"],
            name=op.f("fk_event_documents_event_id_events"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_event_documents_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event_documents")),
        sa.UniqueConstraint("event_id", "document_id", name="uq_event_documents_event_doc"),
    )
    op.create_index("ix_event_documents_document_id", "event_documents", ["document_id"])

    op.create_table(
        "sentiment_results",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("sentiment_label", sa.String(length=16), nullable=False),
        sa.Column("positive_score", sa.Float(), nullable=False),
        sa.Column("negative_score", sa.Float(), nullable=False),
        sa.Column("neutral_score", sa.Float(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("analysis_method", sa.String(length=64), nullable=False),
        sa.Column("model_version", sa.String(length=64), nullable=False),
        sa.Column("analyzed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "sentiment_label IN ('positive', 'negative', 'neutral')",
            name=op.f("ck_sentiment_results_label_valid"),
        ),
        sa.CheckConstraint(
            "positive_score >= 0.0 AND positive_score <= 1.0",
            name=op.f("ck_sentiment_results_pos_range"),
        ),
        sa.CheckConstraint(
            "negative_score >= 0.0 AND negative_score <= 1.0",
            name=op.f("ck_sentiment_results_neg_range"),
        ),
        sa.CheckConstraint(
            "neutral_score >= 0.0 AND neutral_score <= 1.0",
            name=op.f("ck_sentiment_results_neu_range"),
        ),
        sa.CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name=op.f("ck_sentiment_results_conf_range"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_sentiment_results_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["company_id"],
            ["companies.id"],
            name=op.f("fk_sentiment_results_company_id_companies"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sentiment_results")),
    )
    op.create_index("ix_sentiment_results_document_id", "sentiment_results", ["document_id"])
    op.create_index("ix_sentiment_results_company_id", "sentiment_results", ["company_id"])
    op.create_index("ix_sentiment_results_label", "sentiment_results", ["sentiment_label"])
    op.create_index("ix_sentiment_results_analyzed_at", "sentiment_results", ["analyzed_at"])

    op.create_table(
        "document_processing_states",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("processing_version", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("summary_text", sa.Text(), nullable=True),
        sa.Column("summary_type", sa.String(length=32), nullable=True),
        sa.Column("summary_completeness", sa.String(length=32), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending', 'completed', 'partially_completed', 'failed', 'skipped')",
            name=op.f("ck_document_processing_states_status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_document_processing_states_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_document_processing_states")),
        sa.UniqueConstraint("document_id", name=op.f("uq_document_processing_states_document_id")),
    )
    op.create_index("ix_doc_proc_states_status", "document_processing_states", ["status"])
    op.create_index(
        "ix_doc_proc_states_processed_at", "document_processing_states", ["processed_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_doc_proc_states_processed_at", table_name="document_processing_states")
    op.drop_index("ix_doc_proc_states_status", table_name="document_processing_states")
    op.drop_table("document_processing_states")
    op.drop_index("ix_sentiment_results_analyzed_at", table_name="sentiment_results")
    op.drop_index("ix_sentiment_results_label", table_name="sentiment_results")
    op.drop_index("ix_sentiment_results_company_id", table_name="sentiment_results")
    op.drop_index("ix_sentiment_results_document_id", table_name="sentiment_results")
    op.drop_table("sentiment_results")
    op.drop_index("ix_event_documents_document_id", table_name="event_documents")
    op.drop_table("event_documents")
    op.drop_index("ix_events_importance_score", table_name="events")
    op.drop_index("ix_events_event_date", table_name="events")
    op.drop_index("ix_events_primary_company_id", table_name="events")
    op.drop_index("ix_events_event_type", table_name="events")
    op.drop_table("events")
    op.drop_index("ix_document_entities_resolution_status", table_name="document_entities")
    op.drop_index("ix_document_entities_company_id", table_name="document_entities")
    op.drop_table("document_entities")
    op.drop_index("ix_company_identifiers_type_norm", table_name="company_identifiers")
    op.drop_table("company_identifiers")
    op.drop_index("ix_companies_sector", table_name="companies")
    op.drop_index("ix_companies_country_code", table_name="companies")
    op.drop_index("ix_companies_primary_ticker", table_name="companies")
    op.drop_index("ix_companies_canonical_name", table_name="companies")
    op.drop_table("companies")
