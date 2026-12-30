"""Endpoint, Gemini Tool Calling stub, SSE stream, & OpenAPI contract tests (Issue #8 / E1-S3)."""

from __future__ import annotations

import json
import uuid
from collections.abc import Generator
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from backend.app import agent
from backend.app.config import Settings
from backend.app.database import get_db, get_session_factory
from backend.app.demo_session import clear_demo_sessions
from backend.app.main import app
from backend.app.models import HitlQueue, PurchaseOrder, TransferTicket
from backend.app.tools import TOOL_SEQUENCE

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"


def _parse_sse_events(raw_text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in raw_text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: ") :]))
    return events


def _activate_demo_token(client: TestClient) -> str:
    resp = client.post("/api/demo/activate")
    assert resp.status_code == 200
    return str(resp.json()["session_token"])


def _override_db_dependencies(seeded_session_factory: Any) -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        with seeded_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_session_factory] = lambda: seeded_session_factory


class _FakeGeminiModels:
    """Stub for google-genai client.models supporting scripted tool calls or failures."""

    def __init__(self, fail_on_call: int | None = None, secret_key: str = "") -> None:
        self.call_count = 0
        self.fail_on_call = fail_on_call
        self.secret_key = secret_key

    def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.call_count += 1
        if self.fail_on_call is not None and self.call_count == self.fail_on_call:
            raise RuntimeError(
                f"503 upstream Gemini timeout with key={self.secret_key}"
            )

        idx = min(self.call_count - 1, len(TOOL_SEQUENCE) - 1)
        tool_name = TOOL_SEQUENCE[idx]
        if tool_name == "stage_operational_drafts":
            # Include bogus numeric keys to prove RunContext ignores LLM numeric hallucinations
            args: dict[str, Any] = {
                "reasoning_summary": (
                    "Transfer FEFO 7.5 kg dari CBG-B menyelamatkan Salmon sebelum kedaluwarsa, "
                    "dilanjutkan PO cadangan ke SUP-BACKUP."
                ),
                "proposed_transfer_qty": 9999,
                "proposed_po_qty": 8888,
            }
        else:
            args = {"step_note": f"Menjalankan langkah {self.call_count}: {tool_name}"}

        fn_call = SimpleNamespace(name=tool_name, args=args)
        part = SimpleNamespace(function_call=fn_call, text=None)
        candidate = SimpleNamespace(content=SimpleNamespace(parts=[part]))
        return SimpleNamespace(candidates=[candidate], function_calls=[fn_call], text=None)


class _FakeGeminiClient:
    def __init__(self, fail_on_call: int | None = None, secret_key: str = "") -> None:
        self.models = _FakeGeminiModels(fail_on_call=fail_on_call, secret_key=secret_key)


@pytest.fixture(autouse=True)
def _reset_in_memory_stores() -> Generator[None, None, None]:
    clear_demo_sessions()
    agent.clear_agent_runs()
    yield
    app.dependency_overrides.clear()
    clear_demo_sessions()
    agent.clear_agent_runs()


