"""Shared pytest fixtures for DerwiGo backend tests (Issue #1 & Issue #8)."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.schema import CreateTable


# Test-only SQLite compiler hooks registered once at module import so isolated
# in-memory unit tests can execute real SQLAlchemy queries over Postgres ORM models.
@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_: Any, compiler: Any, **kw: Any) -> str:
    return "JSON"


@compiles(PGUUID, "sqlite")
def _compile_uuid_sqlite(type_: Any, compiler: Any, **kw: Any) -> str:
    return "CHAR(36)"


@compiles(CreateTable, "sqlite")
def _compile_create_table_sqlite(element: Any, compiler: Any, **kw: Any) -> str:
    return compiler.visit_create_table(element, **kw).replace("'[]'::jsonb", "'[]'")


class HealthySessionStub:
    """Minimal DB session stub representing a healthy PostgreSQL connection."""

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> int:
        return 1

    def get(self, *args: Any, **kwargs: Any) -> None:
        return None

    def close(self) -> None:
        return None


class FailingSessionStub:
    """Minimal DB session stub simulating a broken connection with sensitive info."""

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        from sqlalchemy.exc import OperationalError

        raise OperationalError(
            statement="SELECT 1",
            params={},
            orig=RuntimeError(
                "password authentication failed for secret_password_123@ep-demo.neon.tech"
            ),
        )

    def get(self, *args: Any, **kwargs: Any) -> None:
        self.execute("SELECT 1")

    def close(self) -> None:
        return None


@pytest.fixture()
def healthy_db_override() -> Generator[HealthySessionStub, None, None]:
    """Provide a stub session that succeeds on health-check queries."""
    yield HealthySessionStub()


@pytest.fixture()
def failing_db_override() -> Generator[FailingSessionStub, None, None]:
    """Provide a stub session that raises OperationalError with fake credentials."""
    yield FailingSessionStub()


@pytest.fixture()
def test_database_url() -> str:
    """Read TEST_DATABASE_URL from env or backend/.env, or skip cleanly."""
    from backend.app.config import get_settings

    url = (os.getenv("TEST_DATABASE_URL") or get_settings().test_database_url).strip()
    if not url:
        pytest.skip(
            "TEST_DATABASE_URL belum diset. Isi dengan URL branch Neon uji terpisah "
            "di backend/.env untuk menjalankan tes integrasi PostgreSQL."
        )
    return url


@pytest.fixture()
def db_session(test_database_url: str) -> Generator[Any, None, None]:
    """Create a real SQLAlchemy session against TEST_DATABASE_URL and clean up."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend.app import models  # noqa: F401 — ensure ORM models register on Base.metadata
    from backend.app.config import normalize_database_url
    from backend.app.database import Base

    engine = create_engine(
        normalize_database_url(test_database_url),
        pool_pre_ping=True,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()
        engine.dispose()


@pytest.fixture()
def seeded_session_factory() -> Generator[Any, None, None]:
    """Provide an isolated in-memory SQLite sessionmaker seeded via seed_baseline()."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool

    from backend.app import models  # noqa: F401 — ensure ORM models register on Base.metadata
    from backend.app.database import Base
    from backend.app.seed import seed_baseline

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as session:
        seed_baseline(session)

    try:
        yield TestingSessionLocal
    finally:
        engine.dispose()


@pytest.fixture()
def seeded_db(seeded_session_factory: Any) -> Generator[Any, None, None]:
    """Yield one isolated SQLAlchemy session pre-populated with baseline seed data."""
    with seeded_session_factory() as session:
        yield session
