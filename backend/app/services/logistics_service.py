"""Linear service functions for Logistics Transfers, PO List, & Audit Logs (Issue #21 / E2-S4a).

Keputusan arsitektur terkunci (/design-review #21 & CS50 Pedagogy Review):
- Isu 1: `build_received_batch_id()` deterministik `TRF-{branch[:36]}-{hex8}` (<= 49 <= 64 char),
  Conditional Atomic UPDATE (`IN_TRANSIT -> RECEIVED`) + cek `donor_batch.expires_at > now`
  sebelum insert `Batch` baru agar constraint `ck_batches_expiry_after_received` selalu aman.
- Isu 2: Server-enriched read models memakai pola Batch Lookup (`IN (...)` maks 3 kueri, 0 N+1)
  selaras `hitl_service._enrich_drafts()`, mengutamakan `IN_TRANSIT` teratas di `/transfers`.
- Isu 3: Normalisasi filter kosong & guard `_optional_utc()` mencegah `AttributeError` pada
  kolom tanggal nullable (`received_at`, `snapshot_timestamp`, `donor.expires_at`).
- Isu 4: Mengembalikan `TransferConfirmResponse` kaya + 1 `AuditLog` (`KITCHEN_HEAD`, 9 kunci).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP

from sqlalchemy import case, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.dependencies import ApiError
from backend.app.models import (
    AuditLog,
    Batch,
    Branch,
    Ingredient,
    PurchaseOrder,
    Supplier,
    TransferTicket,
)
from backend.app.schemas import (
    AuditActorRole,
    AuditLogResponse,
    InventoryBatchResponse,
    PurchaseOrderListItem,
    TransferConfirmResponse,
    TransferTicketResponse,
    TransferTicketStatus,
)
from backend.app.services.execution_service import TRANSFER_STATUS_IN_TRANSIT
from backend.app.services.inventory_service import (
    TWO_DECIMAL_PLACES,
    classify_expiry_badge,
    compute_hours_to_expiry,
    ensure_utc,
)

TRANSFER_STATUS_RECEIVED = "RECEIVED"
TRANSFER_RECEIVED_EVENT_TYPE = "TRANSFER_RECEIVED"
KITCHEN_HEAD_ACTOR_ROLE = "KITCHEN_HEAD"
MAX_TRANSFER_BRANCH_PREFIX_LEN = 36


def _clean_optional_filter(value: str | None) -> str | None:
    """Trim optional string query/body parameters and normalize blank values to None."""
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned if cleaned else None


def _optional_utc(dt: datetime | None) -> datetime | None:
    """Normalize nullable datetimes to UTC without raising AttributeError on None."""
    return ensure_utc(dt) if dt is not None else None


def build_received_batch_id(target_branch_id: str, ticket_id: uuid.UUID) -> str:
    """Build deterministic target batch_id strictly within PostgreSQL String(64) limit."""
    branch_prefix = target_branch_id.strip()[:MAX_TRANSFER_BRANCH_PREFIX_LEN]
    return f"TRF-{branch_prefix}-{ticket_id.hex[:8].upper()}"


def _enrich_transfer_tickets(
    db: Session,
    tickets: list[TransferTicket],
) -> list[TransferTicketResponse]:
    """Enrich TransferTicket rows with branch, ingredient, and donor batch expiry (0 N+1)."""
    if not tickets:
        return []

    branch_ids = {t.source_branch_id for t in tickets} | {t.target_branch_id for t in tickets}
    ingredient_ids = {t.ingredient_id for t in tickets}
    batch_ids = {t.locked_batch_id for t in tickets}

    branch_names = {
        row.id: row.name
        for row in db.execute(
            select(Branch.id, Branch.name).where(Branch.id.in_(branch_ids))
        ).all()
    }
    ingredient_info = {
        row.id: (row.name, row.unit)
        for row in db.execute(
            select(Ingredient.id, Ingredient.name, Ingredient.unit).where(
                Ingredient.id.in_(ingredient_ids)
            )
        ).all()
    }
    donor_batches = {
        row.batch_id: row
        for row in db.scalars(
            select(Batch).where(Batch.batch_id.in_(batch_ids))
        ).all()
    }

    now = datetime.now(timezone.utc)  # noqa: UP017
    enriched: list[TransferTicketResponse] = []
    for ticket in tickets:
        ingredient_name, ingredient_unit = ingredient_info.get(
            ticket.ingredient_id,
            (ticket.ingredient_id, ""),
        )
        donor = donor_batches.get(ticket.locked_batch_id)
        expires_at = _optional_utc(donor.expires_at if donor is not None else None)
        hours_left = (
            compute_hours_to_expiry(expires_at, now)
            if expires_at is not None
            else None
        )
        expiry_badge = (
            classify_expiry_badge(hours_left)
            if hours_left is not None
            else None
        )

        enriched.append(
            TransferTicketResponse(
                ticket_id=ticket.ticket_id,
                source_branch_id=ticket.source_branch_id,
                source_branch_name=branch_names.get(
                    ticket.source_branch_id, ticket.source_branch_id
                ),
                target_branch_id=ticket.target_branch_id,
                target_branch_name=branch_names.get(
                    ticket.target_branch_id, ticket.target_branch_id
                ),
                locked_batch_id=ticket.locked_batch_id,
                ingredient_id=ticket.ingredient_id,
                ingredient_name=ingredient_name,
                ingredient_unit=ingredient_unit,
                qty=ticket.qty,
                status=ticket.status,  # type: ignore[arg-type]
                expires_at=expires_at,
                hours_to_expiry=hours_left,
                expiry_badge=expiry_badge,
                created_at=ensure_utc(ticket.created_at),
                received_at=_optional_utc(ticket.received_at),
            )
        )
    return enriched


def _enrich_purchase_orders(
    db: Session,
    orders: list[PurchaseOrder],
) -> list[PurchaseOrderListItem]:
    """Enrich PurchaseOrder rows with supplier, branch, and ingredient display names (0 N+1)."""
    if not orders:
        return []

    supplier_ids = {po.supplier_id for po in orders}
    branch_ids = {po.target_branch_id for po in orders}
    ingredient_ids = {po.ingredient_id for po in orders}

    supplier_names = {
        row.id: row.name
        for row in db.execute(
            select(Supplier.id, Supplier.name).where(Supplier.id.in_(supplier_ids))
        ).all()
    }
    branch_names = {
        row.id: row.name
        for row in db.execute(
            select(Branch.id, Branch.name).where(Branch.id.in_(branch_ids))
        ).all()
    }
    ingredient_info = {
        row.id: (row.name, row.unit)
        for row in db.execute(
            select(Ingredient.id, Ingredient.name, Ingredient.unit).where(
                Ingredient.id.in_(ingredient_ids)
            )
        ).all()
    }

    enriched: list[PurchaseOrderListItem] = []
    for po in orders:
        ingredient_name, ingredient_unit = ingredient_info.get(
            po.ingredient_id,
            (po.ingredient_id, ""),
        )
        enriched.append(
            PurchaseOrderListItem(
                po_id=po.po_id,
                supplier_id=po.supplier_id,
                supplier_name=supplier_names.get(po.supplier_id, po.supplier_id),
                target_branch_id=po.target_branch_id,
                target_branch_name=branch_names.get(
                    po.target_branch_id, po.target_branch_id
                ),
                ingredient_id=po.ingredient_id,
                ingredient_name=ingredient_name,
                ingredient_unit=ingredient_unit,
                qty=po.qty,
                total_cost_idr=po.total_cost_idr,
                idempotency_key=po.idempotency_key,
                duplicate_prevented=po.duplicate_prevented,
                status=po.status,
                created_at=ensure_utc(po.created_at),
            )
        )
    return enriched


# ---------------------------------------------------------------------------
# Public Read-Only List Endpoints (FR-02, FR-11, FR-12, RULE-02)
# ---------------------------------------------------------------------------


def list_transfer_tickets(
    db: Session,
    target_branch_id: str | None = None,
    status_filter: TransferTicketStatus | None = None,
) -> list[TransferTicketResponse]:
    """List FEFO transfer tickets with IN_TRANSIT prioritized on top, then newest-first."""
    status_priority = case(
        (TransferTicket.status == TRANSFER_STATUS_IN_TRANSIT, 0),
        else_=1,
    )
    stmt = select(TransferTicket).order_by(
        status_priority,
        TransferTicket.created_at.desc(),
        TransferTicket.ticket_id.desc(),
    )
    cleaned_branch = _clean_optional_filter(target_branch_id)
    if cleaned_branch is not None:
        stmt = stmt.where(TransferTicket.target_branch_id == cleaned_branch)
    if status_filter is not None:
        stmt = stmt.where(TransferTicket.status == status_filter)

    try:
        tickets = list(db.scalars(stmt).all())
        return _enrich_transfer_tickets(db, tickets)
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Daftar tiket transfer logistik sementara tidak dapat dimuat dari database.",
        ) from exc


def list_purchase_orders(
    db: Session,
    target_branch_id: str | None = None,
) -> list[PurchaseOrderListItem]:
    """List Purchase Orders ordered newest-first with optional target_branch_id filter."""
    stmt = select(PurchaseOrder).order_by(
        PurchaseOrder.created_at.desc(),
        PurchaseOrder.po_id.desc(),
    )
    cleaned_branch = _clean_optional_filter(target_branch_id)
    if cleaned_branch is not None:
        stmt = stmt.where(PurchaseOrder.target_branch_id == cleaned_branch)

    try:
        orders = list(db.scalars(stmt).all())
        return _enrich_purchase_orders(db, orders)
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Daftar Purchase Order sementara tidak dapat dimuat dari database.",
        ) from exc


def list_audit_logs(
    db: Session,
    actor_role: AuditActorRole | None = None,
    event_type: str | None = None,
    limit: int = 100,
) -> list[AuditLogResponse]:
    """List append-only Audit Logs ordered newest-first with optional filters."""
    stmt = select(AuditLog).order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
    if actor_role is not None:
        stmt = stmt.where(AuditLog.actor_role == actor_role)
    cleaned_event = _clean_optional_filter(event_type)
    if cleaned_event is not None:
        stmt = stmt.where(AuditLog.event_type == cleaned_event)
    stmt = stmt.limit(limit)

    try:
        logs = list(db.scalars(stmt).all())
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Jejak audit sementara tidak dapat dimuat dari database.",
        ) from exc

    return [
        AuditLogResponse(
            id=log.id,
            event_type=log.event_type,
            actor_role=log.actor_role,  # type: ignore[arg-type]
            summary=log.summary,
            snapshot_timestamp=_optional_utc(log.snapshot_timestamp),
            idempotency_key=log.idempotency_key,
            manual_override=log.manual_override,
            reject_reason=log.reject_reason,
            metadata_json=log.metadata_json,
            created_at=ensure_utc(log.created_at),
        )
        for log in logs
    ]


# ---------------------------------------------------------------------------
# Kitchen Head Atomic Confirmation: IN_TRANSIT -> RECEIVED (FR-11, UJ-3)
# ---------------------------------------------------------------------------


def confirm_transfer_ticket(
    db: Session,
    ticket_id: uuid.UUID,
    branch_id: str | None = None,
) -> TransferConfirmResponse:
    """Atomically confirm IN_TRANSIT transfer, create target FEFO Batch, and log AuditLog."""
    try:
        ticket = db.get(TransferTicket, ticket_id)
        if ticket is None:
            raise ApiError(
                status_code=404,
                code="TRANSFER_TICKET_NOT_FOUND",
                message=f"Tiket transfer '{ticket_id}' tidak ditemukan.",
            )

        current_status = ticket.status
        if current_status != TRANSFER_STATUS_IN_TRANSIT:
            raise ApiError(
                status_code=409,
                code="TRANSFER_ALREADY_RECEIVED",
                message=(
                    f"Tiket transfer '{ticket_id}' sudah berstatus '{current_status}' "
                    "dan tidak dapat dikonfirmasi ulang."
                ),
                detail={
                    "ticket_id": str(ticket_id),
                    "current_status": current_status,
                },
            )

        requested_branch = _clean_optional_filter(branch_id)
        if requested_branch is not None and requested_branch != ticket.target_branch_id:
            raise ApiError(
                status_code=409,
                code="TRANSFER_BRANCH_MISMATCH",
                message=(
                    f"Tiket transfer '{ticket_id}' ditujukan untuk cabang "
                    f"'{ticket.target_branch_id}', bukan '{requested_branch}'."
                ),
                detail={
                    "ticket_id": str(ticket_id),
                    "expected_branch_id": ticket.target_branch_id,
                    "requested_branch_id": requested_branch,
                },
            )

        donor_batch = db.get(Batch, ticket.locked_batch_id)
        if donor_batch is None:
            raise ApiError(
                status_code=409,
                code="DONOR_BATCH_NOT_FOUND",
                message=(
                    f"Batch donor '{ticket.locked_batch_id}' untuk tiket '{ticket_id}' "
                    "tidak ditemukan."
                ),
            )

        now = datetime.now(timezone.utc)  # noqa: UP017
        donor_expires_at = ensure_utc(donor_batch.expires_at)
        if donor_expires_at <= now:
            raise ApiError(
                status_code=409,
                code="BATCH_ALREADY_EXPIRED",
                message=(
                    f"Batch FEFO '{ticket.locked_batch_id}' sudah melewati waktu kedaluwarsa "
                    "sehingga penerimaan ditolak demi keamanan bahan baku."
                ),
                detail={
                    "ticket_id": str(ticket_id),
                    "locked_batch_id": ticket.locked_batch_id,
                    "expires_at": donor_expires_at.isoformat(),
                },
            )

        update_res = db.execute(
            update(TransferTicket)
            .where(
                TransferTicket.ticket_id == ticket_id,
                TransferTicket.status == TRANSFER_STATUS_IN_TRANSIT,
            )
            .values(
                status=TRANSFER_STATUS_RECEIVED,
                received_at=now,
            )
            .execution_options(synchronize_session=False)
        )
        if (update_res.rowcount or 0) != 1:
            raise ApiError(
                status_code=409,
                code="TRANSFER_ALREADY_RECEIVED",
                message=(
                    f"Tiket transfer '{ticket_id}' baru saja dikonfirmasi oleh permintaan lain."
                ),
                detail={
                    "ticket_id": str(ticket_id),
                    "current_status": "ALREADY_RECEIVED",
                },
            )

        db.refresh(ticket)

        new_batch_id = build_received_batch_id(ticket.target_branch_id, ticket.ticket_id)
        received_qty = ticket.qty.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)
        new_batch = Batch(
            batch_id=new_batch_id,
            branch_id=ticket.target_branch_id,
            ingredient_id=ticket.ingredient_id,
            remaining_qty=received_qty,
            received_at=now,
            expires_at=donor_expires_at,
        )
        db.add(new_batch)
        db.flush()

        enriched_ticket = _enrich_transfer_tickets(db, [ticket])[0]
        hours_left = compute_hours_to_expiry(donor_expires_at, now)
        created_batch_dto = InventoryBatchResponse(
            batch_id=new_batch_id,
            branch_id=ticket.target_branch_id,
            branch_name=enriched_ticket.target_branch_name,
            ingredient_id=ticket.ingredient_id,
            ingredient_name=enriched_ticket.ingredient_name,
            remaining_qty=received_qty,
            unit=enriched_ticket.ingredient_unit,
            received_at=now,
            expires_at=donor_expires_at,
            hours_to_expiry=hours_left,
            status_badge=classify_expiry_badge(hours_left),
        )

        audit_log = AuditLog(
            event_type=TRANSFER_RECEIVED_EVENT_TYPE,
            actor_role=KITCHEN_HEAD_ACTOR_ROLE,
            summary=(
                f"Kepala Dapur {enriched_ticket.target_branch_name} mengonfirmasi penerimaan "
                f"{float(received_qty):.2f} {enriched_ticket.ingredient_unit} "
                f"{enriched_ticket.ingredient_name} dari {enriched_ticket.source_branch_name} "
                f"(batch donor {ticket.locked_batch_id} -> batch baru {new_batch_id})."
            ),
            snapshot_timestamp=None,
            idempotency_key=None,
            manual_override=False,
            reject_reason=None,
            metadata_json={
                "ticket_id": str(ticket.ticket_id),
                "source_branch_id": ticket.source_branch_id,
                "target_branch_id": ticket.target_branch_id,
                "locked_batch_id": ticket.locked_batch_id,
                "created_batch_id": new_batch_id,
                "ingredient_id": ticket.ingredient_id,
                "qty": float(received_qty),
                "expires_at": donor_expires_at.isoformat(),
                "received_at": now.isoformat(),
            },
        )
        db.add(audit_log)
        db.flush()
        audit_log_id = audit_log.id

        db.commit()
    except ApiError:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal mengonfirmasi penerimaan transfer logistik di database.",
        ) from exc

    return TransferConfirmResponse(
        ticket=enriched_ticket,
        created_batch=created_batch_dto,
        audit_log_id=audit_log_id,
        message=(
            f"Barang diterima di {enriched_ticket.target_branch_name}: batch FEFO baru "
            f"'{new_batch_id}' ({float(received_qty):.2f} {enriched_ticket.ingredient_unit}) "
            "telah ditambahkan ke inventaris cabang."
        ),
    )
