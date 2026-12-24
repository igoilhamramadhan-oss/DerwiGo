"""Shared pytest fixtures for DerwiGo backend tests (Issue #1 / E1-S1a)."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import pytest


class HealthySessionStub:
    """Minimal DB session stub representing a healthy PostgreSQL connection."""

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> int:
        return 1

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
