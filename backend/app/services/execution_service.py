"""Linear service functions for Downstream HITL Execution & Idempotent Mock PO Webhook (E2-S2).

Keputusan arsitektur terkunci (/design-review #13 & CS50 Pedagogy Review):
- Isu 1: Conditional Atomic UPDATE pada `batches` (`synchronize_session=False`) agar pemotongan
  stok donor (`1A`) konsisten lintas SQLite uji & Neon PostgreSQL tanpa `SELECT ... FOR UPDATE`.
- Isu 2: Pre-Lookup + savepoint `with db.begin_nested():` pada `UNIQUE(idempotency_key)` agar
  tabrakan paralel pulih otomatis menjadi idempotent replay `200 OK` atau `409 MISMATCH`.
- Isu 3: Guard defensif kolom nullable draf (`409 INVALID_HITL_DRAFT_STATE`), cek kecocokan
  `Supplier.ingredient_id` (`409 SUPPLIER_INGREDIENT_MISMATCH`), & harga katalog fallback via
  `compute_effective_unit_price()`.
- Isu 4: Satu kontrak seragam `dispatch_mock_supplier_po(..., commit=...)` untuk `/approve` dan
  `POST /api/mock-suppliers/webhook/po` dengan 1 titik `db.commit()` bersih.
"""

from __future__ import annotations

import uuid
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.dependencies import ApiError
from backend.app.models import (
    AuditLog,
    Batch,
    Branch,
    HitlQueue,
    Ingredient,
    PurchaseOrder,
    Supplier,
    TransferTicket,
)
from backend.app.schemas import MockSupplierPoRequest, PurchaseOrderResponse
from backend.app.services.inventory_service import (
    TWO_DECIMAL_PLACES,
    compute_effective_unit_price,
    ensure_utc,
)

TRANSFER_STATUS_IN_TRANSIT = "IN_TRANSIT"
PO_STATUS_SENT = "SENT_TO_MOCK_WEBHOOK"
PO_DUPLICATE_EVENT_TYPE = "PO_DUPLICATE_PREVENTED"
SYSTEM_ACTOR_ROLE = "SYSTEM"
ZERO_DECIMAL = Decimal("0.00")


def derive_po_idempotency_key(
    draft_id: uuid.UUID,
    override_key: uuid.UUID | None = None,
) -> uuid.UUID:
    """Return explicit client UUID if supplied, else deterministic UUID v5 per draft."""
    if override_key is not None:
        return override_key
    return uuid.uuid5(uuid.NAMESPACE_URL, f"derwigo:po:{draft_id}")


def validate_draft_execution_fields(draft: HitlQueue) -> None:
    """Fail-fast guard ensuring nullable FK fields exist whenever transfer/PO qty > 0."""
    if draft.proposed_transfer_qty > ZERO_DECIMAL and (
        draft.source_branch_id is None or draft.locked_batch_id is None
    ):
        raise ApiError(
            status_code=409,
            code="INVALID_HITL_DRAFT_STATE",
            message=(
                f"Draf HITL '{draft.draft_id}' memiliki rencana transfer "
                f"({draft.proposed_transfer_qty}) tetapi source_branch_id atau "
                "locked_batch_id kosong."
            ),
            detail={"draft_id": str(draft.draft_id)},
        )

    if draft.proposed_po_qty > ZERO_DECIMAL and draft.proposed_supplier_id is None:
        raise ApiError(
            status_code=409,
            code="INVALID_HITL_DRAFT_STATE",
            message=(
                f"Draf HITL '{draft.draft_id}' memiliki rencana PO "
                f"({draft.proposed_po_qty}) tetapi proposed_supplier_id kosong."
            ),
            detail={"draft_id": str(draft.draft_id)},
        )


