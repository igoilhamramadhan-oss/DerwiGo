"""TDD specification & integration tests for Logistics Transfers, PO List, & Audit Logs (Issue #21 / E2-S4a).

Covers:
- FR-02, RULE-02: Public read-only preview on GET /api/logistics/transfers,
  GET /api/logistics/purchase-orders, and GET /api/audit-logs (200 without X-Demo-Session),
  including server-enriched names, expires_at from donor batch, and deterministic ordering.
- Filter normalization & validation: target_branch_id, status, actor_role, event_type, limit
  (empty string normalized to None -> all items; unknown enum -> 422 VALIDATION_ERROR).
- FR-11, UJ-3: Atomic kitchen head confirmation POST /api/logistics/transfers/{ticket_id}/confirm
  (optional body branch_id, IN_TRANSIT -> RECEIVED, received_at set, deterministic Batch
   TRF-{target_branch}-{hex8} created with identical donor expires_at visible in GET /api/batches,
   1 AuditLog TRANSFER_RECEIVED with actor_role="KITCHEN_HEAD" and 9-key metadata_json).
- FR-11, RULE-12 & OWASP guards: 401 DEMO_SESSION_REQUIRED, 404 TRANSFER_TICKET_NOT_FOUND,
  409 TRANSFER_ALREADY_RECEIVED (double confirm), 409 TRANSFER_BRANCH_MISMATCH,
  409 BATCH_ALREADY_EXPIRED, 422 VALIDATION_ERROR, and 503 DATABASE_UNAVAILABLE with rollback().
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
from backend.app.main import app
from backend.app.models import (
    AuditLog,
    Batch,
    PurchaseOrder,
    TransferTicket,
)


@pytest.fixture(autouse=True)
def _clean_in_memory_registries() -> Generator[None, None, None]:
    """Keep in-memory agent runs and demo sessions isolated per test."""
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


def _parse_iso_utc(raw: str) -> datetime:
    """Parse Pydantic ISO-8601 UTC string (including trailing 'Z') across Python 3.10-3.12."""
    return datetime.fromisoformat(raw.replace("Z", "+00:00"))  # noqa: FURB162


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)  # noqa: UP017
    return dt.astimezone(timezone.utc)  # noqa: UP017


def _count_rows(session: Session, model: Any) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _insert_transfer_ticket(
    session: Session,
    *,
    source_branch_id: str = "CBG-B",
    target_branch_id: str = "CBG-A",
    locked_batch_id: str = "BATCH-B-SLM-01",
    ingredient_id: str = "BHM-SALMON",
    qty: Decimal = Decimal("5.50"),
    status: str = "IN_TRANSIT",
    created_at: datetime | None = None,
    received_at: datetime | None = None,
) -> TransferTicket:
    now = datetime.now(timezone.utc)  # noqa: UP017
    ticket = TransferTicket(
        source_branch_id=source_branch_id,
        target_branch_id=target_branch_id,
        locked_batch_id=locked_batch_id,
        ingredient_id=ingredient_id,
        qty=qty,
        status=status,
        created_at=created_at or now,
        received_at=received_at,
    )
    session.add(ticket)
    session.commit()
    session.refresh(ticket)
    return ticket


def _insert_purchase_order(
    session: Session,
    *,
    supplier_id: str = "SUP-BACKUP",
    target_branch_id: str = "CBG-A",
    ingredient_id: str = "BHM-SALMON",
    qty: Decimal = Decimal("5.00"),
    total_cost_idr: Decimal = Decimal("1091500.00"),
    duplicate_prevented: bool = False,
    created_at: datetime | None = None,
) -> PurchaseOrder:
    po = PurchaseOrder(
        supplier_id=supplier_id,
        target_branch_id=target_branch_id,
        ingredient_id=ingredient_id,
        qty=qty,
        total_cost_idr=total_cost_idr,
        idempotency_key=uuid.uuid4(),
        duplicate_prevented=duplicate_prevented,
        status="SENT_TO_MOCK_WEBHOOK",
        created_at=created_at or datetime.now(timezone.utc),  # noqa: UP017
    )
    session.add(po)
    session.commit()
    session.refresh(po)
    return po


def _insert_audit_log(
    session: Session,
    *,
    event_type: str,
    actor_role: str,
    summary: str,
    snapshot_timestamp: datetime | None = None,
    created_at: datetime | None = None,
) -> AuditLog:
    log = AuditLog(
        event_type=event_type,
        actor_role=actor_role,
        summary=summary,
        snapshot_timestamp=snapshot_timestamp,
        idempotency_key=None,
        manual_override=False,
        reject_reason=None,
        metadata_json={"source": "test_logistics_and_audit_api"},
        created_at=created_at or datetime.now(timezone.utc),  # noqa: UP017
    )
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


# ---------------------------------------------------------------------------
# AC-1: Public Read-Only Preview & Deterministic Ordering + Enrichment
# ---------------------------------------------------------------------------


def test_get_logistics_and_audit_logs_public_read_only_and_ordering(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017

    # Tiket RECEIVED lebih baru vs dua tiket IN_TRANSIT -> IN_TRANSIT wajib tampil teratas
    received_newest = _insert_transfer_ticket(
        isolated_db_session,
        source_branch_id="CBG-C",
        target_branch_id="CBG-A",
        locked_batch_id="BATCH-C-SLM-01",
        qty=Decimal("2.00"),
        status="RECEIVED",
        created_at=now,
        received_at=now,
    )
    in_transit_older = _insert_transfer_ticket(
        isolated_db_session,
        source_branch_id="CBG-B",
        target_branch_id="CBG-A",
        locked_batch_id="BATCH-B-SLM-01",
        qty=Decimal("4.50"),
        status="IN_TRANSIT",
        created_at=now - timedelta(minutes=15),
    )
    in_transit_newer = _insert_transfer_ticket(
        isolated_db_session,
        source_branch_id="CBG-B",
        target_branch_id="CBG-C",
        locked_batch_id="BATCH-B-AYM-01",
        ingredient_id="BHM-AYAM",
        qty=Decimal("3.00"),
        status="IN_TRANSIT",
        created_at=now - timedelta(minutes=5),
    )

    po_older = _insert_purchase_order(
        isolated_db_session,
        supplier_id="SUP-BACKUP",
        target_branch_id="CBG-A",
        created_at=now - timedelta(minutes=20),
    )
    po_newer = _insert_purchase_order(
        isolated_db_session,
        supplier_id="SUP-EMERGENCY",
        target_branch_id="CBG-C",
        ingredient_id="BHM-AYAM",
        qty=Decimal("6.00"),
        total_cost_idr=Decimal("469800.00"),
        duplicate_prevented=True,
        created_at=now - timedelta(minutes=2),
    )

    # Sertakan log dengan snapshot_timestamp=None untuk memastikan _optional_utc() aman
    log_older = _insert_audit_log(
        isolated_db_session,
        event_type="HITL_APPROVED",
        actor_role="MANAGER",
        summary="Manajer menyetujui draf transfer.",
        snapshot_timestamp=now - timedelta(minutes=10),
        created_at=now - timedelta(minutes=10),
    )
    log_newer = _insert_audit_log(
        isolated_db_session,
        event_type="TRANSFER_RECEIVED",
        actor_role="KITCHEN_HEAD",
        summary="Kepala dapur menerima batch transfer.",
        snapshot_timestamp=None,
        created_at=now - timedelta(minutes=1),
    )

    # 1) GET /api/logistics/transfers tanpa X-Demo-Session -> 200 OK (RULE-02)
    res_transfers = api_client.get("/api/logistics/transfers")
    assert res_transfers.status_code == 200, res_transfers.text
    transfers = res_transfers.json()
    assert [item["ticket_id"] for item in transfers] == [
        str(in_transit_newer.ticket_id),
        str(in_transit_older.ticket_id),
        str(received_newest.ticket_id),
    ]

    first_transfer = transfers[0]
    assert first_transfer["source_branch_name"] == "Cabang Senopati"
    assert first_transfer["target_branch_name"] == "Cabang Tebet"
    assert first_transfer["ingredient_name"] == "Dada Ayam Segar"
    assert first_transfer["ingredient_unit"] == "kg"
    assert first_transfer["qty"] == 3.0
    assert first_transfer["status"] == "IN_TRANSIT"
    assert first_transfer["received_at"] is None
    assert first_transfer["expires_at"] is not None
    assert first_transfer["hours_to_expiry"] is not None
    assert first_transfer["expiry_badge"] in {"SAFE", "EXPIRING_SOON", "CRITICAL"}

    assert transfers[2]["received_at"] is not None

    # 2) GET /api/logistics/purchase-orders tanpa X-Demo-Session -> 200 OK, created_at DESC
    res_pos = api_client.get("/api/logistics/purchase-orders")
    assert res_pos.status_code == 200, res_pos.text
    pos = res_pos.json()
    assert [item["po_id"] for item in pos] == [str(po_newer.po_id), str(po_older.po_id)]
    assert pos[0]["supplier_name"] == "UD Express Dapur 24J"
    assert pos[0]["target_branch_name"] == "Cabang Tebet"
    assert pos[0]["ingredient_name"] == "Dada Ayam Segar"
    assert pos[0]["ingredient_unit"] == "kg"
    assert pos[0]["duplicate_prevented"] is True

    # 3) GET /api/audit-logs tanpa X-Demo-Session -> 200 OK, created_at DESC
    res_logs = api_client.get("/api/audit-logs")
    assert res_logs.status_code == 200, res_logs.text
    logs = res_logs.json()
    assert [item["id"] for item in logs] == [str(log_newer.id), str(log_older.id)]
    assert logs[0]["snapshot_timestamp"] is None
    assert logs[0]["actor_role"] == "KITCHEN_HEAD"
    assert logs[1]["snapshot_timestamp"] is not None


# ---------------------------------------------------------------------------
# AC-2: Filters & Query Normalization
# ---------------------------------------------------------------------------


def test_logistics_and_audit_logs_filters_and_empty_query_normalization(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017
    t_a_transit = _insert_transfer_ticket(
        isolated_db_session,
        target_branch_id="CBG-A",
        status="IN_TRANSIT",
        created_at=now - timedelta(minutes=3),
    )
    t_a_received = _insert_transfer_ticket(
        isolated_db_session,
        target_branch_id="CBG-A",
        status="RECEIVED",
        created_at=now - timedelta(minutes=2),
        received_at=now - timedelta(minutes=2),
    )
    t_c_transit = _insert_transfer_ticket(
        isolated_db_session,
        target_branch_id="CBG-C",
        status="IN_TRANSIT",
        created_at=now - timedelta(minutes=1),
    )

    po_a = _insert_purchase_order(isolated_db_session, target_branch_id="CBG-A")
    _insert_purchase_order(isolated_db_session, target_branch_id="CBG-C")

    log_mgr = _insert_audit_log(
        isolated_db_session,
        event_type="HITL_APPROVED",
        actor_role="MANAGER",
        summary="Approval manajer.",
        created_at=now - timedelta(minutes=3),
    )
    log_kh = _insert_audit_log(
        isolated_db_session,
        event_type="TRANSFER_RECEIVED",
        actor_role="KITCHEN_HEAD",
        summary="Konfirmasi dapur.",
        created_at=now - timedelta(minutes=2),
    )
    log_sys = _insert_audit_log(
        isolated_db_session,
        event_type="PO_DUPLICATE_PREVENTED",
        actor_role="SYSTEM",
        summary="Duplikat dicegah.",
        created_at=now - timedelta(minutes=1),
    )

    # Filter transfer by target_branch_id & status
    res_t_branch = api_client.get("/api/logistics/transfers?target_branch_id=CBG-A")
    assert res_t_branch.status_code == 200
    assert {item["ticket_id"] for item in res_t_branch.json()} == {
        str(t_a_transit.ticket_id),
        str(t_a_received.ticket_id),
    }

    res_t_combo = api_client.get(
        "/api/logistics/transfers?target_branch_id=CBG-A&status=IN_TRANSIT"
    )
    assert res_t_combo.status_code == 200
    assert [item["ticket_id"] for item in res_t_combo.json()] == [str(t_a_transit.ticket_id)]

    # Empty status normalized -> returns all 3
    res_t_empty = api_client.get("/api/logistics/transfers?status=&target_branch_id=")
    assert res_t_empty.status_code == 200
    assert {item["ticket_id"] for item in res_t_empty.json()} == {
        str(t_a_transit.ticket_id),
        str(t_a_received.ticket_id),
        str(t_c_transit.ticket_id),
    }

    # Invalid status enum -> 422 VALIDATION_ERROR
    res_t_bad = api_client.get("/api/logistics/transfers?status=CANCELLED")
    assert res_t_bad.status_code == 422
    assert res_t_bad.json()["code"] == "VALIDATION_ERROR"

    # Filter PO by target_branch_id
    res_po_branch = api_client.get("/api/logistics/purchase-orders?target_branch_id=CBG-A")
    assert res_po_branch.status_code == 200
    assert [item["po_id"] for item in res_po_branch.json()] == [str(po_a.po_id)]

    # Filter Audit Logs by actor_role, event_type, empty query, limit, and invalid enum
    res_log_role = api_client.get("/api/audit-logs?actor_role=KITCHEN_HEAD")
    assert res_log_role.status_code == 200
    assert [item["id"] for item in res_log_role.json()] == [str(log_kh.id)]

    res_log_event = api_client.get("/api/audit-logs?event_type=PO_DUPLICATE_PREVENTED")
    assert res_log_event.status_code == 200
    assert [item["id"] for item in res_log_event.json()] == [str(log_sys.id)]

    res_log_empty = api_client.get("/api/audit-logs?actor_role=&event_type=")
    assert res_log_empty.status_code == 200
    assert [item["id"] for item in res_log_empty.json()] == [
        str(log_sys.id),
        str(log_kh.id),
        str(log_mgr.id),
    ]

    res_log_limit = api_client.get("/api/audit-logs?limit=2")
    assert res_log_limit.status_code == 200
    assert [item["id"] for item in res_log_limit.json()] == [str(log_sys.id), str(log_kh.id)]

    res_log_bad_role = api_client.get("/api/audit-logs?actor_role=SUPERADMIN")
    assert res_log_bad_role.status_code == 422
    assert res_log_bad_role.json()["code"] == "VALIDATION_ERROR"


# ---------------------------------------------------------------------------
# AC-3: Happy Path Atomic Confirm IN_TRANSIT -> RECEIVED + FEFO Batch + AuditLog
# ---------------------------------------------------------------------------


def test_confirm_transfer_in_transit_to_received_creates_fefo_batch_and_audit_log(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    donor_batch = isolated_db_session.get(Batch, "BATCH-B-SLM-01")
    assert donor_batch is not None
    expected_expiry = _ensure_utc(donor_batch.expires_at)

    ticket_with_body = _insert_transfer_ticket(
        isolated_db_session,
        source_branch_id="CBG-B",
        target_branch_id="CBG-A",
        locked_batch_id="BATCH-B-SLM-01",
        ingredient_id="BHM-SALMON",
        qty=Decimal("6.25"),
    )

    # 1) Konfirmasi dengan body branch_id cocok
    res = api_client.post(
        f"/api/logistics/transfers/{ticket_with_body.ticket_id}/confirm",
        headers=demo_headers,
        json={"branch_id": "CBG-A"},
    )
    assert res.status_code == 200, res.text
    body = res.json()

    expected_batch_id = f"TRF-CBG-A-{ticket_with_body.ticket_id.hex[:8].upper()}"
    assert len(expected_batch_id) <= 64

    assert body["ticket"]["ticket_id"] == str(ticket_with_body.ticket_id)
    assert body["ticket"]["status"] == "RECEIVED"
    assert body["ticket"]["received_at"] is not None
    assert body["ticket"]["target_branch_name"] == "Dapur Pusat Kemang"

    assert body["created_batch"]["batch_id"] == expected_batch_id
    assert body["created_batch"]["branch_id"] == "CBG-A"
    assert body["created_batch"]["ingredient_id"] == "BHM-SALMON"
    assert body["created_batch"]["remaining_qty"] == 6.25
    assert abs(
        (_parse_iso_utc(body["created_batch"]["expires_at"]) - expected_expiry).total_seconds()
    ) < 1.0
    assert isinstance(body["message"], str) and body["message"].strip()

    # Pastikan batch baru benar-benar muncul di GET /api/batches?branch_id=CBG-A dengan expires_at sama
    batches_res = api_client.get("/api/batches?branch_id=CBG-A&ingredient_id=BHM-SALMON")
    assert batches_res.status_code == 200
    batch_ids = {item["batch_id"]: item for item in batches_res.json()}
    assert expected_batch_id in batch_ids
    assert batch_ids[expected_batch_id]["remaining_qty"] == 6.25
    assert abs(
        (_parse_iso_utc(batch_ids[expected_batch_id]["expires_at"]) - expected_expiry).total_seconds()
    ) < 1.0

    # Verifikasi AuditLog KITCHEN_HEAD + 9 kunci metadata_json
    isolated_db_session.expire_all()
    audits = list(isolated_db_session.scalars(select(AuditLog)).all())
    assert len(audits) == 1
    audit = audits[0]
    assert audit.id == uuid.UUID(body["audit_log_id"])
    assert audit.event_type == "TRANSFER_RECEIVED"
    assert audit.actor_role == "KITCHEN_HEAD"
    assert audit.manual_override is False
    assert isinstance(audit.metadata_json, dict)
    assert set(audit.metadata_json.keys()) == {
        "ticket_id",
        "source_branch_id",
        "target_branch_id",
        "locked_batch_id",
        "created_batch_id",
        "ingredient_id",
        "qty",
        "expires_at",
        "received_at",
    }
    assert audit.metadata_json["created_batch_id"] == expected_batch_id
    assert audit.metadata_json["qty"] == 6.25

    # 2) Konfirmasi tanpa request body juga harus sah
    ticket_no_body = _insert_transfer_ticket(
        isolated_db_session,
        source_branch_id="CBG-B",
        target_branch_id="CBG-C",
        locked_batch_id="BATCH-B-AYM-01",
        ingredient_id="BHM-AYAM",
        qty=Decimal("4.00"),
    )
    res_no_body = api_client.post(
        f"/api/logistics/transfers/{ticket_no_body.ticket_id}/confirm",
        headers=demo_headers,
    )
    assert res_no_body.status_code == 200, res_no_body.text
    assert res_no_body.json()["ticket"]["status"] == "RECEIVED"
    assert res_no_body.json()["created_batch"]["batch_id"] == (
        f"TRF-CBG-C-{ticket_no_body.ticket_id.hex[:8].upper()}"
    )


# ---------------------------------------------------------------------------
# AC-4 & OWASP: Error Guards (401, 404, 409, 422, & 503 Rollback)
# ---------------------------------------------------------------------------


def test_confirm_transfer_error_paths_401_404_and_409_guards(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    ticket = _insert_transfer_ticket(
        isolated_db_session,
        source_branch_id="CBG-B",
        target_branch_id="CBG-A",
        locked_batch_id="BATCH-B-SLM-01",
        qty=Decimal("3.00"),
    )
    initial_batch_count = _count_rows(isolated_db_session, Batch)

    # 1) Tanpa X-Demo-Session -> 401 DEMO_SESSION_REQUIRED
    res_401 = api_client.post(f"/api/logistics/transfers/{ticket.ticket_id}/confirm")
    assert res_401.status_code == 401
    assert res_401.json()["code"] == "DEMO_SESSION_REQUIRED"

    # 2) ticket_id tidak ditemukan -> 404 TRANSFER_TICKET_NOT_FOUND; bukan UUID -> 422
    res_404 = api_client.post(
        f"/api/logistics/transfers/{uuid.uuid4()}/confirm",
        headers=demo_headers,
    )
    assert res_404.status_code == 404
    assert res_404.json()["code"] == "TRANSFER_TICKET_NOT_FOUND"

    res_422 = api_client.post(
        "/api/logistics/transfers/bukan-uuid/confirm",
        headers=demo_headers,
    )
    assert res_422.status_code == 422
    assert res_422.json()["code"] == "VALIDATION_ERROR"

    # 3) branch_id berbeda dari target_branch_id -> 409 TRANSFER_BRANCH_MISMATCH
    res_mismatch = api_client.post(
        f"/api/logistics/transfers/{ticket.ticket_id}/confirm",
        headers=demo_headers,
        json={"branch_id": "CBG-C"},
    )
    assert res_mismatch.status_code == 409
    assert res_mismatch.json()["code"] == "TRANSFER_BRANCH_MISMATCH"

    isolated_db_session.expire_all()
    assert _count_rows(isolated_db_session, Batch) == initial_batch_count
    assert _count_rows(isolated_db_session, AuditLog) == 0

    # 4) Konfirmasi pertama berhasil -> konfirmasi ulang ditolak 409 TRANSFER_ALREADY_RECEIVED
    ok = api_client.post(
        f"/api/logistics/transfers/{ticket.ticket_id}/confirm",
        headers=demo_headers,
    )
    assert ok.status_code == 200
    assert _count_rows(isolated_db_session, Batch) == initial_batch_count + 1
    assert _count_rows(isolated_db_session, AuditLog) == 1

    double_confirm = api_client.post(
        f"/api/logistics/transfers/{ticket.ticket_id}/confirm",
        headers=demo_headers,
    )
    assert double_confirm.status_code == 409
    assert double_confirm.json()["code"] == "TRANSFER_ALREADY_RECEIVED"

    isolated_db_session.expire_all()
    assert _count_rows(isolated_db_session, Batch) == initial_batch_count + 1
    assert _count_rows(isolated_db_session, AuditLog) == 1

    # 5) Donor batch sudah kedaluwarsa (expires_at <= now) -> 409 BATCH_ALREADY_EXPIRED
    now = datetime.now(timezone.utc)  # noqa: UP017
    expired_donor = Batch(
        batch_id="BATCH-B-EXP-01",
        branch_id="CBG-B",
        ingredient_id="BHM-SALMON",
        remaining_qty=Decimal("2.00"),
        received_at=now - timedelta(hours=60),
        expires_at=now - timedelta(minutes=5),
    )
    isolated_db_session.add(expired_donor)
    isolated_db_session.commit()

    expired_ticket = _insert_transfer_ticket(
        isolated_db_session,
        source_branch_id="CBG-B",
        target_branch_id="CBG-A",
        locked_batch_id="BATCH-B-EXP-01",
        qty=Decimal("2.00"),
    )
    res_expired = api_client.post(
        f"/api/logistics/transfers/{expired_ticket.ticket_id}/confirm",
        headers=demo_headers,
    )
    assert res_expired.status_code == 409, res_expired.text
    assert res_expired.json()["code"] == "BATCH_ALREADY_EXPIRED"

    isolated_db_session.expire_all()
    refreshed_expired_ticket = isolated_db_session.get(TransferTicket, expired_ticket.ticket_id)
    assert refreshed_expired_ticket is not None and refreshed_expired_ticket.status == "IN_TRANSIT"
    assert _count_rows(isolated_db_session, Batch) == initial_batch_count + 2  # +1 ok +1 expired_donor
    assert _count_rows(isolated_db_session, AuditLog) == 1


def test_logistics_and_audit_endpoints_sanitize_503_database_errors(
    demo_headers: dict[str, str],
) -> None:
    stub = FailingRollbackSessionStub()

    def _override_failing_db() -> Generator[FailingRollbackSessionStub, None, None]:
        yield stub

    app.dependency_overrides[get_db] = _override_failing_db
    try:
        with TestClient(app) as failing_client:
            for method, path in (
                ("GET", "/api/logistics/transfers"),
                ("GET", "/api/logistics/purchase-orders"),
                ("GET", "/api/audit-logs"),
                ("POST", f"/api/logistics/transfers/{uuid.uuid4()}/confirm"),
            ):
                res = failing_client.request(method, path, headers=demo_headers)
                assert res.status_code == 503, f"{method} {path}: {res.text}"
                assert res.json()["code"] == "DATABASE_UNAVAILABLE"
                assert "secret_password_123" not in res.text
    finally:
        app.dependency_overrides.clear()

    assert stub.rolled_back is True
