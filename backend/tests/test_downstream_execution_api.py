"""TDD specification & integration tests for Downstream Execution & Idempotent Mock Webhook (Issue #13 / E2-S2).

Covers:
- FR-09, RULE-06, RULE-10, RULE-12: Atomic downstream execution in POST /api/hitl/{draft_id}/approve
  (donor Batch Conditional Atomic UPDATE `1A`, TransferTicket IN_TRANSIT locked_batch_id,
   PurchaseOrder SENT_TO_MOCK_WEBHOOK with deterministic UUID v5 or optional Idempotency-Key header,
   17-key forensic AuditLog, partial Transfer-only / PO-only combinations, full rollback on 409)
- FR-09, RULE-10: Idempotent Mock Supplier PO Webhook at POST /api/mock-suppliers/webhook/po
  (201 Created with auto-calculated catalog price or explicit cost, 200 OK idempotent replay `2A`
   with duplicate_prevented=True + PO_DUPLICATE_PREVENTED AuditLog, 409 payload mismatch `3A`,
   409 SUPPLIER_INGREDIENT_MISMATCH, begin_nested() savepoint recovery on concurrent IntegrityError)
- RULE-02 & OWASP sanitization: 401 DEMO_SESSION_REQUIRED, 404 master not found, 422 VALIDATION_ERROR,
  and 503 DATABASE_UNAVAILABLE with explicit rollback & zero credential leak.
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
    HitlQueue,
    PurchaseOrder,
    Supplier,
    TransferTicket,
)


@pytest.fixture(autouse=True)
def _clean_in_memory_registries() -> Generator[None, None, None]:
    """Keep in-memory agent runs and demo sessions isolated across tests."""
    agent.clear_agent_runs()
    try:
        yield
    finally:
        agent.clear_agent_runs()
        demo_session.clear_demo_sessions()


class FailingRollbackSessionStub:
    """DB session stub raising OperationalError on first query & tracking rollback()."""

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

    def scalar(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def get(self, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        return None


class _RaceFirstScalarNoneSessionProxy:
    """Proxy wrapping a real Session that returns None on the first scalar() call.

    Mensimulasikan dua request paralel menembus Pre-Lookup SELECT bersamaan sehingga
    INSERT kedua menghantam constraint UNIQUE(idempotency_key) nyata di dalam `begin_nested()`.
    """

    def __init__(self, inner: Session) -> None:
        self._inner = inner
        self._first_scalar_suppressed = False

    def scalar(self, statement: Any, *args: Any, **kwargs: Any) -> Any:
        if not self._first_scalar_suppressed:
            self._first_scalar_suppressed = True
            return None
        return self._inner.scalar(statement, *args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)


def _insert_draft(
    session: Session,
    *,
    status: str = "PENDING_APPROVAL",
    target_branch_id: str = "CBG-A",
    source_branch_id: str | None = "CBG-B",
    locked_batch_id: str | None = "BATCH-B-SLM-01",
    ingredient_id: str = "BHM-SALMON",
    proposed_transfer_qty: Decimal = Decimal("7.50"),
    proposed_supplier_id: str | None = "SUP-BACKUP",
    proposed_po_qty: Decimal = Decimal("5.00"),
    estimated_po_cost_idr: Decimal = Decimal("1091500.00"),
) -> HitlQueue:
    now = datetime.now(timezone.utc)  # noqa: UP017
    draft = HitlQueue(
        run_id=uuid.uuid4(),
        status=status,
        snapshot_timestamp=now - timedelta(minutes=2),
        target_branch_id=target_branch_id,
        source_branch_id=source_branch_id,
        locked_batch_id=locked_batch_id,
        ingredient_id=ingredient_id,
        net_deficit_qty=Decimal("12.50"),
        proposed_transfer_qty=proposed_transfer_qty,
        estimated_transfer_cost_idr=(
            Decimal("25000.00") if proposed_transfer_qty > Decimal("0.00") else Decimal("0.00")
        ),
        saved_waste_value_idr=(
            Decimal("1387500.00") if proposed_transfer_qty > Decimal("0.00") else Decimal("0.00")
        ),
        proposed_supplier_id=proposed_supplier_id,
        proposed_po_qty=proposed_po_qty,
        estimated_po_cost_idr=estimated_po_cost_idr,
        waste_risk_warning=False,
        reject_count=0,
        badges=[status, "EXPIRING_SOON"],
        reasoning_summary="Rencana transfer FEFO dan PO pemasok cadangan untuk uji E2-S2.",
        created_at=now,
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    return draft


def _count_rows(session: Session, model: Any) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


# ---------------------------------------------------------------------------
# AC-1 & AC-2: Atomic Approve Downstream Execution (Transfer + PO / Partial)
# ---------------------------------------------------------------------------


def test_approve_draft_with_transfer_and_po_executes_atomically(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    draft = _insert_draft(isolated_db_session)
    expected_key = uuid.uuid5(uuid.NAMESPACE_URL, f"derwigo:po:{draft.draft_id}")

    res = api_client.post(f"/api/hitl/{draft.draft_id}/approve", headers=demo_headers)
    assert res.status_code == 200, res.text
    body = res.json()

    assert body["draft"]["status"] == "APPROVED"
    assert "PENDING_APPROVAL" not in body["draft"]["badges"]
    assert body["transfer_ticket_id"] is not None
    assert body["purchase_order_id"] is not None
    assert body["idempotency_key"] == str(expected_key)
    assert body["duplicate_prevented"] is False
    assert "Epik 2" not in body["message"]

    ticket_id = uuid.UUID(body["transfer_ticket_id"])
    po_id = uuid.UUID(body["purchase_order_id"])
    audit_id = uuid.UUID(body["audit_log_id"])

    isolated_db_session.expire_all()
    donor_batch = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert donor_batch is not None
    assert donor_batch.remaining_qty == Decimal("6.50")

    ticket = isolated_db_session.get(TransferTicket, ticket_id)
    assert ticket is not None
    assert ticket.source_branch_id == "CBG-B"
    assert ticket.target_branch_id == "CBG-A"
    assert ticket.locked_batch_id == "BATCH-B-SLM-01"
    assert ticket.ingredient_id == "BHM-SALMON"
    assert ticket.qty == Decimal("7.50")
    assert ticket.status == "IN_TRANSIT"
    assert ticket.received_at is None

    po = isolated_db_session.get(PurchaseOrder, po_id)
    assert po is not None
    assert po.supplier_id == "SUP-BACKUP"
    assert po.target_branch_id == "CBG-A"
    assert po.ingredient_id == "BHM-SALMON"
    assert po.qty == Decimal("5.00")
    assert po.total_cost_idr == Decimal("1091500.00")
    assert po.idempotency_key == expected_key
    assert po.duplicate_prevented is False
    assert po.status == "SENT_TO_MOCK_WEBHOOK"

    audit_rows = list(isolated_db_session.scalars(select(AuditLog)).all())
    assert len(audit_rows) == 1
    audit = audit_rows[0]
    assert audit.id == audit_id
    assert audit.event_type == "HITL_APPROVED"
    assert audit.actor_role == "MANAGER"
    assert audit.idempotency_key == expected_key
    assert isinstance(audit.metadata_json, dict)
    assert len(audit.metadata_json) == 17
    assert audit.metadata_json["transfer_ticket_id"] == str(ticket_id)
    assert audit.metadata_json["purchase_order_id"] == str(po_id)
    assert audit.metadata_json["idempotency_key"] == str(expected_key)
    assert audit.metadata_json["duplicate_prevented"] is False


def test_approve_draft_transfer_only_and_po_only(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    transfer_only = _insert_draft(
        isolated_db_session,
        proposed_transfer_qty=Decimal("4.00"),
        proposed_supplier_id=None,
        proposed_po_qty=Decimal("0.00"),
        estimated_po_cost_idr=Decimal("0.00"),
    )
    res_transfer = api_client.post(
        f"/api/hitl/{transfer_only.draft_id}/approve",
        headers=demo_headers,
    )
    assert res_transfer.status_code == 200, res_transfer.text
    body_t = res_transfer.json()
    assert body_t["transfer_ticket_id"] is not None
    assert body_t["purchase_order_id"] is None
    assert body_t["idempotency_key"] is None
    assert body_t["duplicate_prevented"] is False

    isolated_db_session.expire_all()
    donor_after_transfer = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert donor_after_transfer is not None
    assert donor_after_transfer.remaining_qty == Decimal("10.00")
    assert _count_rows(isolated_db_session, TransferTicket) == 1
    assert _count_rows(isolated_db_session, PurchaseOrder) == 0

    po_only = _insert_draft(
        isolated_db_session,
        source_branch_id=None,
        locked_batch_id=None,
        proposed_transfer_qty=Decimal("0.00"),
        proposed_supplier_id="SUP-BACKUP",
        proposed_po_qty=Decimal("5.00"),
        estimated_po_cost_idr=Decimal("1091500.00"),
    )
    res_po = api_client.post(
        f"/api/hitl/{po_only.draft_id}/approve",
        headers=demo_headers,
    )
    assert res_po.status_code == 200, res_po.text
    body_p = res_po.json()
    assert body_p["transfer_ticket_id"] is None
    assert body_p["purchase_order_id"] is not None
    assert body_p["idempotency_key"] is not None
    assert body_p["duplicate_prevented"] is False

    isolated_db_session.expire_all()
    donor_after_po = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert donor_after_po is not None
    assert donor_after_po.remaining_qty == Decimal("10.00")
    assert _count_rows(isolated_db_session, TransferTicket) == 1
    assert _count_rows(isolated_db_session, PurchaseOrder) == 1


# ---------------------------------------------------------------------------
# AC-5 & Defensive Draft Guards: Full Rollback on 409
# ---------------------------------------------------------------------------


def test_approve_insufficient_donor_stock_and_batch_mismatch_rolls_back_completely(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    donor_batch = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert donor_batch is not None
    donor_batch.remaining_qty = Decimal("2.00")
    isolated_db_session.commit()

    insufficient_draft = _insert_draft(
        isolated_db_session,
        proposed_transfer_qty=Decimal("7.50"),
        proposed_po_qty=Decimal("5.00"),
    )
    res_low = api_client.post(
        f"/api/hitl/{insufficient_draft.draft_id}/approve",
        headers=demo_headers,
    )
    assert res_low.status_code == 409, res_low.text
    assert res_low.json()["code"] == "INSUFFICIENT_DONOR_BATCH_STOCK"

    isolated_db_session.expire_all()
    refreshed_draft = isolated_db_session.get(HitlQueue, insufficient_draft.draft_id)
    assert refreshed_draft is not None and refreshed_draft.status == "PENDING_APPROVAL"
    refreshed_batch = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert refreshed_batch is not None and refreshed_batch.remaining_qty == Decimal("2.00")
    assert _count_rows(isolated_db_session, TransferTicket) == 0
    assert _count_rows(isolated_db_session, PurchaseOrder) == 0
    assert _count_rows(isolated_db_session, AuditLog) == 0

    # Batch donor tidak cocok dengan source_branch_id (CBG-C menunjuk batch milik CBG-B)
    wrong_branch_draft = _insert_draft(
        isolated_db_session,
        source_branch_id="CBG-C",
        locked_batch_id="BATCH-B-SLM-01",
        proposed_transfer_qty=Decimal("1.00"),
        proposed_po_qty=Decimal("0.00"),
        proposed_supplier_id=None,
        estimated_po_cost_idr=Decimal("0.00"),
    )
    res_mismatch = api_client.post(
        f"/api/hitl/{wrong_branch_draft.draft_id}/approve",
        headers=demo_headers,
    )
    assert res_mismatch.status_code == 409, res_mismatch.text
    assert res_mismatch.json()["code"] == "INSUFFICIENT_DONOR_BATCH_STOCK"
    isolated_db_session.expire_all()
    assert isolated_db_session.get(HitlQueue, wrong_branch_draft.draft_id).status == "PENDING_APPROVAL"  # type: ignore[union-attr]
    assert _count_rows(isolated_db_session, TransferTicket) == 0
    assert _count_rows(isolated_db_session, AuditLog) == 0


def test_approve_invalid_nullable_draft_state_rolls_back(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    missing_batch_draft = _insert_draft(
        isolated_db_session,
        source_branch_id="CBG-B",
        locked_batch_id=None,
        proposed_transfer_qty=Decimal("5.00"),
        proposed_po_qty=Decimal("0.00"),
        proposed_supplier_id=None,
        estimated_po_cost_idr=Decimal("0.00"),
    )
    res_no_batch = api_client.post(
        f"/api/hitl/{missing_batch_draft.draft_id}/approve",
        headers=demo_headers,
    )
    assert res_no_batch.status_code == 409, res_no_batch.text
    assert res_no_batch.json()["code"] == "INVALID_HITL_DRAFT_STATE"

    # Transfer valid tetapi PO > 0 tanpa proposed_supplier_id -> fail-fast & stok donor utuh
    missing_supplier_draft = _insert_draft(
        isolated_db_session,
        source_branch_id="CBG-B",
        locked_batch_id="BATCH-B-SLM-01",
        proposed_transfer_qty=Decimal("5.00"),
        proposed_supplier_id=None,
        proposed_po_qty=Decimal("5.00"),
        estimated_po_cost_idr=Decimal("1091500.00"),
    )
    res_no_supplier = api_client.post(
        f"/api/hitl/{missing_supplier_draft.draft_id}/approve",
        headers=demo_headers,
    )
    assert res_no_supplier.status_code == 409, res_no_supplier.text
    assert res_no_supplier.json()["code"] == "INVALID_HITL_DRAFT_STATE"

    isolated_db_session.expire_all()
    donor_batch = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert donor_batch is not None and donor_batch.remaining_qty == Decimal("14.00")
    assert _count_rows(isolated_db_session, TransferTicket) == 0
    assert _count_rows(isolated_db_session, PurchaseOrder) == 0
    assert _count_rows(isolated_db_session, AuditLog) == 0


# ---------------------------------------------------------------------------
# Isu 4: Optional Idempotency-Key Header on /approve (Replay, Mismatch, 422)
# ---------------------------------------------------------------------------


def test_approve_with_custom_idempotency_key_header_replay_mismatch_and_422(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    shared_key = uuid.uuid4()
    seed_po_res = api_client.post(
        "/api/mock-suppliers/webhook/po",
        headers=demo_headers,
        json={
            "idempotency_key": str(shared_key),
            "supplier_id": "SUP-BACKUP",
            "target_branch_id": "CBG-A",
            "ingredient_id": "BHM-SALMON",
            "qty": 5.0,
            "total_cost_idr": 1091500.0,
        },
    )
    assert seed_po_res.status_code == 201, seed_po_res.text
    existing_po_id = seed_po_res.json()["po_id"]

    # 1) Approve dengan header Idempotency-Key identik & isi PO identik -> graceful reuse (Opsi 1)
    matching_draft = _insert_draft(
        isolated_db_session,
        proposed_transfer_qty=Decimal("2.00"),
        proposed_supplier_id="SUP-BACKUP",
        proposed_po_qty=Decimal("5.00"),
        estimated_po_cost_idr=Decimal("1091500.00"),
    )
    res_reuse = api_client.post(
        f"/api/hitl/{matching_draft.draft_id}/approve",
        headers={**demo_headers, "Idempotency-Key": str(shared_key)},
    )
    assert res_reuse.status_code == 200, res_reuse.text
    body_reuse = res_reuse.json()
    assert body_reuse["purchase_order_id"] == existing_po_id
    assert body_reuse["idempotency_key"] == str(shared_key)
    assert body_reuse["duplicate_prevented"] is True

    isolated_db_session.expire_all()
    assert _count_rows(isolated_db_session, PurchaseOrder) == 1
    audit_events = [
        row.event_type
        for row in isolated_db_session.scalars(
            select(AuditLog).order_by(AuditLog.created_at.asc())
        ).all()
    ]
    assert "PO_DUPLICATE_PREVENTED" in audit_events
    assert "HITL_APPROVED" in audit_events

    # 2) Approve dengan Idempotency-Key sama tetapi qty berbeda -> 409 mismatch + full rollback
    mismatch_draft = _insert_draft(
        isolated_db_session,
        proposed_transfer_qty=Decimal("3.00"),
        proposed_supplier_id="SUP-BACKUP",
        proposed_po_qty=Decimal("8.00"),
        estimated_po_cost_idr=Decimal("1746400.00"),
    )
    res_mismatch = api_client.post(
        f"/api/hitl/{mismatch_draft.draft_id}/approve",
        headers={**demo_headers, "Idempotency-Key": str(shared_key)},
    )
    assert res_mismatch.status_code == 409, res_mismatch.text
    assert res_mismatch.json()["code"] == "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH"

    isolated_db_session.expire_all()
    assert isolated_db_session.get(HitlQueue, mismatch_draft.draft_id).status == "PENDING_APPROVAL"  # type: ignore[union-attr]
    # Stok donor tetap 12.00 (14.00 - 2.00 dari matching_draft, tidak terpotong 3.00)
    assert isolated_db_session.get(Batch, "BATCH-B-SLM-01").remaining_qty == Decimal("12.00")  # type: ignore[union-attr]
    assert _count_rows(isolated_db_session, TransferTicket) == 1
    assert _count_rows(isolated_db_session, PurchaseOrder) == 1

    # 3) Header Idempotency-Key bukan UUID valid -> 422 VALIDATION_ERROR
    res_bad_header = api_client.post(
        f"/api/hitl/{mismatch_draft.draft_id}/approve",
        headers={**demo_headers, "Idempotency-Key": "bukan-uuid"},
    )
    assert res_bad_header.status_code == 422
    assert res_bad_header.json()["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# AC-3 & AC-4: Mock Supplier Webhook PO (201, 200 Replay, 409 Mismatch, Savepoint)
# ---------------------------------------------------------------------------


def test_mock_webhook_po_first_call_201_auto_cost_and_idempotent_replay_200(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    key = uuid.uuid4()
    payload = {
        "idempotency_key": str(key),
        "supplier_id": "SUP-BACKUP",
        "target_branch_id": "CBG-A",
        "ingredient_id": "BHM-SALMON",
        "qty": 5.0,
    }

    # Pertama: 201 Created, total_cost_idr otomatis dari katalog (185000 * 1.18 * 5 = 1091500)
    first = api_client.post(
        "/api/mock-suppliers/webhook/po",
        headers=demo_headers,
        json=payload,
    )
    assert first.status_code == 201, first.text
    first_body = first.json()
    assert first_body["supplier_id"] == "SUP-BACKUP"
    assert first_body["target_branch_id"] == "CBG-A"
    assert first_body["ingredient_id"] == "BHM-SALMON"
    assert first_body["qty"] == 5.0
    assert first_body["total_cost_idr"] == 1091500.0
    assert first_body["idempotency_key"] == str(key)
    assert first_body["duplicate_prevented"] is False
    assert first_body["status"] == "SENT_TO_MOCK_WEBHOOK"

    # Kedua (replay identik): 200 OK, po_id sama, duplicate_prevented=True, +1 AuditLog
    replay = api_client.post(
        "/api/mock-suppliers/webhook/po",
        headers=demo_headers,
        json=payload,
    )
    assert replay.status_code == 200, replay.text
    replay_body = replay.json()
    assert replay_body["po_id"] == first_body["po_id"]
    assert replay_body["idempotency_key"] == str(key)
    assert replay_body["duplicate_prevented"] is True
    assert replay_body["total_cost_idr"] == 1091500.0

    isolated_db_session.expire_all()
    assert _count_rows(isolated_db_session, PurchaseOrder) == 1
    audits = list(isolated_db_session.scalars(select(AuditLog)).all())
    assert len(audits) == 1
    assert audits[0].event_type == "PO_DUPLICATE_PREVENTED"
    assert audits[0].actor_role == "SYSTEM"
    assert audits[0].idempotency_key == key


def test_mock_webhook_po_explicit_cost_and_payload_mismatch_409(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    key = uuid.uuid4()
    first = api_client.post(
        "/api/mock-suppliers/webhook/po",
        headers=demo_headers,
        json={
            "idempotency_key": str(key),
            "supplier_id": "SUP-BACKUP",
            "target_branch_id": "CBG-A",
            "ingredient_id": "BHM-SALMON",
            "qty": 5.0,
            "total_cost_idr": 950000.0,
        },
    )
    assert first.status_code == 201, first.text
    assert first.json()["total_cost_idr"] == 950000.0

    # Ubah salah satu dari 4 field inti (qty / supplier / ingredient / branch) -> 409 MISMATCH
    for mutated in (
        {"qty": 6.0},
        {"supplier_id": "SUP-EMERGENCY"},
        {"ingredient_id": "BHM-AYAM"},
        {"target_branch_id": "CBG-B"},
    ):
        req_body = {
            "idempotency_key": str(key),
            "supplier_id": "SUP-BACKUP",
            "target_branch_id": "CBG-A",
            "ingredient_id": "BHM-SALMON",
            "qty": 5.0,
            **mutated,
        }
        res = api_client.post(
            "/api/mock-suppliers/webhook/po",
            headers=demo_headers,
            json=req_body,
        )
        assert res.status_code == 409, res.text
        assert res.json()["code"] == "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH"

    isolated_db_session.expire_all()
    assert _count_rows(isolated_db_session, PurchaseOrder) == 1
    stored = isolated_db_session.scalar(
        select(PurchaseOrder).where(PurchaseOrder.idempotency_key == key)
    )
    assert stored is not None
    assert stored.qty == Decimal("5.00")
    assert stored.duplicate_prevented is False


def test_mock_webhook_po_supplier_ingredient_mismatch_returns_409(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    locked_supplier = Supplier(
        id="SUP-AYAM-ONLY",
        name="CV Khusus Ayam",
        tier="BACKUP",
        ingredient_id="BHM-AYAM",
        unit_price_idr=Decimal("52000.00"),
        price_multiplier=Decimal("1.00"),
        moq_qty=Decimal("2.00"),
        lead_time_hours=8,
        is_mock_api=True,
    )
    isolated_db_session.add(locked_supplier)
    isolated_db_session.commit()

    res = api_client.post(
        "/api/mock-suppliers/webhook/po",
        headers=demo_headers,
        json={
            "idempotency_key": str(uuid.uuid4()),
            "supplier_id": "SUP-AYAM-ONLY",
            "target_branch_id": "CBG-A",
            "ingredient_id": "BHM-SALMON",
            "qty": 3.0,
        },
    )
    assert res.status_code == 409, res.text
    assert res.json()["code"] == "SUPPLIER_INGREDIENT_MISMATCH"
    assert _count_rows(isolated_db_session, PurchaseOrder) == 0


def test_mock_webhook_po_savepoint_recovers_from_concurrent_integrity_error(
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    race_key = uuid.uuid4()
    existing_po = PurchaseOrder(
        supplier_id="SUP-BACKUP",
        target_branch_id="CBG-A",
        ingredient_id="BHM-SALMON",
        qty=Decimal("5.00"),
        total_cost_idr=Decimal("1091500.00"),
        idempotency_key=race_key,
        duplicate_prevented=False,
        status="SENT_TO_MOCK_WEBHOOK",
    )
    isolated_db_session.add(existing_po)
    isolated_db_session.commit()
    isolated_db_session.refresh(existing_po)

    proxy = _RaceFirstScalarNoneSessionProxy(isolated_db_session)

    def _override_race_db() -> Generator[Any, None, None]:
        yield proxy

    app.dependency_overrides[get_db] = _override_race_db
    try:
        with TestClient(app) as race_client:
            res = race_client.post(
                "/api/mock-suppliers/webhook/po",
                headers=demo_headers,
                json={
                    "idempotency_key": str(race_key),
                    "supplier_id": "SUP-BACKUP",
                    "target_branch_id": "CBG-A",
                    "ingredient_id": "BHM-SALMON",
                    "qty": 5.0,
                },
            )
    finally:
        app.dependency_overrides.clear()

    assert res.status_code == 200, res.text
    body = res.json()
    assert body["po_id"] == str(existing_po.po_id)
    assert body["duplicate_prevented"] is True

    isolated_db_session.expire_all()
    assert _count_rows(isolated_db_session, PurchaseOrder) == 1
    audits = list(isolated_db_session.scalars(select(AuditLog)).all())
    assert len(audits) == 1
    assert audits[0].event_type == "PO_DUPLICATE_PREVENTED"


# ---------------------------------------------------------------------------
# AC-6: Auth 401, Not Found 404, Validation 422, & Sanitized DB 503
# ---------------------------------------------------------------------------


def test_mock_webhook_po_auth_401_not_found_404_validation_422_and_db_503(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    valid_payload = {
        "idempotency_key": str(uuid.uuid4()),
        "supplier_id": "SUP-BACKUP",
        "target_branch_id": "CBG-A",
        "ingredient_id": "BHM-SALMON",
        "qty": 5.0,
    }

    # 1) 401 tanpa sesi demo aktif (RULE-02)
    res_no_auth = api_client.post("/api/mock-suppliers/webhook/po", json=valid_payload)
    assert res_no_auth.status_code == 401
    assert res_no_auth.json()["code"] == "DEMO_SESSION_REQUIRED"
    assert _count_rows(isolated_db_session, PurchaseOrder) == 0

    # 2) 404 master tidak ditemukan
    for field, value, expected_code in (
        ("supplier_id", "SUP-TIDAK-ADA", "SUPPLIER_NOT_FOUND"),
        ("target_branch_id", "CBG-TIDAK-ADA", "BRANCH_NOT_FOUND"),
        ("ingredient_id", "BHM-TIDAK-ADA", "INGREDIENT_NOT_FOUND"),
    ):
        res_404 = api_client.post(
            "/api/mock-suppliers/webhook/po",
            headers=demo_headers,
            json={**valid_payload, "idempotency_key": str(uuid.uuid4()), field: value},
        )
        assert res_404.status_code == 404, res_404.text
        assert res_404.json()["code"] == expected_code

    # 3) 422 validasi Pydantic (UUID invalid, qty <= 0, total_cost_idr < 0)
    for bad_fields in (
        {"idempotency_key": "bukan-uuid-valid"},
        {"qty": 0},
        {"qty": -2.5},
        {"total_cost_idr": -100},
    ):
        res_422 = api_client.post(
            "/api/mock-suppliers/webhook/po",
            headers=demo_headers,
            json={**valid_payload, **bad_fields},
        )
        assert res_422.status_code == 422, res_422.text
        assert res_422.json()["code"] == "VALIDATION_ERROR"

    # 4) 503 DATABASE_UNAVAILABLE ter-sanitasi sejak kueri pertama + rollback()
    stub = FailingRollbackSessionStub()

    def _override_failing_db() -> Generator[FailingRollbackSessionStub, None, None]:
        yield stub

    app.dependency_overrides[get_db] = _override_failing_db
    app.dependency_overrides[require_demo_session] = lambda: demo_headers["X-Demo-Session"]
    try:
        with TestClient(app) as failing_client:
            res_503 = failing_client.post(
                "/api/mock-suppliers/webhook/po",
                headers=demo_headers,
                json=valid_payload,
            )
    finally:
        app.dependency_overrides.clear()

    assert res_503.status_code == 503, res_503.text
    assert res_503.json()["code"] == "DATABASE_UNAVAILABLE"
    assert "secret_password_123" not in res_503.text
    assert stub.rolled_back is True
