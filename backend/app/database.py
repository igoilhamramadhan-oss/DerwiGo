"""SQLAlchemy 2.0 database engine & lazy session factory (Neon-friendly)."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from backend.app.config import get_settings


class Base(DeclarativeBase):
    """Shared declarative base for all 9 DerwiGo core ORM models."""


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Create the SQLAlchemy engine lazily so unit tests can import without DATABASE_URL."""
    global _engine, _session_factory
    if _engine is None:
        url = get_settings().normalized_database_url
        if not url:
            raise RuntimeError(
                "DATABASE_URL belum dikonfigurasi. Salin backend/.env.example ke "
                "backend/.env dan isi URL koneksi PostgreSQL Neon."
            )
        _engine = create_engine(url, pool_pre_ping=True)
        _session_factory = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=_engine,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Return the initialized sessionmaker."""
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding one scoped SQLAlchemy session per request."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
