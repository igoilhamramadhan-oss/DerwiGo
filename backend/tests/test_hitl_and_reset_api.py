"""TDD specification & integration tests for HITL Queue, Basic Approve, & Full Demo Reset (Issue #11 / E1-S4a).

Covers:
- FR-07, RULE-02: Public read-only preview on GET /api/hitl/queue & GET /api/hitl/{draft_id}
  (server-enriched 5 master names, deterministic order, ?status= filter + empty normalization, 404/422)
- FR-07, RULE-06, RULE-12: Atomic basic approve on POST /api/hitl/{draft_id}/approve
  (Conditional Atomic UPDATE, 1 AuditLog with 13-key forensic metadata_json, 409 on double/non-pending approve)
- FR-03, RULE-03, RULE-12: Atomic 9-table POST /api/demo/reset
  (restores exact baseline, clears in-memory agent runs post-commit, preserves X-Demo-Session & Q1 quota counter,
   blocks 409 AGENT_RUN_IN_PROGRESS when SSE run is RUNNING, handles autoflush=False pending objects safely)
- OWASP sanitization: 503 DATABASE_UNAVAILABLE with zero credential leak & explicit rollback across all 4 endpoints
"""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from backend.app import agent, demo_session
from backend.app.database import get_db
from backend.app.dependencies import require_demo_session
from backend.app.main import app
from backend.app.models import (
    AuditLog,
    Batch,
    Branch,
    DemoSession,
    HitlQueue,
    Ingredient,
    PurchaseOrder,
    SalesLog,
    Supplier,
    TransferTicket,
)
from backend.app.schemas import WhatIfRequest
from backend.app.seed import seed_baseline


@pytest.fixture(autouse=True)
def _clean_in_memory_registries() -> Generator[None, None, None]:
    """Ensure in-memory agent runs and demo sessions stay isolated per test."""
    agent.clear_agent_runs()
    try:
        yield
    finally:
        agent.clear_agent_runs()
        demo_session.clear_demo_sessions()


class FailingRollbackSessionStub:
    """DB session stub raising OperationalError with fake credentials & tracking rollback()."""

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


