"""Lazy SQLAlchemy engine and session management for PostgreSQL."""

from __future__ import annotations

import logging
import time
from collections.abc import Generator
from typing import Any

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Create and cache the SQLAlchemy engine on first use."""
    global _engine
    if _engine is None:
        settings = get_settings()
        db_url = settings.normalized_database_url
        connect_args: dict[str, object] = {}
        if db_url.startswith("postgresql"):
            connect_args["connect_timeout"] = settings.database_connect_timeout_seconds
        _engine = create_engine(
            db_url,
            pool_pre_ping=True,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            connect_args=connect_args,
        )
        if db_url.startswith("postgresql"):

            @event.listens_for(_engine, "connect")
            def _register_pgvector(dbapi_conn: Any, _connection_record: Any) -> None:
                try:
                    from pgvector.psycopg import register_vector

                    register_vector(dbapi_conn)
                except Exception:
                    # Non-fatal when the `vector` extension has not been enabled yet.
                    pass
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the cached SQLAlchemy sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a scoped database session."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_health() -> tuple[bool, float | None, str]:
    """Execute a lightweight SELECT 1 probe without leaking credentials."""
    start = time.perf_counter()
    try:
        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return True, latency_ms, "PostgreSQL connection verified."
    except SQLAlchemyError as exc:
        logger.warning("Database readiness check failed: %s", type(exc).__name__)
        return False, None, "Database connection unavailable."
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.warning("Unexpected database probe error: %s", type(exc).__name__)
        return False, None, "Database check failed."


def dispose_engine() -> None:
    """Dispose cached engine connections on application shutdown."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _session_factory = None
