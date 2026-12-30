"""Shared pytest fixtures for DerwiGo backend tests (Issue #1, #6, & #8)."""

from __future__ import annotations

import os
from collections.abc import Generator
from typing import Any

import pytest
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.elements import TextClause


# Test-only SQLite compiler hooks registered once at module import so isolated
# in-memory unit tests can execute real SQLAlchemy queries over Postgres ORM models.
@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_: Any, compiler: Any, **kw: Any) -> str:
    return "JSON"


@compiles(PGUUID, "sqlite")
def _compile_uuid_sqlite(type_: Any, compiler: Any, **kw: Any) -> str:
    return "CHAR(36)"


@compiles(TextClause, "sqlite")
def _compile_text_clause_sqlite(element: Any, compiler: Any, **kw: Any) -> str:
    return element.text.replace("::jsonb", "")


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

    def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self.execute(statement, *args, **kwargs)

    def get(self, *args: Any, **kwargs: Any) -> None:
        self.execute("SELECT 1")

    def rollback(self) -> None:
        return None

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


def _is_usable_test_db_url(raw_url: str) -> bool:
    """Return True only when TEST_DATABASE_URL is filled with a real (non-placeholder) host."""
    cleaned = raw_url.strip()
    if not cleaned:
        return False
    placeholder_markers = ("TEST_HOST", "USER:PASSWORD@HOST", "<YOUR_")
    return not any(marker in cleaned for marker in placeholder_markers)


def _create_sqlite_test_engine() -> Any:
    """Create an isolated in-memory SQLite engine compatible with DerwiGo's 12 ORM tables.

    Dipakai otomatis sebagai fallback lokal/offline saat `TEST_DATABASE_URL` belum diisi
    (atau masih berisi placeholder `TEST_HOST` dari `.env.example`).
    """
    from sqlalchemy import create_engine, event
    from sqlalchemy.pool import StaticPool

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(dbapi_connection: Any, _: Any) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


@pytest.fixture()
def test_database_url() -> str:
    """Read TEST_DATABASE_URL from env or backend/.env, or skip cleanly."""
    from backend.app.config import get_settings

    url = (os.getenv("TEST_DATABASE_URL") or get_settings().test_database_url).strip()
    if not _is_usable_test_db_url(url):
        pytest.skip(
            "TEST_DATABASE_URL belum diset (atau masih berisi placeholder TEST_HOST). "
            "Isi dengan URL branch Neon uji terpisah di backend/.env untuk menjalankan "
            "tes integrasi PostgreSQL."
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
def demo_headers(isolated_db_session: Any) -> dict[str, str]:
    """Header sesi Demo 1-Klik aktif resmi tersimpan di DB uji (E1-S2, E3-S1a, RULE-02)."""
    from backend.app.demo_session import activate_demo_session

    activated = activate_demo_session(isolated_db_session)
    return {"X-Demo-Session": activated.session_token}


@pytest.fixture()
def isolated_db_session() -> Generator[Any, None, None]:
    """Sesi DB terisolasi dengan 'amplop uji' (savepoint rollback) & seed baseline segar.

    Cara kerja (SQLAlchemy 2.0):
    1. Jika `TEST_DATABASE_URL` aktif (bukan placeholder `TEST_HOST`), pakai PostgreSQL
       Neon uji; jika belum diset, pakai fallback SQLite in-memory (`PRAGMA foreign_keys=ON`).
    2. Membuka 1 transaksi induk (outer_tx) dan memakai `join_transaction_mode="create_savepoint"`
       sehingga panggilan `db.commit()` di dalam service hanya menyimpan ke savepoint sementara.
    3. Saat teardown, `outer_tx.rollback()` mengembalikan database uji ke kondisi semula
       secara bersih tanpa meninggalkan sampah antar-tes.
    """
    from sqlalchemy import create_engine, delete
    from sqlalchemy.orm import Session

    from backend.app.config import get_settings, normalize_database_url
    from backend.app.database import Base
    from backend.app.models import (
        AgentRun,
        AuditLog,
        Batch,
        Branch,
        DailyQuotaUsage,
        DemoSession,
        HitlQueue,
        Ingredient,
        PurchaseOrder,
        SalesLog,
        Supplier,
        TransferTicket,
    )
    from backend.app.seed import seed_baseline

    raw_test_url = (
        os.getenv("TEST_DATABASE_URL") or get_settings().test_database_url
    ).strip()
    if _is_usable_test_db_url(raw_test_url):
        engine = create_engine(
            normalize_database_url(raw_test_url),
            pool_pre_ping=True,
        )
    else:
        engine = _create_sqlite_test_engine()

    Base.metadata.create_all(bind=engine)

    connection = engine.connect()
    outer_tx = connection.begin()
    session = Session(
        bind=connection,
        autocommit=False,
        autoflush=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        # Bersihkan seluruh baris di dalam transaksi induk agar timestamp seeder selalu segar
        for model in (
            DemoSession,
            DailyQuotaUsage,
            AgentRun,
            AuditLog,
            PurchaseOrder,
            TransferTicket,
            HitlQueue,
            SalesLog,
            Batch,
            Supplier,
            Ingredient,
            Branch,
        ):
            session.execute(delete(model))
        session.flush()
        seed_baseline(session)
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()
        engine.dispose()


@pytest.fixture()
def api_client(isolated_db_session: Any) -> Generator[Any, None, None]:
    """FastAPI TestClient yang diarahkan ke `isolated_db_session` via dependency_overrides."""
    from fastapi.testclient import TestClient

    from backend.app.database import get_db
    from backend.app.main import app

    def _override_get_db() -> Generator[Any, None, None]:
        yield isolated_db_session

    app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.fixture()
def seeded_session_factory() -> Generator[Any, None, None]:
    """Provide an isolated in-memory SQLite sessionmaker seeded via seed_baseline()."""
    from sqlalchemy.orm import sessionmaker

    from backend.app import models  # noqa: F401 — ensure ORM models register on Base.metadata
    from backend.app.database import Base
    from backend.app.seed import seed_baseline

    engine = _create_sqlite_test_engine()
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
