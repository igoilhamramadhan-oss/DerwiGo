"""Endpoint & OpenAPI contract tests for /api/branches and /api/demo/* (Issue #5 / E1-S2)."""

from __future__ import annotations

import json
from collections.abc import Generator
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient

from backend.app.database import get_db
from backend.app.main import app

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"


class _ScalarResultStub:
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def all(self) -> list[Any]:
        return self._items


class _ExecuteResultStub:
    def __init__(self, items: list[Any]) -> None:
        self._items = items

    def scalars(self) -> _ScalarResultStub:
        return _ScalarResultStub(self._items)


class _BranchSessionStub:
    """DB session stub returning pre-configured Branch-like rows on execute().scalars()."""

    def __init__(self, branches: list[Any]) -> None:
        self._branches = branches

    def execute(self, statement: Any) -> _ExecuteResultStub:
        return _ExecuteResultStub(self._branches)

    def close(self) -> None:
        return None


def _sample_branch_rows() -> list[SimpleNamespace]:
    return [
        SimpleNamespace(
            id="CBG-A",
            code="CBG-A",
            name="Dapur Pusat Kemang",
            location="Jakarta Selatan",
            transfer_cost_base_idr=Decimal("25000.00"),
        ),
        SimpleNamespace(
            id="CBG-B",
            code="CBG-B",
            name="Cabang Senopati",
            location="Jakarta Selatan",
            transfer_cost_base_idr=Decimal("25000.00"),
        ),
        SimpleNamespace(
            id="CBG-C",
            code="CBG-C",
            name="Cabang Tebet",
            location="Jakarta Selatan",
            transfer_cost_base_idr=Decimal("30000.00"),
        ),
    ]


def test_list_branches_returns_ordered_branch_summaries() -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        yield _BranchSessionStub(_sample_branch_rows())

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        response = client.get("/api/branches")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert len(payload) == 3
    assert [row["code"] for row in payload] == ["CBG-A", "CBG-B", "CBG-C"]
    assert payload[0]["name"] == "Dapur Pusat Kemang"
    assert payload[0]["transfer_cost_base_idr"] == 25000.0
    assert payload[0]["health_status"] == "SAFE"
    assert payload[0]["expiring_batch_count"] == 0
    assert payload[0]["critical_ingredient_count"] == 0


def test_list_branches_returns_empty_list_when_no_branches_seeded() -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        yield _BranchSessionStub([])

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        response = client.get("/api/branches")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == []


def test_list_branches_returns_503_error_response_when_db_fails(
    failing_db_override: Any,
) -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        yield failing_db_override

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        response = client.get("/api/branches")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
    payload = response.json()
    assert payload["code"] == "DATABASE_UNAVAILABLE"
    assert isinstance(payload["message"], str) and len(payload["message"]) > 0

    raw_body = response.text
    assert "secret_password_123" not in raw_body
    assert "neon.tech" not in raw_body
    assert "Traceback" not in raw_body


def test_demo_activate_and_status_lifecycle() -> None:
    from backend.app.demo_session import clear_demo_sessions

    clear_demo_sessions()
    client = TestClient(app)

    initial_status = client.get("/api/demo/status")
    assert initial_status.status_code == 200
    initial_data = initial_status.json()
    assert initial_data["session_active"] is False
    assert initial_data["session_runs_used"] == 0
    assert initial_data["session_runs_limit"] == 5
    assert initial_data["daily_runs_limit"] == 40
    assert initial_data["replay_mode"] is False

    activated = client.post("/api/demo/activate")
    assert activated.status_code == 200
    activate_data = activated.json()
    token = activate_data["session_token"]
    assert isinstance(token, str) and len(token) > 10
    assert activate_data["role_default"] == "MANAGER"
    assert "demo-manager@derwigo.id" in activate_data["demo_credentials_note"]
    assert activate_data["status"]["session_active"] is True
    assert activate_data["status"]["session_runs_limit"] == 5

    active_status = client.get("/api/demo/status", headers={"X-Demo-Session": token})
    assert active_status.status_code == 200
    assert active_status.json()["session_active"] is True

    invalid_status = client.get(
        "/api/demo/status", headers={"X-Demo-Session": "invalid-token-xyz"}
    )
    assert invalid_status.status_code == 200
    assert invalid_status.json()["session_active"] is False

    clear_demo_sessions()


def test_endpoints_align_with_openapi_baseline_schemas() -> None:
    from backend.app.demo_session import clear_demo_sessions

    clear_demo_sessions()
    spec = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]

    def _override_get_db() -> Generator[Any, None, None]:
        yield _BranchSessionStub(_sample_branch_rows())

    app.dependency_overrides[get_db] = _override_get_db
    try:
        client = TestClient(app)
        branches_payload = client.get("/api/branches").json()
        activate_payload = client.post("/api/demo/activate").json()
        status_payload = client.get("/api/demo/status").json()
    finally:
        app.dependency_overrides.clear()
        clear_demo_sessions()

    for required_field in schemas["BranchSummary"]["required"]:
        assert required_field in branches_payload[0]

    for required_field in schemas["DemoActivateResponse"]["required"]:
        assert required_field in activate_payload

    for required_field in schemas["DemoStatusResponse"]["required"]:
        assert required_field in status_payload
