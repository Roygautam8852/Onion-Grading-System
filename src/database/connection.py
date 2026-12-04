"""SQLAlchemy 2.x database engine, session factory, and initialization helpers.

Defaults to SQLite (with foreign keys and WAL mode enabled) and supports
switching to PostgreSQL via the ``DATABASE_URL`` environment variable.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from src.config import get_settings


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy 2.x ORM models."""


def _prepare_sqlite_path(database_url: str) -> None:
    """Ensure the parent folder exists when using a file-based SQLite URL."""
    url = make_url(database_url)
    if url.get_backend_name() != "sqlite":
        return
    db_path = url.database
    if db_path and db_path != ":memory:":
        Path(db_path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)


def create_db_engine(
    database_url: str | None = None,
    echo: bool | None = None,
) -> Engine:
    """Create a configured SQLAlchemy Engine for SQLite or PostgreSQL."""
    settings = get_settings()
    resolved_url = database_url if database_url is not None else settings.database_url
    resolved_echo = echo if echo is not None else settings.sql_echo

    url = make_url(resolved_url)
    backend = url.get_backend_name()
    engine_kwargs: dict[str, Any] = {
        "echo": resolved_echo,
        "future": True,
        "pool_pre_ping": True,
    }

    if backend == "sqlite":
        _prepare_sqlite_path(resolved_url)
        engine_kwargs["connect_args"] = {"check_same_thread": False}

    engine = create_engine(resolved_url, **engine_kwargs)

    if backend == "sqlite":
        is_memory = url.database in (None, "", ":memory:")

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_connection: Any, _connection_record: Any) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON;")
                if not is_memory:
                    cursor.execute("PRAGMA journal_mode=WAL;")
            finally:
                cursor.close()

    return engine


_default_engine: Engine | None = None
_default_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Return the shared default SQLAlchemy Engine, creating it on first use."""
    global _default_engine
    if _default_engine is None:
        _default_engine = create_db_engine()
    return _default_engine


def reset_engine() -> None:
    """Dispose and clear the cached default engine and session factory (for tests)."""
    global _default_engine, _default_session_factory
    if _default_engine is not None:
        _default_engine.dispose()
    _default_engine = None
    _default_session_factory = None


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Return a SQLAlchemy 2.x ``sessionmaker`` bound to the given or default engine."""
    if engine is not None:
        return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    global _default_session_factory
    if _default_session_factory is None:
        _default_session_factory = sessionmaker(
            bind=get_engine(),
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )
    return _default_session_factory


def init_db(engine: Engine | None = None) -> None:
    """Create all ORM tables if they do not already exist."""
    # Ensure all models are imported before creating metadata.
    import src.database.models  # noqa: F401

    target_engine = engine if engine is not None else get_engine()
    Base.metadata.create_all(bind=target_engine)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session and ensure it is always closed after use."""
    session_factory = get_session_factory()
    db = session_factory()
    try:
        yield db
    finally:
        db.close()