def _insert_sample_draft(
    session: Session,
    *,
    status: str = "PENDING_APPROVAL",
    target_branch_id: str = "CBG-A",
    source_branch_id: str | None = "CBG-B",
    locked_batch_id: str | None = "BATCH-B-SLM-01",
    ingredient_id: str = "BHM-SALMON",
    proposed_supplier_id: str | None = "SUP-BACKUP",
    created_at: datetime | None = None,
    snapshot_timestamp: datetime | None = None,
    waste_risk_warning: bool = False,
    badges: list[str] | None = None,
) -> HitlQueue:
    now = datetime.now(timezone.utc)  # noqa: UP017
    draft = HitlQueue(
        run_id=uuid.uuid4(),
        status=status,
        snapshot_timestamp=snapshot_timestamp or (now - timedelta(minutes=2)),
        target_branch_id=target_branch_id,
        source_branch_id=source_branch_id,
        locked_batch_id=locked_batch_id,
        ingredient_id=ingredient_id,
        net_deficit_qty=Decimal("10.00"),
        proposed_transfer_qty=Decimal("7.50") if source_branch_id else Decimal("0.00"),
        estimated_transfer_cost_idr=Decimal("25000.00") if source_branch_id else Decimal("0.00"),
        saved_waste_value_idr=Decimal("1387500.00") if source_branch_id else Decimal("0.00"),
        proposed_supplier_id=proposed_supplier_id,
        proposed_po_qty=Decimal("5.00") if proposed_supplier_id else Decimal("0.00"),
        estimated_po_cost_idr=Decimal("1091500.00") if proposed_supplier_id else Decimal("0.00"),
        waste_risk_warning=waste_risk_warning,
        reject_count=0,
        badges=badges if badges is not None else [status, "EXPIRING_SOON"],
        reasoning_summary=(
            "Transfer FEFO 7.50 kg dari CBG-B menyelamatkan Fillet Salmon Segar, "
            "dilanjutkan PO cadangan 5.00 kg ke PT Pangan Cepat Jakarta."
        ),
        created_at=created_at or now,
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft


def _parse_iso_utc(raw: str) -> datetime:
    """Parse Pydantic ISO-8601 UTC string (including trailing 'Z') on Python 3.10."""
    return datetime.fromisoformat(raw.replace("Z", "+00:00"))  # noqa: FURB162


def _count_all_tables(session: Session) -> dict[str, int]:
    models = {
        "branches": Branch,
        "ingredients": Ingredient,
        "suppliers": Supplier,
        "batches": Batch,
        "sales_logs": SalesLog,
        "hitl_queue": HitlQueue,
        "transfer_tickets": TransferTicket,
        "purchase_orders": PurchaseOrder,
        "audit_logs": AuditLog,
    }
    return {
        name: int(session.scalar(select(func.count()).select_from(model)) or 0)
        for name, model in models.items()
    }


# ---------------------------------------------------------------------------
# AC-1: GET /api/hitl/queue & GET /api/hitl/{draft_id} (Public Read-Only Preview)
# ---------------------------------------------------------------------------


def test_get_hitl_queue_public_enriched_order_and_status_filters(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017
    older_approved = _insert_sample_draft(
        isolated_db_session,
        status="APPROVED",
        created_at=now - timedelta(minutes=10),
    )
    middle_pending = _insert_sample_draft(
        isolated_db_session,
        status="PENDING_APPROVAL",
        source_branch_id=None,
        locked_batch_id=None,
        proposed_supplier_id=None,
        created_at=now - timedelta(minutes=5),
    )
    newest_pending = _insert_sample_draft(
        isolated_db_session,
        status="PENDING_APPROVAL",
        waste_risk_warning=True,
        badges=["PENDING_APPROVAL", "EXPIRING_SOON", "WASTE_RISK_WARNING"],
        created_at=now,
    )

    # Publik tanpa X-Demo-Session -> 200 OK (RULE-02)
    res_all = api_client.get("/api/hitl/queue")
    assert res_all.status_code == 200, res_all.text
    items = res_all.json()

    assert [item["draft_id"] for item in items] == [
        str(newest_pending.draft_id),
        str(middle_pending.draft_id),
        str(older_approved.draft_id),
    ]

    # Cek 5 field server-enriched master pada draf lengkap
    top = items[0]
    assert top["target_branch_name"] == "Dapur Pusat Kemang"
    assert top["source_branch_name"] == "Cabang Senopati"
    assert top["ingredient_name"] == "Fillet Salmon Segar"
    assert top["ingredient_unit"] == "kg"
    assert top["proposed_supplier_name"] == "PT Pangan Cepat Jakarta"
    assert top["proposed_transfer_qty"] == 7.5
    assert top["saved_waste_value_idr"] == 1387500.0
    assert top["waste_risk_warning"] is True
    assert _parse_iso_utc(top["snapshot_timestamp"]).tzinfo is not None
    assert _parse_iso_utc(top["created_at"]).tzinfo is not None

    # Draf tanpa transfer / tanpa pemasok mengembalikan None dengan aman
    mid = items[1]
    assert mid["target_branch_name"] == "Dapur Pusat Kemang"
    assert mid["source_branch_name"] is None
    assert mid["proposed_supplier_name"] is None

    # Filter ?status=PENDING_APPROVAL & ?status=APPROVED
    res_pending = api_client.get("/api/hitl/queue?status=PENDING_APPROVAL")
    assert res_pending.status_code == 200
    assert [item["draft_id"] for item in res_pending.json()] == [
        str(newest_pending.draft_id),
        str(middle_pending.draft_id),
    ]

    res_approved = api_client.get("/api/hitl/queue?status=APPROVED")
    assert res_approved.status_code == 200
    assert [item["draft_id"] for item in res_approved.json()] == [str(older_approved.draft_id)]

    # Edge case CS50: ?status= (string kosong) ternormalisasi ke None -> 200 semua draf
    res_empty_status = api_client.get("/api/hitl/queue?status=")
    assert res_empty_status.status_code == 200
    assert len(res_empty_status.json()) == 3

    # Status asing -> 422 VALIDATION_ERROR
    res_invalid = api_client.get("/api/hitl/queue?status=INVALID_STATUS")
    assert res_invalid.status_code == 422
    assert res_invalid.json()["code"] == "VALIDATION_ERROR"


def test_get_hitl_draft_detail_public_enriched_and_errors(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    draft = _insert_sample_draft(isolated_db_session)

    res = api_client.get(f"/api/hitl/{draft.draft_id}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["draft_id"] == str(draft.draft_id)
    assert body["run_id"] == str(draft.run_id)
    assert body["status"] == "PENDING_APPROVAL"
    assert body["target_branch_name"] == "Dapur Pusat Kemang"
    assert body["source_branch_name"] == "Cabang Senopati"
    assert body["ingredient_name"] == "Fillet Salmon Segar"
    assert body["ingredient_unit"] == "kg"
    assert body["proposed_supplier_name"] == "PT Pangan Cepat Jakarta"

    res_not_found = api_client.get(f"/api/hitl/{uuid.uuid4()}")
    assert res_not_found.status_code == 404
    assert res_not_found.json()["code"] == "HITL_DRAFT_NOT_FOUND"

    res_bad_uuid = api_client.get("/api/hitl/bukan-uuid-valid")
    assert res_bad_uuid.status_code == 422
    assert res_bad_uuid.json()["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# AC-2: POST /api/hitl/{draft_id}/approve (Atomic Conditional UPDATE + AuditLog)
# ---------------------------------------------------------------------------


def test_approve_hitl_draft_requires_demo_session(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    draft = _insert_sample_draft(isolated_db_session)

    res_no_header = api_client.post(f"/api/hitl/{draft.draft_id}/approve")
    assert res_no_header.status_code == 401
    assert res_no_header.json()["code"] == "DEMO_SESSION_REQUIRED"

    res_bad_token = api_client.post(
        f"/api/hitl/{draft.draft_id}/approve",
        headers={"X-Demo-Session": "demo-token-palsu"},
    )
    assert res_bad_token.status_code == 401
    assert res_bad_token.json()["code"] == "DEMO_SESSION_REQUIRED"

    isolated_db_session.expire_all()
    refreshed = isolated_db_session.get(HitlQueue, draft.draft_id)
    assert refreshed is not None and refreshed.status == "PENDING_APPROVAL"
    assert _count_all_tables(isolated_db_session)["audit_logs"] == 0


def test_approve_hitl_draft_atomic_updates_status_and_creates_forensic_audit_log(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    snap_ts = datetime.now(timezone.utc) - timedelta(minutes=3)  # noqa: UP017
    draft = _insert_sample_draft(
        isolated_db_session,
        snapshot_timestamp=snap_ts,
        waste_risk_warning=True,
    )

    res = api_client.post(f"/api/hitl/{draft.draft_id}/approve", headers=demo_headers)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["draft"]["draft_id"] == str(draft.draft_id)
    assert body["draft"]["status"] == "APPROVED"
    assert "PENDING_APPROVAL" not in body["draft"]["badges"]
    assert "EXPIRING_SOON" in body["draft"]["badges"]
    assert body["draft"]["target_branch_name"] == "Dapur Pusat Kemang"
    assert body["transfer_ticket_id"] is not None
    assert body["purchase_order_id"] is not None
    expected_idem_key = uuid.uuid5(uuid.NAMESPACE_URL, f"derwigo:po:{draft.draft_id}")
    assert body["idempotency_key"] == str(expected_idem_key)
    assert body["duplicate_prevented"] is False
    assert isinstance(body["message"], str) and body["message"].strip()
    audit_id = uuid.UUID(body["audit_log_id"])

    # Verifikasi DB atomik: APPROVED + potong stok donor + TransferTicket + PO + AuditLog 17 kunci
    isolated_db_session.expire_all()
    db_draft = isolated_db_session.get(HitlQueue, draft.draft_id)
    assert db_draft is not None and db_draft.status == "APPROVED"
    assert "PENDING_APPROVAL" not in (db_draft.badges or [])
    donor_batch = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert donor_batch is not None and donor_batch.remaining_qty == Decimal("6.50")

    audit_rows = list(isolated_db_session.scalars(select(AuditLog)).all())
    assert len(audit_rows) == 1
    audit = audit_rows[0]
    assert audit.id == audit_id
    assert audit.event_type == "HITL_APPROVED"
    assert audit.actor_role == "MANAGER"
    assert audit.manual_override is False
    assert audit.idempotency_key == expected_idem_key
    assert audit.reject_reason is None
    assert audit.snapshot_timestamp is not None
    # Normalisasi naive vs UTC untuk perbandingan lintas SQLite & Neon
    audit_snap = (
        audit.snapshot_timestamp.replace(tzinfo=timezone.utc)  # noqa: UP017
        if audit.snapshot_timestamp.tzinfo is None
        else audit.snapshot_timestamp.astimezone(timezone.utc)  # noqa: UP017
    )
    assert abs((audit_snap - snap_ts).total_seconds()) < 1.0

    meta = audit.metadata_json
    assert isinstance(meta, dict)
    expected_keys = {
        "draft_id",
        "run_id",
        "target_branch_id",
        "source_branch_id",
        "locked_batch_id",
        "ingredient_id",
        "proposed_transfer_qty",
        "proposed_po_qty",
        "proposed_supplier_id",
        "estimated_transfer_cost_idr",
        "estimated_po_cost_idr",
        "saved_waste_value_idr",
        "waste_risk_warning",
        "transfer_ticket_id",
        "purchase_order_id",
        "idempotency_key",
        "duplicate_prevented",
    }
    assert set(meta.keys()) == expected_keys
    assert meta["draft_id"] == str(draft.draft_id)
    assert meta["run_id"] == str(draft.run_id)
    assert meta["target_branch_id"] == "CBG-A"
    assert meta["source_branch_id"] == "CBG-B"
    assert meta["locked_batch_id"] == "BATCH-B-SLM-01"
    assert meta["ingredient_id"] == "BHM-SALMON"
    assert meta["proposed_supplier_id"] == "SUP-BACKUP"
    assert meta["proposed_transfer_qty"] == 7.5 and isinstance(meta["proposed_transfer_qty"], float)
    assert meta["proposed_po_qty"] == 5.0 and isinstance(meta["proposed_po_qty"], float)
    assert meta["estimated_transfer_cost_idr"] == 25000.0
    assert meta["estimated_po_cost_idr"] == 1091500.0
    assert meta["saved_waste_value_idr"] == 1387500.0
    assert meta["waste_risk_warning"] is True
    assert meta["transfer_ticket_id"] == body["transfer_ticket_id"]
    assert meta["purchase_order_id"] == body["purchase_order_id"]
    assert meta["idempotency_key"] == str(expected_idem_key)
    assert meta["duplicate_prevented"] is False


def test_approve_hitl_draft_rejects_duplicate_and_non_pending_with_409_and_zero_extra_audit(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    pending_draft = _insert_sample_draft(isolated_db_session, status="PENDING_APPROVAL")
    rejected_draft = _insert_sample_draft(isolated_db_session, status="REJECTED")
    override_draft = _insert_sample_draft(isolated_db_session, status="MANUAL_OVERRIDE")

    # Approve pertama sukses -> 1 AuditLog
    first = api_client.post(f"/api/hitl/{pending_draft.draft_id}/approve", headers=demo_headers)
    assert first.status_code == 200
    assert _count_all_tables(isolated_db_session)["audit_logs"] == 1

    # Klik ulang pada APPROVED -> 409 + 0 AuditLog tambahan
    duplicate = api_client.post(f"/api/hitl/{pending_draft.draft_id}/approve", headers=demo_headers)
    assert duplicate.status_code == 409
    dup_err = duplicate.json()
    assert dup_err["code"] == "HITL_DRAFT_ALREADY_PROCESSED"
    assert dup_err["detail"]["current_status"] == "APPROVED"

    # Status non-PENDING lain (REJECTED, MANUAL_OVERRIDE) -> 409 + 0 AuditLog tambahan
    for non_pending in (rejected_draft, override_draft):
        res = api_client.post(f"/api/hitl/{non_pending.draft_id}/approve", headers=demo_headers)
        assert res.status_code == 409
        assert res.json()["code"] == "HITL_DRAFT_ALREADY_PROCESSED"
        assert res.json()["detail"]["current_status"] == non_pending.status

    isolated_db_session.expire_all()
    assert _count_all_tables(isolated_db_session)["audit_logs"] == 1


def test_approve_hitl_draft_404_and_422_validation(
    api_client: TestClient,
    demo_headers: dict[str, str],
) -> None:
    res_missing = api_client.post(f"/api/hitl/{uuid.uuid4()}/approve", headers=demo_headers)
    assert res_missing.status_code == 404
    assert res_missing.json()["code"] == "HITL_DRAFT_NOT_FOUND"

    res_invalid = api_client.post("/api/hitl/not-a-valid-uuid/approve", headers=demo_headers)
    assert res_invalid.status_code == 422
    assert res_invalid.json()["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# AC-3: POST /api/demo/reset (Atomic 9-Table Full Reset + Guard 409 + Session Preserved)
# ---------------------------------------------------------------------------


def test_demo_reset_requires_demo_session(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    _insert_sample_draft(isolated_db_session)

    res_no_header = api_client.post("/api/demo/reset")
    assert res_no_header.status_code == 401
    assert res_no_header.json()["code"] == "DEMO_SESSION_REQUIRED"

    res_invalid = api_client.post(
        "/api/demo/reset",
        headers={"X-Demo-Session": "token-tidak-valid"},
    )
    assert res_invalid.status_code == 401
    assert res_invalid.json()["code"] == "DEMO_SESSION_REQUIRED"

    assert _count_all_tables(isolated_db_session)["hitl_queue"] == 1


def test_demo_reset_restores_all_9_tables_clears_runs_and_preserves_session_quota(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    # 1) Kotori seluruh 9 tabel: modifikasi master baseline + tambah master kustom + transaksi penuh
    branch_a = isolated_db_session.get(Branch, "CBG-A")
    assert branch_a is not None
    branch_a.name = "Cabang Kemang Dimodifikasi"

    isolated_db_session.add(
        Branch(
            id="CBG-CUSTOM",
            code="CBG-CUSTOM",
            name="Cabang Uji Kustom",
            location="Depok",
            transfer_cost_base_idr=Decimal("20000.00"),
        )
    )
    isolated_db_session.add(
        Ingredient(
            id="BHM-CUSTOM",
            sku="BHM-99",
            name="Udang Kustom",
            unit="kg",
            default_shelf_life_hours=48,
            safety_stock_qty=Decimal("2.00"),
            unit_cost_idr=Decimal("120000.00"),
        )
    )
    isolated_db_session.add(
        Supplier(
            id="SUP-CUSTOM",
            name="PT Kustom Uji",
            tier="BACKUP",
            ingredient_id="BHM-CUSTOM",
            unit_price_idr=Decimal("130000.00"),
            price_multiplier=Decimal("1.00"),
            moq_qty=Decimal("2.00"),
            lead_time_hours=8,
            is_mock_api=True,
        )
    )
    isolated_db_session.add(
        TransferTicket(
            source_branch_id="CBG-B",
            target_branch_id="CBG-A",
            locked_batch_id="BATCH-B-SLM-01",
            ingredient_id="BHM-SALMON",
            qty=Decimal("2.00"),
            status="IN_TRANSIT",
        )
    )
    isolated_db_session.add(
        PurchaseOrder(
            supplier_id="SUP-BACKUP",
            target_branch_id="CBG-A",
            ingredient_id="BHM-SALMON",
            qty=Decimal("5.00"),
            total_cost_idr=Decimal("1091500.00"),
            idempotency_key=uuid.uuid4(),
        )
    )
    isolated_db_session.commit()

    # Buat draf HITL + Approve agar hitl_queue dan audit_logs juga terisi
    draft = _insert_sample_draft(isolated_db_session)
    approve_res = api_client.post(f"/api/hitl/{draft.draft_id}/approve", headers=demo_headers)
    assert approve_res.status_code == 200

    # Daftarkan 1 agent run selesai di memori & simulasi pemakaian kuota Q1 (3 run terpakai di DB)
    token = demo_headers["X-Demo-Session"]
    session_row = isolated_db_session.get(DemoSession, token)
    assert session_row is not None
    session_row.runs_used = 3
    isolated_db_session.commit()
    completed_run = agent.create_agent_run(
        session_token=token,
        request=WhatIfRequest(scenario_code="DEMAND_SPIKE_DELAY"),
        mode="REPLAY_MODE",
    )
    completed_run.status = "INTERRUPTED_HITL"

    # 2) Jalankan POST /api/demo/reset
    reset_res = api_client.post("/api/demo/reset", headers=demo_headers)
    assert reset_res.status_code == 200, reset_res.text
    body = reset_res.json()

    expected_counts = {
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
    assert body["counts"] == expected_counts
    assert _parse_iso_utc(body["reset_at"]).tzinfo is not None
    assert isinstance(body["message"], str) and body["message"].strip()

    # 3) Verifikasi kondisi DB nyata & pemulihan nilai baseline
    isolated_db_session.expire_all()
    assert _count_all_tables(isolated_db_session) == expected_counts
    restored_a = isolated_db_session.get(Branch, "CBG-A")
    assert restored_a is not None and restored_a.name == "Dapur Pusat Kemang"
    assert isolated_db_session.get(Branch, "CBG-CUSTOM") is None

    # 4) Verifikasi in-memory agent runs bersih, namun sesi & counter kuota RULE-03 tetap utuh
    assert agent.get_agent_run(str(completed_run.run_id)) is None
    status_res = api_client.get("/api/demo/status", headers=demo_headers)
    assert status_res.status_code == 200
    assert status_res.json()["session_active"] is True
    assert status_res.json()["session_runs_used"] == 3


def test_demo_reset_blocks_with_409_when_agent_run_is_running(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    isolated_db_session.add(
        Branch(
            id="CBG-KEEP",
            code="CBG-KEEP",
            name="Cabang Jangan Dihapus",
            location="Bogor",
            transfer_cost_base_idr=Decimal("25000.00"),
        )
    )
    isolated_db_session.commit()

    running = agent.create_agent_run(
        session_token=demo_headers["X-Demo-Session"],
        request=WhatIfRequest(scenario_code="EXPIRY_SURPLUS_RESCUE"),
        mode="REPLAY_MODE",
    )
    running.status = "RUNNING"

    res = api_client.post("/api/demo/reset", headers=demo_headers)
    assert res.status_code == 409, res.text
    assert res.json()["code"] == "AGENT_RUN_IN_PROGRESS"

    # Pastikan DB & registry tidak disentuh
    isolated_db_session.expire_all()
    assert isolated_db_session.get(Branch, "CBG-KEEP") is not None
    assert agent.get_agent_run(str(running.run_id)) is not None


# ---------------------------------------------------------------------------
# OWASP Sanitization: 503 DATABASE_UNAVAILABLE + Rollback Across All 4 Endpoints
# ---------------------------------------------------------------------------


def test_hitl_and_reset_endpoints_sanitize_database_errors_as_503(
    demo_headers: dict[str, str],
) -> None:
    preserved_run = agent.create_agent_run(
        session_token=demo_headers["X-Demo-Session"],
        request=WhatIfRequest(scenario_code="MOQ_WASTE_TRAP"),
        mode="REPLAY_MODE",
    )
    preserved_run.status = "INTERRUPTED_HITL"

    draft_id = uuid.uuid4()
    cases: list[tuple[str, str, dict[str, str], bool]] = [
        ("GET", "/api/hitl/queue", {}, False),
        ("GET", f"/api/hitl/{draft_id}", {}, False),
        ("POST", f"/api/hitl/{draft_id}/approve", demo_headers, True),
        ("POST", "/api/demo/reset", demo_headers, True),
    ]

    for method, path, headers, expects_rollback in cases:
        stub = FailingRollbackSessionStub()

        def _make_failing_override(
            target_stub: FailingRollbackSessionStub,
        ) -> Any:
            def _override_failing_db() -> Generator[Any, None, None]:
                yield target_stub

            return _override_failing_db

        app.dependency_overrides[get_db] = _make_failing_override(stub)
        app.dependency_overrides[require_demo_session] = lambda: demo_headers["X-Demo-Session"]
        try:
            with TestClient(app) as client:
                res = client.request(method, path, headers=headers)
        finally:
            app.dependency_overrides.clear()

        assert res.status_code == 503, f"{method} {path} returned {res.status_code}: {res.text}"
        body = res.json()
        assert body["code"] == "DATABASE_UNAVAILABLE"
        assert "secret_password_123" not in res.text
        assert "neon.tech" not in res.text
        if expects_rollback:
            assert stub.rolled_back is True, f"{method} {path} wajib memanggil db.rollback()"

    # Kegagalan DB saat reset TIDAK boleh memanggil clear_agent_runs()
    assert agent.get_agent_run(str(preserved_run.run_id)) is not None


# ---------------------------------------------------------------------------
# Direct DB Layer Tests: seed_baseline(commit=False) & reset_simulation_data()
# ---------------------------------------------------------------------------


def test_seed_baseline_commit_false_and_reset_simulation_data_direct(
    isolated_db_session: Session,
) -> None:
    from backend.app.seed import reset_simulation_data

    # Uji jebakan autoflush=False: objek baru ditambahkan tanpa flush sebelum reset dipanggil
    isolated_db_session.add(
        Branch(
            id="CBG-PENDING-UNFLUSHED",
            code="CBG-UNFL",
            name="Objek Belum Ter-Flush",
            location="Bekasi",
            transfer_cost_base_idr=Decimal("25000.00"),
        )
    )

    counts = reset_simulation_data(isolated_db_session)
    assert counts == {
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
    assert _count_all_tables(isolated_db_session) == counts
    assert isolated_db_session.get(Branch, "CBG-PENDING-UNFLUSHED") is None

    # Uji backward-compatibility seed_baseline(commit=False) & default commit=True (idempoten 0 baru)
    inserted_no_commit = seed_baseline(isolated_db_session, commit=False)
    assert all(v == 0 for v in inserted_no_commit.values())
    inserted_default = seed_baseline(isolated_db_session)
    assert all(v == 0 for v in inserted_default.values())