def issue_transfer_ticket_for_draft(db: Session, draft: HitlQueue) -> TransferTicket:
    """Atomically deduct donor FEFO batch stock (`1A`) and stage an IN_TRANSIT TransferTicket."""
    if draft.source_branch_id is None or draft.locked_batch_id is None:
        raise ApiError(
            status_code=409,
            code="INVALID_HITL_DRAFT_STATE",
            message=(
                f"Draf HITL '{draft.draft_id}' tidak memiliki cabang pengirim atau "
                "batch FEFO terkunci untuk diterbitkan menjadi tiket transfer."
            ),
            detail={"draft_id": str(draft.draft_id)},
        )

    transfer_qty = draft.proposed_transfer_qty.quantize(
        TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP
    )
    update_result = db.execute(
        update(Batch)
        .where(
            Batch.batch_id == draft.locked_batch_id,
            Batch.branch_id == draft.source_branch_id,
            Batch.ingredient_id == draft.ingredient_id,
            Batch.remaining_qty >= transfer_qty,
        )
        .values(remaining_qty=Batch.remaining_qty - transfer_qty)
        .execution_options(synchronize_session=False)
    )
    if (update_result.rowcount or 0) != 1:
        batch = db.get(Batch, draft.locked_batch_id)
        if batch is None:
            reason = (
                f"Batch FEFO donor '{draft.locked_batch_id}' tidak ditemukan di database."
            )
            available_qty: float | None = None
        elif (
            batch.branch_id != draft.source_branch_id
            or batch.ingredient_id != draft.ingredient_id
        ):
            reason = (
                f"Batch '{draft.locked_batch_id}' bukan milik cabang pengirim "
                f"'{draft.source_branch_id}' untuk bahan '{draft.ingredient_id}'."
            )
            available_qty = float(batch.remaining_qty)
        else:
            reason = (
                f"Stok batch donor '{draft.locked_batch_id}' tidak mencukupi "
                f"(tersisa {batch.remaining_qty}, dibutuhkan {transfer_qty})."
            )
            available_qty = float(batch.remaining_qty)

        raise ApiError(
            status_code=409,
            code="INSUFFICIENT_DONOR_BATCH_STOCK",
            message=reason,
            detail={
                "draft_id": str(draft.draft_id),
                "locked_batch_id": draft.locked_batch_id,
                "source_branch_id": draft.source_branch_id,
                "ingredient_id": draft.ingredient_id,
                "requested_qty": float(transfer_qty),
                "available_qty": available_qty,
            },
        )

    ticket = TransferTicket(
        source_branch_id=draft.source_branch_id,
        target_branch_id=draft.target_branch_id,
        locked_batch_id=draft.locked_batch_id,
        ingredient_id=draft.ingredient_id,
        qty=transfer_qty,
        status=TRANSFER_STATUS_IN_TRANSIT,
    )
    db.add(ticket)
    db.flush()
    return ticket


def _assert_po_fingerprint_matches(
    existing: PurchaseOrder,
    payload: MockSupplierPoRequest,
    normalized_qty: Decimal,
) -> None:
    """Enforce Strict Fingerprint Check (`3A`) across the 4 core PO fields."""
    existing_qty = existing.qty.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)
    matches = (
        existing.supplier_id == payload.supplier_id
        and existing.target_branch_id == payload.target_branch_id
        and existing.ingredient_id == payload.ingredient_id
        and existing_qty == normalized_qty
    )
    if not matches:
        raise ApiError(
            status_code=409,
            code="IDEMPOTENCY_KEY_PAYLOAD_MISMATCH",
            message=(
                f"Idempotency Key '{payload.idempotency_key}' sudah digunakan untuk "
                "pesanan PO dengan detail pemasok, cabang, bahan, atau kuantitas berbeda."
            ),
            detail={
                "idempotency_key": str(payload.idempotency_key),
                "existing_po_id": str(existing.po_id),
            },
        )


def _handle_duplicate_po(
    db: Session,
    existing: PurchaseOrder,
    payload: MockSupplierPoRequest,
    normalized_qty: Decimal,
) -> tuple[PurchaseOrder, bool]:
    """Validate fingerprint, mark duplicate_prevented, and flush 1 system AuditLog."""
    _assert_po_fingerprint_matches(existing, payload, normalized_qty)

    existing.duplicate_prevented = True
    audit = AuditLog(
        event_type=PO_DUPLICATE_EVENT_TYPE,
        actor_role=SYSTEM_ACTOR_ROLE,
        summary=(
            f"Pengiriman ulang PO dengan Idempotency Key {existing.idempotency_key} "
            f"dicegah; mengembalikan PO asli {existing.po_id} "
            f"({existing.supplier_id}, {float(existing.qty):.2f})."
        ),
        snapshot_timestamp=None,
        idempotency_key=existing.idempotency_key,
        manual_override=False,
        reject_reason=None,
        metadata_json={
            "po_id": str(existing.po_id),
            "idempotency_key": str(existing.idempotency_key),
            "supplier_id": existing.supplier_id,
            "target_branch_id": existing.target_branch_id,
            "ingredient_id": existing.ingredient_id,
            "qty": float(existing.qty),
            "total_cost_idr": float(existing.total_cost_idr),
            "duplicate_prevented": True,
        },
    )
    db.add(audit)
    db.flush()
    return existing, True


