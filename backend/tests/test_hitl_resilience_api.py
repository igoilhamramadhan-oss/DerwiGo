"""Integration & invariant tests for Issue #20 / E2-S1a (HITL Resilience & DB Checkpoint Retry).

Covers:
- FR-09, RULE-09: Pre-Flight State Check (<= 12h donor expiry & post-snapshot SalesLog)
  committing STALE_REPLAN_REQUIRED + PREFLIGHT_STALE_BLOCKED AuditLog before 409,
  plus POST /api/hitl/{draft_id}/replan.
- FR-08, RULE-07: Edit & Approve inline with server cost/waste recalculation,
  3 soft risk guards (waste/MOQ/budget) requiring confirm_override -> MANUAL_OVERRIDE,
  and hard rejection on physical limits (transfer > donor stock, stale Pre-Flight, 0+0).
- FR-08, RULE-08: Reject with mandatory reject_reason (3-500 chars), max 2 deterministic
  re-plans (with optional avoid_supplier_id / avoid_source_branch_id / prefer_fastest_lead_time),
  and 3rd reject unlocking manual adjustment mode without spawning new agent runs.
- FR-10, RULE-10: Persistent DB checkpoint table `agent_runs`, GET /api/agent/runs/{run_id},
  POST /api/agent/runs/{run_id}/retry resuming SSE strictly at checkpoint_step + 1 even
  after full in-memory cache wipe (clear_agent_runs()), and atomic wipe on POST /api/demo/reset.
- RULE-02 & OWASP: X-Demo-Session guard on all mutations, public read-only GET run status,
  and sanitized 503 DATABASE_UNAVAILABLE with rollback on DB failures.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import OperationalError

from backend.app import agent, demo_session, models, tools
from backend.app.config import Settings
from backend.app.database import get_db, get_session_factory
from backend.app.main import app
from backend.app.models import (
    AuditLog,
    Batch,
    HitlQueue,
    PurchaseOrder,
    TransferTicket,
)
from backend.app.tools import TOOL_SEQUENCE


def _parse_sse_events(raw_text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in raw_text.splitlines():
        if line.startswith("data: "):
            events.append(json.loads(line[len("data: ") :]))
    return events


def _override_db_dependencies(seeded_session_factory: Any) -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        with seeded_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_session_factory] = lambda: seeded_session_factory


def _activate_demo_headers(client: TestClient) -> dict[str, str]:
    resp = client.post("/api/demo/activate")
    assert resp.status_code == 200
    return {"X-Demo-Session": str(resp.json()["session_token"])}


def _set_replay_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "backend.app.main.get_settings",
        lambda: Settings(gemini_api_key=""),
    )
    monkeypatch.setattr(
        "backend.app.agent.get_settings",
        lambda: Settings(gemini_api_key=""),
    )
    monkeypatch.setattr(
        "backend.app.services.hitl_service.get_settings",
        lambda: Settings(gemini_api_key=""),
    )


def _run_scenario_to_draft(
    client: TestClient,
    headers: dict[str, str],
    scenario_code: str = "DEMAND_SPIKE_DELAY",
) -> tuple[str, uuid.UUID, list[dict[str, Any]]]:
    start = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": scenario_code},
    )
    assert start.status_code == 202, start.text
    start_body = start.json()
    stream_resp = client.get(start_body["stream_url"])
    assert stream_resp.status_code == 200, stream_resp.text
    events = _parse_sse_events(stream_resp.text)
    assert events[-1]["status"] == "INTERRUPTED_HITL"
    return str(start_body["run_id"]), uuid.UUID(str(events[-1]["draft_id"])), events


class _ScriptedGeminiModels:
    """Stub Gemini models supporting start_step offset and optional failure injection."""

    def __init__(
        self,
        *,
        start_step: int = 1,
        fail_on_step: int | None = None,
        secret_key: str = "",
    ) -> None:
        self.start_step = start_step
        self.fail_on_step = fail_on_step
        self.secret_key = secret_key
        self.call_count = 0
        self.prompts_seen: list[str] = []

    def generate_content(self, *, model: str, contents: Any, config: Any) -> Any:
        del model, config
        self.call_count += 1
        current_step = self.start_step + self.call_count - 1
        if contents:
            self.prompts_seen.append(str(contents[0]))
        if self.fail_on_step is not None and current_step == self.fail_on_step:
            raise RuntimeError(
                f"503 Gemini upstream timeout with secret={self.secret_key}"
            )

        idx = min(current_step - 1, len(TOOL_SEQUENCE) - 1)
        tool_name = TOOL_SEQUENCE[idx]
        if tool_name == "stage_operational_drafts":
            args: dict[str, Any] = {
                "reasoning_summary": (
                    "Evaluasi dilanjutkan dari checkpoint DB dan menyusun draf HITL "
                    "sesuai batasan koreksi Manajer."
                )
            }
        else:
            args = {"step_note": f"Menjalankan langkah {current_step}: {tool_name}"}

        fn_call = SimpleNamespace(name=tool_name, args=args)
        part = SimpleNamespace(function_call=fn_call, text=None)
        candidate = SimpleNamespace(content=SimpleNamespace(parts=[part]))
        return SimpleNamespace(candidates=[candidate], function_calls=[fn_call], text=None)


class _ScriptedGeminiClient:
    def __init__(
        self,
        *,
        start_step: int = 1,
        fail_on_step: int | None = None,
        secret_key: str = "",
    ) -> None:
        self.models = _ScriptedGeminiModels(
            start_step=start_step,
            fail_on_step=fail_on_step,
            secret_key=secret_key,
        )


class FailingRollbackSessionStub:
    """Stub DB tanpa scalar() (selaras test_hitl_and_reset_api.py) untuk uji 503 & rollback."""

    def __init__(self) -> None:
        self.rolled_back = False

    def _fail(self) -> None:
        raise OperationalError(
            statement="SELECT 1",
            params={},
            orig=RuntimeError(
                "password authentication failed for secret_password_123@ep-demo.neon.tech"
            ),
        )

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def get(self, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        return None


@pytest.fixture(autouse=True)
def _clean_registries() -> Generator[None, None, None]:
    demo_session.clear_demo_sessions()
    agent.clear_agent_runs()
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        demo_session.clear_demo_sessions()
        agent.clear_agent_runs()


# ---------------------------------------------------------------------------
# Invariant 1: Pre-Flight State Check 12 Jam & Re-Plan (FR-09, RULE-09)
# ---------------------------------------------------------------------------


def test_preflight_blocks_when_donor_batch_expiry_at_or_below_12h_and_commits_stale(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # Turunkan sisa umur simpan batch donor ke 10 jam (<= ambang kritis 12 jam)
    with seeded_session_factory() as db:
        donor = db.get(Batch, "BATCH-B-SLM-01")
        assert donor is not None
        donor.expires_at = datetime.now(timezone.utc) + timedelta(hours=10)  # noqa: UP017
        db.commit()

    res = client.post(f"/api/hitl/{draft_id}/approve", headers=headers)
    assert res.status_code == 409, res.text
    body = res.json()
    assert body["code"] == "PREFLIGHT_STALE_REPLAN_REQUIRED"
    assert body["detail"]["status"] == "STALE_REPLAN_REQUIRED"
    assert len(body["detail"]["reasons"]) >= 1

    # Verifikasi commit permanen (tidak ikut di-rollback saat 409)
    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, draft_id)
        assert draft is not None
        assert draft.status == "STALE_REPLAN_REQUIRED"
        assert "PENDING_APPROVAL" not in (draft.badges or [])
        assert "STALE_REPLAN_REQUIRED" in (draft.badges or [])

        audits = list(db.scalars(select(AuditLog)).all())
        assert len(audits) == 1
        assert audits[0].event_type == "PREFLIGHT_STALE_BLOCKED"
        assert int(db.scalar(select(func.count()).select_from(TransferTicket)) or 0) == 0
        assert int(db.scalar(select(func.count()).select_from(PurchaseOrder)) or 0) == 0


def test_preflight_blocks_when_new_sales_log_recorded_after_snapshot(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # Suntik transaksi POS nyata di cabang donor tepat setelah draf dibuat (detik yang sama!)
    sale_res = client.post(
        "/api/sales-logs",
        headers=headers,
        json={
            "branch_id": "CBG-B",
            "ingredient_id": "BHM-SALMON",
            "qty_used": 1.00,
            "note": "Penjualan mendadak setelah snapshot draf",
        },
    )
    assert sale_res.status_code == 201, sale_res.text

    approve_res = client.post(f"/api/hitl/{draft_id}/approve", headers=headers)
    assert approve_res.status_code == 409, approve_res.text
    assert approve_res.json()["code"] == "PREFLIGHT_STALE_REPLAN_REQUIRED"

    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, draft_id)
        assert draft is not None and draft.status == "STALE_REPLAN_REQUIRED"
        assert int(db.scalar(select(func.count()).select_from(TransferTicket)) or 0) == 0
        assert int(db.scalar(select(func.count()).select_from(PurchaseOrder)) or 0) == 0


def test_replan_stale_draft_starts_new_agent_run_and_rejects_non_stale(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # Draf PENDING_APPROVAL tidak boleh langsung /replan -> 409
    premature = client.post(f"/api/hitl/{draft_id}/replan", headers=headers)
    assert premature.status_code == 409, premature.text
    assert premature.json()["code"] == "HITL_DRAFT_NOT_STALE"

    # Picu stale via transaksi POS baru + approve -> STALE_REPLAN_REQUIRED
    sale_res = client.post(
        "/api/sales-logs",
        headers=headers,
        json={
            "branch_id": "CBG-B",
            "ingredient_id": "BHM-SALMON",
            "qty_used": 2.00,
            "note": "Penjualan sebelum replan",
        },
    )
    assert sale_res.status_code == 201
    stale_res = client.post(f"/api/hitl/{draft_id}/approve", headers=headers)
    assert stale_res.status_code == 409

    # Sekarang panggil /replan -> 202 + run baru yang menghasilkan draf PENDING_APPROVAL baru
    replan_res = client.post(f"/api/hitl/{draft_id}/replan", headers=headers)
    assert replan_res.status_code == 202, replan_res.text
    replan_body = replan_res.json()
    assert replan_body["stream_url"].startswith("/api/agent/runs/")
    assert replan_body["checkpoint_step"] == 0

    stream_res = client.get(replan_body["stream_url"])
    assert stream_res.status_code == 200
    events = _parse_sse_events(stream_res.text)
    assert events[-1]["status"] == "INTERRUPTED_HITL"
    new_draft_id = uuid.UUID(str(events[-1]["draft_id"]))
    assert new_draft_id != draft_id


# ---------------------------------------------------------------------------
# Invariant 2: Edit & Approve + Pagar Risiko + MANUAL_OVERRIDE (FR-08, RULE-07)
# ---------------------------------------------------------------------------


def test_edit_approve_safe_change_approves_directly_with_server_recalculated_cost(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_id_1, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # Edit aman: transfer=0, PO=5.00 kg ke SUP-BACKUP (<= max_consumable, >= MOQ 5, biaya < awal)
    res_po_only = client.post(
        f"/api/hitl/{draft_id_1}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 0.00,
            "proposed_po_qty": 5.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": False,
        },
    )
    assert res_po_only.status_code == 200, res_po_only.text
    body_1 = res_po_only.json()
    assert body_1["draft"]["status"] == "APPROVED"
    assert body_1["draft"]["source_branch_id"] is None
    assert body_1["draft"]["source_branch_name"] is None
    assert body_1["draft"]["locked_batch_id"] is None
    assert body_1["draft"]["proposed_transfer_qty"] == 0.0
    assert body_1["draft"]["estimated_transfer_cost_idr"] == 0.0
    assert body_1["draft"]["saved_waste_value_idr"] == 0.0
    assert body_1["draft"]["proposed_po_qty"] == 5.0
    assert body_1["draft"]["estimated_po_cost_idr"] == 1091500.0  # 5 * 185000 * 1.18
    assert body_1["transfer_ticket_id"] is None
    assert body_1["purchase_order_id"] is not None

    with seeded_session_factory() as db:
        audit_1 = db.get(AuditLog, uuid.UUID(body_1["audit_log_id"]))
        assert audit_1 is not None
        assert audit_1.event_type == "HITL_APPROVED"
        assert audit_1.manual_override is False
        assert audit_1.metadata_json is not None
        assert audit_1.metadata_json["original_source_branch_id"] == "CBG-B"
        assert audit_1.metadata_json["original_locked_batch_id"] == "BATCH-B-SLM-01"
        assert audit_1.metadata_json["original_transfer_qty"] == 7.5
        assert audit_1.metadata_json["edited_transfer_qty"] == 0.0

    # Uji normalisasi proposed_supplier_id -> None saat proposed_po_qty == 0 & hitung ulang saved_waste
    _, draft_id_2, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")
    res_transfer_only = client.post(
        f"/api/hitl/{draft_id_2}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 5.00,
            "proposed_po_qty": 0.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": False,
        },
    )
    assert res_transfer_only.status_code == 200, res_transfer_only.text
    body_2 = res_transfer_only.json()
    assert body_2["draft"]["status"] == "APPROVED"
    assert body_2["draft"]["proposed_supplier_id"] is None
    assert body_2["draft"]["estimated_po_cost_idr"] == 0.0
    assert body_2["draft"]["saved_waste_value_idr"] == 925000.0  # 5 * 185000
    assert body_2["transfer_ticket_id"] is not None
    assert body_2["purchase_order_id"] is None


def test_edit_approve_risky_change_requires_confirmation_then_approves_as_manual_override(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # 1) PO 40.00 kg melampaui max_consumable (32.00 kg pada 2x) & melebihi anggaran awal -> 409
    unconfirmed = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 7.50,
            "proposed_po_qty": 40.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": False,
        },
    )
    assert unconfirmed.status_code == 409, unconfirmed.text
    unconfirmed_body = unconfirmed.json()
    assert unconfirmed_body["code"] == "OVERRIDE_CONFIRMATION_REQUIRED"
    risk_codes = {item["code"] for item in unconfirmed_body["detail"]["risk_reasons"]}
    assert "WASTE_SHELF_LIFE_EXCEEDED" in risk_codes
    assert "BUDGET_EXCEEDED" in risk_codes

    # Pastikan 0 mutasi DB saat confirm_override=False
    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, draft_id)
        assert draft is not None and draft.status == "PENDING_APPROVAL"
        assert int(db.scalar(select(func.count()).select_from(TransferTicket)) or 0) == 0
        assert int(db.scalar(select(func.count()).select_from(PurchaseOrder)) or 0) == 0
        assert int(db.scalar(select(func.count()).select_from(AuditLog)) or 0) == 0

    # 2) Cek pelanggaran MOQ (2.00 < MOQ 5.00 SUP-BACKUP) -> 409 dengan PO_BELOW_MOQ
    below_moq = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 7.50,
            "proposed_po_qty": 2.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": False,
        },
    )
    assert below_moq.status_code == 409, below_moq.text
    assert below_moq.json()["code"] == "OVERRIDE_CONFIRMATION_REQUIRED"
    moq_codes = {item["code"] for item in below_moq.json()["detail"]["risk_reasons"]}
    assert "PO_BELOW_MOQ" in moq_codes

    # 3) Konfirmasi override=True -> 200 MANUAL_OVERRIDE + sinkron waste_risk_warning + AuditLog
    confirmed = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 7.50,
            "proposed_po_qty": 40.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": True,
        },
    )
    assert confirmed.status_code == 200, confirmed.text
    confirmed_body = confirmed.json()
    assert confirmed_body["draft"]["status"] == "MANUAL_OVERRIDE"
    assert confirmed_body["draft"]["waste_risk_warning"] is True
    assert "MANUAL_OVERRIDE" in confirmed_body["draft"]["badges"]
    assert "WASTE_RISK_WARNING" in confirmed_body["draft"]["badges"]
    assert "PENDING_APPROVAL" not in confirmed_body["draft"]["badges"]
    assert confirmed_body["transfer_ticket_id"] is not None
    assert confirmed_body["purchase_order_id"] is not None

    with seeded_session_factory() as db:
        audit = db.get(AuditLog, uuid.UUID(confirmed_body["audit_log_id"]))
        assert audit is not None
        assert audit.event_type == "HITL_MANUAL_OVERRIDE"
        assert audit.manual_override is True
        assert audit.metadata_json is not None
        assert audit.metadata_json["edited_po_qty"] == 40.0
        assert len(audit.metadata_json["risk_reasons"]) >= 2


def test_edit_approve_rejects_hard_physical_limits_empty_plan_and_stale(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # 1) Rencana kosong 0 + 0 -> 422
    empty_plan = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 0.00,
            "proposed_po_qty": 0.00,
            "proposed_supplier_id": None,
            "confirm_override": True,
        },
    )
    assert empty_plan.status_code == 422, empty_plan.text

    # 2) PO > 0 tanpa proposed_supplier_id -> 422
    missing_supplier = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 0.00,
            "proposed_po_qty": 5.00,
            "proposed_supplier_id": "",
            "confirm_override": True,
        },
    )
    assert missing_supplier.status_code == 422, missing_supplier.text

    # 3) Batas fisik transfer > remaining_qty donor (99 > 14) ditolak keras walau confirm_override=True
    over_stock = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 99.00,
            "proposed_po_qty": 0.00,
            "proposed_supplier_id": None,
            "confirm_override": True,
        },
    )
    assert over_stock.status_code == 409, over_stock.text
    assert over_stock.json()["code"] == "INSUFFICIENT_DONOR_BATCH_STOCK"

    # 4) Pre-Flight stale (<= 12 jam) pada /edit-approve juga tidak bisa di-override
    with seeded_session_factory() as db:
        donor = db.get(Batch, "BATCH-B-SLM-01")
        assert donor is not None
        donor.expires_at = datetime.now(timezone.utc) + timedelta(hours=8)  # noqa: UP017
        db.commit()

    stale_edit = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 5.00,
            "proposed_po_qty": 5.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": True,
        },
    )
    assert stale_edit.status_code == 409, stale_edit.text
    assert stale_edit.json()["code"] == "PREFLIGHT_STALE_REPLAN_REQUIRED"

    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, draft_id)
        assert draft is not None and draft.status == "STALE_REPLAN_REQUIRED"


# ---------------------------------------------------------------------------
# Invariant 3: Reject & Deterministic Re-Plan Max 2x (FR-08, RULE-08)
# ---------------------------------------------------------------------------


def test_reject_validates_empty_reason_and_replans_up_to_twice_with_deterministic_constraints(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_0_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # 1) Alasan kosong / hanya spasi -> 422
    empty_reason = client.post(
        f"/api/hitl/{draft_0_id}/reject",
        headers=headers,
        json={"reject_reason": "   "},
    )
    assert empty_reason.status_code == 422, empty_reason.text

    # 2) Reject ke-1 dengan filter deterministik avoid_supplier_id="SUP-BACKUP"
    reject_1 = client.post(
        f"/api/hitl/{draft_0_id}/reject",
        headers=headers,
        json={
            "reject_reason": "Hindari pemasok cadangan ber-MOQ, pakai yang lebih cepat",
            "avoid_supplier_id": "SUP-BACKUP",
            "prefer_fastest_lead_time": True,
        },
    )
    assert reject_1.status_code == 200, reject_1.text
    body_1 = reject_1.json()
    assert body_1["draft"]["status"] == "REJECTED"
    assert body_1["reject_count"] == 1
    assert body_1["manual_adjustment_required"] is False
    assert body_1["replan_run_id"] is not None
    assert body_1["stream_url"] == f"/api/agent/runs/{body_1['replan_run_id']}/stream"

    # Stream hasil re-plan ke-1 -> menghasilkan draf revisi 1 (reject_count=1, supplier != SUP-BACKUP)
    stream_1 = client.get(body_1["stream_url"])
    assert stream_1.status_code == 200
    events_1 = _parse_sse_events(stream_1.text)
    assert events_1[-1]["status"] == "INTERRUPTED_HITL"
    draft_1_id = uuid.UUID(str(events_1[-1]["draft_id"]))

    with seeded_session_factory() as db:
        draft_1 = db.get(HitlQueue, draft_1_id)
        assert draft_1 is not None
        assert draft_1.reject_count == 1
        assert draft_1.proposed_supplier_id == "SUP-EMERGENCY"

    # 3) Reject ke-2 dengan avoid_source_branch_id="CBG-B" -> re-plan ke-2 (reject_count=2)
    reject_2 = client.post(
        f"/api/hitl/{draft_1_id}/reject",
        headers=headers,
        json={
            "reject_reason": "Jangan ambil stok transfer dari Cabang Senopati dulu",
            "avoid_source_branch_id": "CBG-B",
        },
    )
    assert reject_2.status_code == 200, reject_2.text
    body_2 = reject_2.json()
    assert body_2["reject_count"] == 2
    assert body_2["manual_adjustment_required"] is False
    assert body_2["replan_run_id"] is not None

    stream_2 = client.get(body_2["stream_url"])
    assert stream_2.status_code == 200
    events_2 = _parse_sse_events(stream_2.text)
    assert events_2[-1]["status"] == "INTERRUPTED_HITL"
    draft_2_id = uuid.UUID(str(events_2[-1]["draft_id"]))

    with seeded_session_factory() as db:
        draft_2 = db.get(HitlQueue, draft_2_id)
        assert draft_2 is not None
        assert draft_2.reject_count == 2
        assert draft_2.source_branch_id != "CBG-B"


def test_third_reject_stops_replanning_and_opens_manual_adjustment_mode(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")
    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, draft_id)
        assert draft is not None
        draft.reject_count = 2
        db.commit()
        runs_before = int(db.scalar(text("SELECT COUNT(*) FROM agent_runs")) or 0)

    # Reject ke-3: stop re-plan, buka mode penyesuaian manual (tetap PENDING_APPROVAL)
    reject_3 = client.post(
        f"/api/hitl/{draft_id}/reject",
        headers=headers,
        json={"reject_reason": "Masih belum cocok, saya ubah manual saja"},
    )
    assert reject_3.status_code == 200, reject_3.text
    body_3 = reject_3.json()
    assert body_3["reject_count"] == 3
    assert body_3["manual_adjustment_required"] is True
    assert body_3["replan_run_id"] is None
    assert body_3["stream_url"] is None
    assert body_3["draft"]["status"] == "PENDING_APPROVAL"

    with seeded_session_factory() as db:
        runs_after = int(db.scalar(text("SELECT COUNT(*) FROM agent_runs")) or 0)
        assert runs_after == runs_before
        audit = db.get(AuditLog, uuid.UUID(body_3["audit_log_id"]))
        assert audit is not None
        assert audit.event_type == "HITL_REJECT_LIMIT_REACHED"
        assert audit.reject_reason == "Masih belum cocok, saya ubah manual saja"

    # Manajer tetap dapat menyelesaikan draf lewat Edit & Approve manual
    manual_res = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        headers=headers,
        json={
            "proposed_transfer_qty": 5.00,
            "proposed_po_qty": 5.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": False,
        },
    )
    assert manual_res.status_code == 200, manual_res.text

    # Uji opsi close_permanently=True pada penolakan ke-3 -> langsung terkunci REJECTED
    _, draft_close_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")
    with seeded_session_factory() as db:
        draft_c = db.get(HitlQueue, draft_close_id)
        assert draft_c is not None
        draft_c.reject_count = 2
        db.commit()

    close_res = client.post(
        f"/api/hitl/{draft_close_id}/reject",
        headers=headers,
        json={
            "reject_reason": "Batalkan kasus pengadaan ini sepenuhnya",
            "close_permanently": True,
        },
    )
    assert close_res.status_code == 200, close_res.text
    assert close_res.json()["draft"]["status"] == "REJECTED"
    assert close_res.json()["manual_adjustment_required"] is True
    assert close_res.json()["replan_run_id"] is None


# ---------------------------------------------------------------------------
# Invariant 4: Persistent DB Checkpoint `agent_runs` & SSE Retry (FR-10, RULE-10)
# ---------------------------------------------------------------------------


def test_retry_resumes_from_db_checkpoint_after_in_memory_cache_cleared(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    secret_key = "AIzaSy-RETRY-SECRET-TEST"
    monkeypatch.setattr(
        "backend.app.main.get_settings",
        lambda: Settings(gemini_api_key=secret_key, gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr(
        "backend.app.agent.get_settings",
        lambda: Settings(gemini_api_key=secret_key, gemini_model="gemini-2.5-flash"),
    )
    monkeypatch.setattr(
        "backend.app.services.hitl_service.get_settings",
        lambda: Settings(gemini_api_key=secret_key, gemini_model="gemini-2.5-flash"),
        raising=False,
    )

    client = TestClient(app)
    headers = _activate_demo_headers(client)

    # Buat draf awal lalu Reject 1 dengan avoid_supplier_id="SUP-BACKUP" agar kita juga
    # menguji ketahanan serialisasi initial_reject_count & filter koreksi melintasi Retry DB!
    healthy_initial = _ScriptedGeminiClient(start_step=1)
    monkeypatch.setattr("backend.app.agent.build_gemini_client", lambda api_key: healthy_initial)
    _, initial_draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    reject_res = client.post(
        f"/api/hitl/{initial_draft_id}/reject",
        headers=headers,
        json={
            "reject_reason": "Tolak SUP-BACKUP dan uji ketahanan Retry",
            "avoid_supplier_id": "SUP-BACKUP",
        },
    )
    assert reject_res.status_code == 200, reject_res.text
    replan_run_id = str(reject_res.json()["replan_run_id"])
    replan_stream_url = str(reject_res.json()["stream_url"])

    # Injeksi kegagalan Gemini pada langkah 3 (compare_supplier_catalog)
    failing_gemini = _ScriptedGeminiClient(
        start_step=1, fail_on_step=3, secret_key=secret_key
    )
    monkeypatch.setattr("backend.app.agent.build_gemini_client", lambda api_key: failing_gemini)

    failed_stream = client.get(replan_stream_url)
    assert failed_stream.status_code == 200
    assert secret_key not in failed_stream.text
    failed_events = _parse_sse_events(failed_stream.text)
    assert failed_events[-1]["status"] == "FAILED"
    assert failed_events[-1]["step_index"] == 3

    # SIMULASI SERVER RESTART PENUH: kosongkan 100% cache memori RAM!
    agent.clear_agent_runs()
    assert len(agent._AGENT_RUNS) == 0

    # Verifikasi GET /api/agent/runs/{run_id} tetap membaca checkpoint_step=2 dari DB
    status_res = client.get(f"/api/agent/runs/{replan_run_id}")
    assert status_res.status_code == 200, status_res.text
    status_body = status_res.json()
    assert status_body["status"] == "FAILED"
    assert status_body["checkpoint_step"] == 2
    assert secret_key not in (status_body["error_message"] or "")

    # Spy pada Tool 1 & Tool 2 untuk membuktikan 0 eksekusi ulang pasca-Retry
    executed_tools: list[str] = []
    orig_audit = tools.audit_inventory_and_pos
    orig_transfer = tools.evaluate_internal_transfer

    def _spy_audit(*args: Any, **kwargs: Any) -> dict[str, Any]:
        executed_tools.append("audit_inventory_and_pos")
        return orig_audit(*args, **kwargs)

    def _spy_transfer(*args: Any, **kwargs: Any) -> dict[str, Any]:
        executed_tools.append("evaluate_internal_transfer")
        return orig_transfer(*args, **kwargs)

    monkeypatch.setattr("backend.app.agent.audit_inventory_and_pos", _spy_audit)
    monkeypatch.setattr("backend.app.agent.evaluate_internal_transfer", _spy_transfer)

    resumed_gemini = _ScriptedGeminiClient(start_step=3)
    monkeypatch.setattr("backend.app.agent.build_gemini_client", lambda api_key: resumed_gemini)

    retry_res = client.post(
        f"/api/agent/runs/{replan_run_id}/retry",
        headers=headers,
    )
    assert retry_res.status_code == 202, retry_res.text
    assert retry_res.json()["checkpoint_step"] == 2
    assert retry_res.json()["stream_url"] == replan_stream_url

    resumed_stream = client.get(replan_stream_url)
    assert resumed_stream.status_code == 200, resumed_stream.text
    resumed_events = _parse_sse_events(resumed_stream.text)

    # Langkah 1-2 diputar ulang dari checkpoint DB tanpa dieksekusi ulang; Gemini dipanggil tepat 3x (step 3-5)
    assert executed_tools == []
    assert resumed_gemini.models.call_count == 3
    assert resumed_events[-1]["status"] == "INTERRUPTED_HITL"
    assert resumed_events[-1]["step_index"] == 5

    resumed_draft_id = uuid.UUID(str(resumed_events[-1]["draft_id"]))
    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, resumed_draft_id)
        assert draft is not None
        assert draft.reject_count == 1
        assert draft.proposed_supplier_id == "SUP-EMERGENCY"

    done_status = client.get(f"/api/agent/runs/{replan_run_id}")
    assert done_status.status_code == 200
    assert done_status.json()["status"] == "INTERRUPTED_HITL"
    assert done_status.json()["checkpoint_step"] == 5
    assert done_status.json()["draft_id"] == str(resumed_draft_id)


def test_retry_rejects_non_failed_runs_invalid_uuid_and_demo_reset_wipes_agent_runs(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    assert hasattr(models, "AgentRun")

    # 1) Non-UUID -> 404 AGENT_RUN_NOT_FOUND
    bad_get = client.get("/api/agent/runs/bukan-uuid-valid")
    assert bad_get.status_code == 404
    assert bad_get.json()["code"] == "AGENT_RUN_NOT_FOUND"

    bad_retry = client.post("/api/agent/runs/bukan-uuid-valid/retry", headers=headers)
    assert bad_retry.status_code == 404
    assert bad_retry.json()["code"] == "AGENT_RUN_NOT_FOUND"

    # 2) Run selesai (INTERRUPTED_HITL) ditolak Retry -> 409 AGENT_RUN_NOT_RETRYABLE
    run_id, _, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")
    retry_done = client.post(f"/api/agent/runs/{run_id}/retry", headers=headers)
    assert retry_done.status_code == 409, retry_done.text
    assert retry_done.json()["code"] == "AGENT_RUN_NOT_RETRYABLE"

    with seeded_session_factory() as db:
        assert int(db.scalar(text("SELECT COUNT(*) FROM agent_runs")) or 0) >= 1

    # 3) POST /api/demo/reset membersihkan agent_runs ke 0 tanpa merusak 9 kunci ResetCounts
    reset_res = client.post("/api/demo/reset", headers=headers)
    assert reset_res.status_code == 200, reset_res.text
    assert reset_res.json()["counts"] == {
        "branches": 3,
        "ingredients": 6,
        "suppliers": 3,
        "batches": 9,
        "sales_logs": 5,
        "hitl_queue": 0,
        "transfer_tickets": 0,
        "purchase_orders": 0,
        "audit_logs": 0,
    }
    with seeded_session_factory() as db:
        assert int(db.scalar(text("SELECT COUNT(*) FROM agent_runs")) or 0) == 0


# ---------------------------------------------------------------------------
# Auth Guard (RULE-02) & OWASP 503 Sanitization
# ---------------------------------------------------------------------------


def test_all_new_mutation_endpoints_require_demo_session_while_run_status_is_public(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    run_id, draft_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")

    # GET run status terbuka publik (mode read-only preview)
    public_get = client.get(f"/api/agent/runs/{run_id}")
    assert public_get.status_code == 200, public_get.text

    # Seluruh mutasi baru wajib X-Demo-Session aktif -> 401 DEMO_SESSION_REQUIRED
    unauth_replan = client.post(f"/api/hitl/{draft_id}/replan")
    assert unauth_replan.status_code == 401
    assert unauth_replan.json()["code"] == "DEMO_SESSION_REQUIRED"

    unauth_edit = client.post(
        f"/api/hitl/{draft_id}/edit-approve",
        json={
            "proposed_transfer_qty": 5.00,
            "proposed_po_qty": 5.00,
            "proposed_supplier_id": "SUP-BACKUP",
            "confirm_override": False,
        },
    )
    assert unauth_edit.status_code == 401
    assert unauth_edit.json()["code"] == "DEMO_SESSION_REQUIRED"

    unauth_reject = client.post(
        f"/api/hitl/{draft_id}/reject",
        json={"reject_reason": "Tolak tanpa sesi demo"},
    )
    assert unauth_reject.status_code == 401
    assert unauth_reject.json()["code"] == "DEMO_SESSION_REQUIRED"

    unauth_retry = client.post(f"/api/agent/runs/{run_id}/retry")
    assert unauth_retry.status_code == 401
    assert unauth_retry.json()["code"] == "DEMO_SESSION_REQUIRED"


def test_db_failure_returns_sanitized_503_without_leaking_credentials() -> None:
    client = TestClient(app)
    headers = _activate_demo_headers(client)
    sample_draft_id = uuid.uuid4()
    sample_run_id = uuid.uuid4()

    cases: list[tuple[str, str, dict[str, Any] | None, bool]] = [
        ("GET", f"/api/agent/runs/{sample_run_id}", None, False),
        ("POST", f"/api/agent/runs/{sample_run_id}/retry", None, True),
        ("POST", f"/api/hitl/{sample_draft_id}/replan", None, True),
        (
            "POST",
            f"/api/hitl/{sample_draft_id}/edit-approve",
            {
                "proposed_transfer_qty": 5.00,
                "proposed_po_qty": 5.00,
                "proposed_supplier_id": "SUP-BACKUP",
                "confirm_override": False,
            },
            True,
        ),
        (
            "POST",
            f"/api/hitl/{sample_draft_id}/reject",
            {"reject_reason": "Uji kegagalan database pada reject"},
            True,
        ),
    ]

    def _make_failing_override(
        current_stub: FailingRollbackSessionStub,
    ) -> Any:
        def _override_failing_db() -> Generator[Any, None, None]:
            yield current_stub

        return _override_failing_db

    for method, url, body, expect_rollback in cases:
        stub = FailingRollbackSessionStub()
        app.dependency_overrides[get_db] = _make_failing_override(stub)
        resp = (
            client.get(url)
            if method == "GET"
            else client.post(url, headers=headers, json=body)
        )
        assert resp.status_code == 503, f"{method} {url} -> {resp.status_code}: {resp.text}"
        assert resp.json()["code"] == "DATABASE_UNAVAILABLE"
        assert "secret_password_123" not in resp.text
        assert "Traceback" not in resp.text
        if expect_rollback:
            assert stub.rolled_back is True, f"{method} {url} did not call db.rollback()"


def test_replan_after_reject_preserves_reject_feedback_and_constraints(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    _, draft_0_id, _ = _run_scenario_to_draft(client, headers, "DEMAND_SPIKE_DELAY")
    reject_res = client.post(
        f"/api/hitl/{draft_0_id}/reject",
        headers=headers,
        json={
            "reject_reason": "Jangan pakai SUP-BACKUP, cari pemasok tercepat",
            "avoid_supplier_id": "SUP-BACKUP",
            "prefer_fastest_lead_time": True,
        },
    )
    assert reject_res.status_code == 200, reject_res.text
    stream_1 = client.get(reject_res.json()["stream_url"])
    assert stream_1.status_code == 200
    draft_1_id = uuid.UUID(str(_parse_sse_events(stream_1.text)[-1]["draft_id"]))

    # Picu Pre-Flight stale pada draf revisi ke-1
    sale_res = client.post(
        "/api/sales-logs",
        headers=headers,
        json={
            "branch_id": "CBG-B",
            "ingredient_id": "BHM-SALMON",
            "qty_used": 1.00,
            "note": "Penjualan mendadak setelah reject ke-1",
        },
    )
    assert sale_res.status_code == 201
    stale_res = client.post(f"/api/hitl/{draft_1_id}/approve", headers=headers)
    assert stale_res.status_code == 409

    # /replan wajib mempertahankan reject_count=1, reject_feedback, & avoid_supplier_id="SUP-BACKUP"
    replan_res = client.post(f"/api/hitl/{draft_1_id}/replan", headers=headers)
    assert replan_res.status_code == 202, replan_res.text
    replan_run_id = replan_res.json()["run_id"]
    stream_2 = client.get(replan_res.json()["stream_url"])
    assert stream_2.status_code == 200
    draft_2_id = uuid.UUID(str(_parse_sse_events(stream_2.text)[-1]["draft_id"]))

    with seeded_session_factory() as db:
        draft_2 = db.get(HitlQueue, draft_2_id)
        assert draft_2 is not None
        assert draft_2.reject_count == 1
        assert draft_2.proposed_supplier_id == "SUP-EMERGENCY"

        replan_run = db.get(models.AgentRun, uuid.UUID(replan_run_id))
        assert replan_run is not None
        assert replan_run.request_json["reject_feedback"] == (
            "Jangan pakai SUP-BACKUP, cari pemasok tercepat"
        )
        assert replan_run.context_json["avoid_supplier_id"] == "SUP-BACKUP"
        assert replan_run.context_json["prefer_fastest_lead_time"] is True


def test_sse_checkpoint_persist_failure_sanitizes_error_and_empty_failed_stream_does_not_rerun(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _override_db_dependencies(seeded_session_factory)
    _set_replay_settings(monkeypatch)
    client = TestClient(app)
    headers = _activate_demo_headers(client)

    start = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert start.status_code == 202
    run_id = start.json()["run_id"]
    stream_url = start.json()["stream_url"]

    # Part A: Injeksi kegagalan DB tepat saat menyimpan checkpoint langkah 2
    orig_persist = agent._persist_checkpoint
    calls = {"count": 0}

    def _flaky_persist(sf: Any, run: Any) -> None:
        calls["count"] += 1
        # Call 1: RUNNING, Call 2: step 1 OK, Call 3: step 2 fails with fake DB secret
        if calls["count"] == 3:
            raise OperationalError(
                statement="UPDATE agent_runs",
                params={},
                orig=RuntimeError("password=secret_db_blip@neon.tech"),
            )
        orig_persist(sf, run)

    monkeypatch.setattr("backend.app.agent._persist_checkpoint", _flaky_persist)
    stream_res = client.get(stream_url)
    assert stream_res.status_code == 200
    assert "secret_db_blip" not in stream_res.text
    events = _parse_sse_events(stream_res.text)
    assert events[-1]["status"] == "FAILED"
    assert events[-1]["step_index"] == 2

    status_res = client.get(f"/api/agent/runs/{run_id}")
    assert status_res.status_code == 200
    assert status_res.json()["status"] == "FAILED"
    assert status_res.json()["checkpoint_step"] == 1

    # Part B: Run FAILED dengan events=[] tidak boleh langsung dieksekusi ulang via GET /stream
    monkeypatch.setattr("backend.app.agent._persist_checkpoint", orig_persist)
    start_empty = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    empty_run_id = start_empty.json()["run_id"]
    with seeded_session_factory() as db:
        row = db.get(models.AgentRun, uuid.UUID(empty_run_id))
        assert row is not None
        row.status = "FAILED"
        row.events_json = []
        db.commit()
    agent.clear_agent_runs()

    rerun_attempt = client.get(f"/api/agent/runs/{empty_run_id}/stream")
    assert rerun_attempt.status_code == 200
    assert _parse_sse_events(rerun_attempt.text) == []
    with seeded_session_factory() as db:
        row_after = db.get(models.AgentRun, uuid.UUID(empty_run_id))
        assert row_after is not None and row_after.status == "FAILED"
