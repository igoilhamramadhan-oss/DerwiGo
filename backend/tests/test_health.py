"""Unit & endpoint tests for /api/health and DATABASE_URL normalization (Issue #1)."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from fastapi.testclient import TestClient

from backend.app.config import normalize_database_url
from backend.app.database import get_db
from backend.app.main import app


def test_normalize_database_url_postgres_scheme() -> None:
    raw = "postgres://user:pass@ep-demo.neon.tech/neondb?sslmode=require"
    assert (
        normalize_database_url(raw)
        == "postgresql+psycopg://user:pass@ep-demo.neon.tech/neondb?sslmode=require"
    )


def test_normalize_database_url_postgresql_scheme() -> None:
    raw = "postgresql://user:pass@ep-demo.neon.tech/neondb?sslmode=require"
    assert (
        normalize_database_url(raw)
        == "postgresql+psycopg://user:pass@ep-demo.neon.tech/neondb?sslmode=require"
    )


def test_normalize_database_url_preserves_explicit_driver_and_sqlite() -> None:
    psycopg_url = "postgresql+psycopg://user:pass@localhost:5432/derwigo"
    asyncpg_url = "postgresql+asyncpg://user:pass@localhost:5432/derwigo"
    sqlite_url = "sqlite:///:memory:"

    assert normalize_database_url(psycopg_url) == psycopg_url
    assert normalize_database_url(asyncpg_url) == asyncpg_url
    assert normalize_database_url(sqlite_url) == sqlite_url


def test_health_returns_200_when_database_connected(
    healthy_db_override: Any,
) -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        yield healthy_db_override

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        response = client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_health_returns_503_safely_when_database_fails(
    failing_db_override: Any,
) -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        yield failing_db_override

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        response = client.get("/api/health")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    assert response.json() == {"status": "degraded", "database": "unavailable"}

    raw_body = response.text
    assert "secret_password_123" not in raw_body
    assert "neon.tech" not in raw_body
    assert "Traceback" not in raw_body