def test_list_suppliers_returns_catalog_and_optional_effective_price(
    seeded_session_factory: Any,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    client = TestClient(app)

    plain = client.get("/api/suppliers")
    assert plain.status_code == 200
    items = plain.json()
    assert len(items) == 3
    by_id = {item["id"]: item for item in items}
    assert by_id["SUP-PRIMARY"]["price_multiplier"] == 1.0
    assert by_id["SUP-BACKUP"]["price_multiplier"] == 1.18
    assert by_id["SUP-EMERGENCY"]["price_multiplier"] == 1.35
    assert by_id["SUP-PRIMARY"]["unit_price_idr"] == 0.0

    priced = client.get("/api/suppliers", params={"ingredient_id": "BHM-SALMON"})
    assert priced.status_code == 200
    priced_by_id = {item["id"]: item for item in priced.json()}
    assert priced_by_id["SUP-PRIMARY"]["unit_price_idr"] == 185000.0
    assert priced_by_id["SUP-BACKUP"]["unit_price_idr"] == 218300.0
    assert priced_by_id["SUP-EMERGENCY"]["unit_price_idr"] == 249750.0

    missing = client.get("/api/suppliers", params={"ingredient_id": "NO-SUCH-ITEM"})
    assert missing.status_code == 404
    assert missing.json()["code"] == "INGREDIENT_NOT_FOUND"


def test_list_suppliers_returns_503_safely_when_db_fails(
    failing_db_override: Any,
) -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        yield failing_db_override

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    response = client.get("/api/suppliers")

    assert response.status_code == 503
    assert response.json()["code"] == "DATABASE_UNAVAILABLE"
    assert "secret_password_123" not in response.text
    assert "Traceback" not in response.text


def test_what_if_rejects_unauthorized_invalid_not_found_and_db_error(
    seeded_session_factory: Any,
    failing_db_override: Any,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    client = TestClient(app)

    # 1) Read-only preview (no X-Demo-Session) -> 401
    unauth = client.post(
        "/api/agent/what-if",
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert unauth.status_code == 401
    assert unauth.json()["code"] == "UNAUTHORIZED_DEMO"

    token = _activate_demo_token(client)
    headers = {"X-Demo-Session": token}

    # 2) demand_multiplier < 1 -> 422
    bad_mult = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY", "demand_multiplier": 0.5},
    )
    assert bad_mult.status_code == 422

    # 3) CUSTOM missing target_branch_id / target_ingredient_id -> 422
    bad_custom = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "CUSTOM"},
    )
    assert bad_custom.status_code == 422

    # 4) Unknown branch -> 404
    missing_branch = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={
            "scenario_code": "CUSTOM",
            "target_branch_id": "CBG-GHOST",
            "target_ingredient_id": "BHM-SALMON",
            "demand_multiplier": 2.0,
        },
    )
    assert missing_branch.status_code == 404
    assert missing_branch.json()["code"] == "BRANCH_NOT_FOUND"

    # 5) Database unavailable during lookup -> 503 safe ErrorResponse
    def _override_fail_db() -> Generator[Any, None, None]:
        yield failing_db_override

    app.dependency_overrides[get_db] = _override_fail_db
    db_err = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert db_err.status_code == 503
    assert db_err.json()["code"] == "DATABASE_UNAVAILABLE"
    assert "secret_password_123" not in db_err.text


