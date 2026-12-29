"""Alembic migration environment wired to FinNews settings and SQLAlchemy Base."""

from logging.config import fileConfig

from sqlalchemy import create_engine, pool, text

from alembic import context

# Import ORM model modules here as they are introduced in Phase 2+.
from app import models  # noqa: F401
from app.core.config import get_settings
from app.db.base import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

settings = get_settings()
database_url = settings.normalized_database_url
# Escape % for configparser interpolation when passwords contain URL-encoded characters.
config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))

target_metadata = Base.metadata


def _ensure_wide_alembic_version_table(connection: object) -> None:
    """Widen alembic_version.version_num to VARCHAR(64) on PostgreSQL.

    Revision IDs such as `0003_create_knowledge_base_schema` (33 chars) exceed
    Alembic's default VARCHAR(32) column width on PostgreSQL.
    """
    conn = connection
    if getattr(conn, "dialect", None) is None or conn.dialect.name != "postgresql":  # type: ignore[attr-defined]
        return
    conn.execute(  # type: ignore[attr-defined]
        text(
            "CREATE TABLE IF NOT EXISTS alembic_version ("
            "version_num VARCHAR(64) NOT NULL, "
            "CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)"
            ")"
        )
    )
    current_len = conn.execute(  # type: ignore[attr-defined]
        text(
            "SELECT character_maximum_length FROM information_schema.columns "
            "WHERE table_schema = current_schema() "
            "AND table_name = 'alembic_version' "
            "AND column_name = 'version_num'"
        )
    ).scalar()
    if current_len is not None and current_len < 64:
        conn.execute(  # type: ignore[attr-defined]
            text("ALTER TABLE alembic_version ALTER COLUMN version_num TYPE VARCHAR(64)")
        )
    conn.commit()  # type: ignore[attr-defined]


def run_migrations_offline() -> None:
    """Run migrations in offline mode without an active DB connection."""
    context.configure(
        url=database_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in online mode against the configured database."""
    connectable = create_engine(database_url, poolclass=pool.NullPool)

    with connectable.connect() as connection:
        _ensure_wide_alembic_version_table(connection)
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