def _dispatch_mock_supplier_po_core(
    db: Session,
    payload: MockSupplierPoRequest,
) -> tuple[PurchaseOrder, bool]:
    """Core idempotent PO dispatch without committing (managed by caller or wrapper)."""
    normalized_qty = payload.qty.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)

    # Langkah A: Pre-Lookup by idempotency_key
    existing = db.scalar(
        select(PurchaseOrder).where(
            PurchaseOrder.idempotency_key == payload.idempotency_key
        )
    )
    if existing is not None:
        return _handle_duplicate_po(db, existing, payload, normalized_qty)

    # Langkah B: Validasi master (404) & kecocokan bahan pemasok khusus (409)
    supplier = db.get(Supplier, payload.supplier_id)
    if supplier is None:
        raise ApiError(
            status_code=404,
            code="SUPPLIER_NOT_FOUND",
            message=f"Pemasok '{payload.supplier_id}' tidak ditemukan.",
        )

    branch = db.get(Branch, payload.target_branch_id)
    if branch is None:
        raise ApiError(
            status_code=404,
            code="BRANCH_NOT_FOUND",
            message=f"Cabang tujuan '{payload.target_branch_id}' tidak ditemukan.",
        )

    ingredient = db.get(Ingredient, payload.ingredient_id)
    if ingredient is None:
        raise ApiError(
            status_code=404,
            code="INGREDIENT_NOT_FOUND",
            message=f"Bahan baku '{payload.ingredient_id}' tidak ditemukan.",
        )

    if supplier.ingredient_id is not None and supplier.ingredient_id != ingredient.id:
        raise ApiError(
            status_code=409,
            code="SUPPLIER_INGREDIENT_MISMATCH",
            message=(
                f"Pemasok '{supplier.name}' khusus menyediakan bahan "
                f"'{supplier.ingredient_id}', bukan '{ingredient.id}'."
            ),
            detail={
                "supplier_id": supplier.id,
                "supplier_ingredient_id": supplier.ingredient_id,
                "requested_ingredient_id": ingredient.id,
            },
        )

    # Langkah C: Quoted-Price Pass-Through + Server Fallback (Opsi 1)
    if payload.total_cost_idr is not None:
        total_cost = payload.total_cost_idr.quantize(
            TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP
        )
    else:
        effective_unit_price = (
            compute_effective_unit_price(supplier, ingredient) or ZERO_DECIMAL
        )
        total_cost = (effective_unit_price * normalized_qty).quantize(
            TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP
        )

    # Langkah D: Insert dilindungi Savepoint begin_nested() untuk tabrakan UNIQUE paralel
    po = PurchaseOrder(
        supplier_id=supplier.id,
        target_branch_id=branch.id,
        ingredient_id=ingredient.id,
        qty=normalized_qty,
        total_cost_idr=total_cost,
        idempotency_key=payload.idempotency_key,
        duplicate_prevented=False,
        status=PO_STATUS_SENT,
    )
    try:
        with db.begin_nested():
            db.add(po)
            db.flush()
    except IntegrityError:
        raced_existing = db.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.idempotency_key == payload.idempotency_key
            )
        )
        if raced_existing is None:
            raise
        return _handle_duplicate_po(db, raced_existing, payload, normalized_qty)

    return po, False


def dispatch_mock_supplier_po(
    db: Session,
    payload: MockSupplierPoRequest,
    *,
    commit: bool = True,
) -> tuple[PurchaseOrder, bool]:
    """Process an idempotent PO via Mock Supplier Webhook with single-point commit."""
    if not commit:
        return _dispatch_mock_supplier_po_core(db, payload)

    try:
        po, is_duplicate = _dispatch_mock_supplier_po_core(db, payload)
        db.commit()
        db.refresh(po)
        return po, is_duplicate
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
            message="Gagal memproses webhook PO pemasok di database. Silakan coba lagi.",
        ) from exc


def to_purchase_order_response(po: PurchaseOrder) -> PurchaseOrderResponse:
    """Serialize a PurchaseOrder ORM row into API response DTO."""
    return PurchaseOrderResponse(
        po_id=po.po_id,
        supplier_id=po.supplier_id,
        target_branch_id=po.target_branch_id,
        ingredient_id=po.ingredient_id,
        qty=po.qty,
        total_cost_idr=po.total_cost_idr,
        idempotency_key=po.idempotency_key,
        duplicate_prevented=po.duplicate_prevented,
        status=po.status,
        created_at=ensure_utc(po.created_at),
    )