def test_what_if_and_sse_stream_deterministic_fallback_and_replay_buffer(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    monkeypatch.setattr(
        "backend.app.demo_session.get_settings",
        lambda: Settings(gemini_api_key=""),
    )
    client = TestClient(app)
    token = _activate_demo_token(client)

    start = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert start.status_code == 202
    start_body = start.json()
    run_id = start_body["run_id"]
    assert uuid.UUID(run_id)
    assert start_body["mode"] == "REPLAY_MODE"
    assert start_body["stream_url"] == f"/api/agent/runs/{run_id}/stream"
    assert start_body["checkpoint_step"] == 0

    stream_resp = client.get(start_body["stream_url"])
    assert stream_resp.status_code == 200
    assert stream_resp.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse_events(stream_resp.text)

    # Expect RUNNING + terminal event for each of the 5 tools
    completed_tools = [
        evt["tool_name"]
        for evt in events
        if evt["status"] in ("REPLAYED", "INTERRUPTED_HITL")
    ]
    assert tuple(completed_tools) == TOOL_SEQUENCE
    assert all(evt["replay_mode"] is True for evt in events)
    assert events[-1]["status"] == "INTERRUPTED_HITL"
    assert events[-1]["draft_id"] is not None

    with seeded_session_factory() as db:
        assert int(db.scalar(select(func.count()).select_from(HitlQueue)) or 0) == 1
        assert int(db.scalar(select(func.count()).select_from(TransferTicket)) or 0) == 0
        assert int(db.scalar(select(func.count()).select_from(PurchaseOrder)) or 0) == 0

    # Re-opening stream replays buffer cleanly without inserting a duplicate HITL row
    replay_resp = client.get(start_body["stream_url"])
    assert replay_resp.status_code == 200
    assert _parse_sse_events(replay_resp.text) == events
    with seeded_session_factory() as db:
        assert int(db.scalar(select(func.count()).select_from(HitlQueue)) or 0) == 1


def test_sse_stream_returns_404_for_missing_or_non_uuid_and_409_when_running(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    monkeypatch.setattr(
        "backend.app.demo_session.get_settings",
        lambda: Settings(gemini_api_key=""),
    )
    client = TestClient(app)

    bad_format = client.get("/api/agent/runs/bukan-uuid-valid/stream")
    assert bad_format.status_code == 404
    assert bad_format.json()["code"] == "AGENT_RUN_NOT_FOUND"

    unknown_uuid = client.get(f"/api/agent/runs/{uuid.uuid4()}/stream")
    assert unknown_uuid.status_code == 404
    assert unknown_uuid.json()["code"] == "AGENT_RUN_NOT_FOUND"

    token = _activate_demo_token(client)
    start = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    run_id = start.json()["run_id"]
    record = agent.get_agent_run(run_id)
    assert record is not None
    record.status = "RUNNING"

    conflict = client.get(f"/api/agent/runs/{run_id}/stream")
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "AGENT_RUN_IN_PROGRESS"


def test_live_gemini_stub_runs_5_turns_and_blocks_numeric_hallucination(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    fake_client = _FakeGeminiClient()
    monkeypatch.setattr(
        "backend.app.demo_session.get_settings",
        lambda: Settings(gemini_api_key="fake-live-key", gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr(
        "backend.app.agent.get_settings",
        lambda: Settings(gemini_api_key="fake-live-key", gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr("backend.app.agent.build_gemini_client", lambda api_key: fake_client)

    client = TestClient(app)
    token = _activate_demo_token(client)
    start = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert start.status_code == 202
    assert start.json()["mode"] == "LIVE_GEMINI"

    stream_resp = client.get(start.json()["stream_url"])
    assert stream_resp.status_code == 200
    events = _parse_sse_events(stream_resp.text)

    assert fake_client.models.call_count == 5
    assert all(evt["replay_mode"] is False for evt in events)
    assert events[-1]["status"] == "INTERRUPTED_HITL"
    draft_id = uuid.UUID(str(events[-1]["draft_id"]))

    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, draft_id)
        assert draft is not None
        assert draft.status == "PENDING_APPROVAL"
        assert "Transfer FEFO 7.5 kg" in draft.reasoning_summary
        # Must use deterministic RunContext numbers, NEVER the bogus 9999/8888 from LLM args
        assert draft.proposed_transfer_qty == Decimal("7.50")
        assert draft.proposed_po_qty == Decimal("10.50")


def test_live_gemini_error_emits_failed_saves_checkpoint_and_sanitizes_secret(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    secret_key = "AIzaSy-SUPER-SECRET-TEST-KEY"
    _override_db_dependencies(seeded_session_factory)
    fake_client = _FakeGeminiClient(fail_on_call=3, secret_key=secret_key)
    monkeypatch.setattr(
        "backend.app.demo_session.get_settings",
        lambda: Settings(gemini_api_key=secret_key, gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr(
        "backend.app.agent.get_settings",
        lambda: Settings(gemini_api_key=secret_key, gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr("backend.app.agent.build_gemini_client", lambda api_key: fake_client)

    client = TestClient(app)
    token = _activate_demo_token(client)
    start = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    run_id = start.json()["run_id"]
    stream_resp = client.get(start.json()["stream_url"])

    assert stream_resp.status_code == 200
    assert secret_key not in stream_resp.text
    events = _parse_sse_events(stream_resp.text)
    assert events[-1]["status"] == "FAILED"
    assert events[-1]["step_index"] == 3
    assert events[-1]["tool_name"] == "compare_supplier_catalog"

    record = agent.get_agent_run(run_id)
    assert record is not None
    assert record.status == "FAILED"
    assert record.checkpoint_step == 2
    assert secret_key not in (record.error_message or "")

    # Re-opening stream after FAILED replays buffered events without calling Gemini again
    reconnect_resp = client.get(start.json()["stream_url"])
    assert reconnect_resp.status_code == 200
    assert _parse_sse_events(reconnect_resp.text) == events
    assert fake_client.models.call_count == 3

    with seeded_session_factory() as db:
        assert int(db.scalar(select(func.count()).select_from(HitlQueue)) or 0) == 0


def test_new_endpoints_align_with_openapi_baseline_schemas(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    monkeypatch.setattr(
        "backend.app.demo_session.get_settings",
        lambda: Settings(gemini_api_key=""),
    )
    spec = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]

    client = TestClient(app)
    suppliers_payload = client.get("/api/suppliers").json()
    token = _activate_demo_token(client)
    start_payload = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    ).json()
    events = _parse_sse_events(client.get(start_payload["stream_url"]).text)

    supplier_schema = schemas.get("SupplierResponse") or schemas["Supplier"]
    supplier_required = (
        supplier_schema["required"]
        if "required" in supplier_schema
        else schemas["SupplierCreate"]["required"] + supplier_schema["allOf"][1]["required"]
    )
    for required_field in supplier_required:
        assert required_field in suppliers_payload[0]

    for required_field in schemas["AgentRunStartResponse"]["required"]:
        assert required_field in start_payload

    trace_required = (
        schemas["AgentTraceEvent"]["required"]
        if "AgentTraceEvent" in schemas
        else ["run_id", "step_index", "tool_name", "status", "summary", "timestamp"]
    )
    for required_field in trace_required:
        assert required_field in events[-1]


def test_live_gemini_off_order_reply_uses_user_text_turn_not_invalid_function_response(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When Gemini replies plain text or wrong tool name, next turn must stay protocol-valid."""

    class _MisbehavingGeminiModels:
        def __init__(self) -> None:
            self.call_count = 0
            self.recorded_tail_parts: list[Any] = []

        def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
            self.call_count += 1
            if self.call_count > 1:
                last_turn = contents[-1]
                self.recorded_tail_parts.append(last_turn.parts[0])

            # Turn 1: plain text reply (no function_call)
            if self.call_count == 1:
                text_part = SimpleNamespace(function_call=None, text="Saya akan cek stok dulu.")
                cand = SimpleNamespace(content=SimpleNamespace(parts=[text_part]))
                return SimpleNamespace(candidates=[cand], function_calls=[], text="Saya akan cek stok dulu.")

            # Turn 2: wrong tool name (off-order)
            if self.call_count == 2:
                wrong_call = SimpleNamespace(name="stage_operational_drafts", args={})
                wrong_part = SimpleNamespace(function_call=wrong_call, text=None)
                cand = SimpleNamespace(content=SimpleNamespace(parts=[wrong_part]))
                return SimpleNamespace(candidates=[cand], function_calls=[wrong_call], text=None)

            # Turns 3-5: exact matching tool names
            tool_name = TOOL_SEQUENCE[self.call_count - 1]
            args = (
                {"reasoning_summary": "Ringkasan pasca pemulihan urutan tool."}
                if tool_name == "stage_operational_drafts"
                else {"step_note": f"Step {self.call_count}"}
            )
            fn_call = SimpleNamespace(name=tool_name, args=args)
            part = SimpleNamespace(function_call=fn_call, text=None)
            cand = SimpleNamespace(content=SimpleNamespace(parts=[part]))
            return SimpleNamespace(candidates=[cand], function_calls=[fn_call], text=None)

    fake_models = _MisbehavingGeminiModels()
    fake_client = SimpleNamespace(models=fake_models)

    _override_db_dependencies(seeded_session_factory)
    monkeypatch.setattr(
        "backend.app.demo_session.get_settings",
        lambda: Settings(gemini_api_key="fake-live-key", gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr(
        "backend.app.agent.get_settings",
        lambda: Settings(gemini_api_key="fake-live-key", gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr("backend.app.agent.build_gemini_client", lambda api_key: fake_client)

    client = TestClient(app)
    token = _activate_demo_token(client)
    start = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    stream_resp = client.get(start.json()["stream_url"])
    assert stream_resp.status_code == 200
    events = _parse_sse_events(stream_resp.text)

    assert fake_models.call_count == 5
    assert events[-1]["status"] == "INTERRUPTED_HITL"
    # After turn 1 (plain text) & turn 2 (wrong tool), server MUST send text part (no function_response)
    assert fake_models.recorded_tail_parts[0].function_response is None
    assert "audit_inventory_and_pos" in (fake_models.recorded_tail_parts[0].text or "")
    assert fake_models.recorded_tail_parts[1].function_response is None
    assert "evaluate_internal_transfer" in (fake_models.recorded_tail_parts[1].text or "")
    # After turn 3 (exact match), server sends native function_response
    assert fake_models.recorded_tail_parts[2].function_response is not None
    assert fake_models.recorded_tail_parts[2].function_response.name == "compare_supplier_catalog"


def test_sse_stream_disconnect_and_missing_master_data_do_not_stick_running(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mid-stream disconnect (GeneratorExit) and ValueError must transition run to FAILED."""
    from backend.app.models import Batch, Branch, SalesLog

    _override_db_dependencies(seeded_session_factory)
    monkeypatch.setattr(
        "backend.app.demo_session.get_settings",
        lambda: Settings(gemini_api_key="", demo_cooldown_seconds=0),
    )
    client = TestClient(app)
    token = _activate_demo_token(client)

    # Part A: Mid-stream client disconnect (GeneratorExit)
    start_a = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    run_id_a = start_a.json()["run_id"]
    record_a = agent.get_agent_run(run_id_a)
    assert record_a is not None

    gen = agent.stream_agent_run(record_a, session_factory=seeded_session_factory)
    first_chunk = next(gen)
    assert "RUNNING" in first_chunk
    gen.close()

    assert record_a.status == "FAILED"
    reconnect = client.get(f"/api/agent/runs/{run_id_a}/stream")
    assert reconnect.status_code == 200  # Must NOT be stuck at 409

    # Part B: Target branch deleted between POST /what-if and GET /stream -> sanitized FAILED
    start_b = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={
            "scenario_code": "CUSTOM",
            "target_branch_id": "CBG-C",
            "target_ingredient_id": "BHM-SALMON",
            "demand_multiplier": 2.0,
        },
    )
    run_id_b = start_b.json()["run_id"]
    with seeded_session_factory() as db:
        for row in db.scalars(select(Batch).where(Batch.branch_id == "CBG-C")).all():
            db.delete(row)
        for row in db.scalars(select(SalesLog).where(SalesLog.branch_id == "CBG-C")).all():
            db.delete(row)
        db.flush()
        branch_c = db.get(Branch, "CBG-C")
        if branch_c is not None:
            db.delete(branch_c)
        db.commit()

    stream_b = client.get(f"/api/agent/runs/{run_id_b}/stream")
    assert stream_b.status_code == 200
    assert "Traceback" not in stream_b.text
    events_b = _parse_sse_events(stream_b.text)
    assert events_b[-1]["status"] == "FAILED"
    record_b = agent.get_agent_run(run_id_b)
    assert record_b is not None
    assert record_b.status == "FAILED"
    assert record_b.checkpoint_step == 0
