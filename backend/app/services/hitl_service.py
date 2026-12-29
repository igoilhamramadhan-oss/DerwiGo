"""Linear service functions for HITL Queue, Basic Approve + AuditLog, & Full Demo Reset (E1-S4a).

Keputusan arsitektur terkunci (/design-review #11 & CS50 Pedagogy Review):
- Isu 1: Conditional Atomic UPDATE pada approve_hitl_draft() mencegah double-approve
  lintas SQLite & PostgreSQL Neon; menangkap current_status sebelum db.rollback().
- Isu 2: Guard fail-fast 409 AGENT_RUN_IN_PROGRESS sebelum reset menyentuh DB.
- Isu 3: Server-enriched 5 nama master lewat maksimal 3 kueri batch IN (...) (0 N+1)
  + immutable snapshot forensik 13 kunci di AuditLog.metadata_json.
- Isu 4: seed.py tetap murni lapisan DB; execute_demo_reset() mengorkestrasi guard 409,
  sanitasi 503, clear_agent_runs() pasca-commit, dan menjaga _ACTIVE_SESSIONS utuh.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.agent import clear_agent_runs, has_active_agent_run
from backend.app.dependencies import ApiError
from backend.app.models import AuditLog, Branch, HitlQueue, Ingredient, Supplier
from backend.app.schemas import (
    DemoResetResponse,
    HitlApproveResponse,
    HitlDraftResponse,
    HitlStatus,
    MockSupplierPoRequest,
    ResetCounts,
)
from backend.app.seed import reset_simulation_data
from backend.app.services.execution_service import (
    ZERO_DECIMAL,
    derive_po_idempotency_key,
    dispatch_mock_supplier_po,
    issue_transfer_ticket_for_draft,
    validate_draft_execution_fields,
)
from backend.app.services.inventory_service import ensure_utc

APPROVED_EVENT_TYPE = "HITL_APPROVED"
MANAGER_ACTOR_ROLE = "MANAGER"


def _enrich_drafts(db: Session, drafts: list[HitlQueue]) -> list[HitlDraftResponse]:
    """Enrich HitlQueue rows with 5 master display names in at most 3 IN queries (zero N+1)."""
    if not drafts:
        return []

    branch_ids = {draft.target_branch_id for draft in drafts}
    branch_ids.update(
        draft.source_branch_id for draft in drafts if draft.source_branch_id is not None
    )
    ingredient_ids = {draft.ingredient_id for draft in drafts}
    supplier_ids = {
        draft.proposed_supplier_id
        for draft in drafts
        if draft.proposed_supplier_id is not None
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
    supplier_names: dict[str, str] = {}
    if supplier_ids:
        supplier_names = {
            row.id: row.name
            for row in db.execute(
                select(Supplier.id, Supplier.name).where(Supplier.id.in_(supplier_ids))
            ).all()
        }

    enriched: list[HitlDraftResponse] = []
    for draft in drafts:
        ingredient_name, ingredient_unit = ingredient_info.get(
            draft.ingredient_id,
            (draft.ingredient_id, ""),
        )
        source_branch_name = (
            branch_names.get(draft.source_branch_id, draft.source_branch_id)
            if draft.source_branch_id is not None
            else None
        )
        proposed_supplier_name = (
            supplier_names.get(draft.proposed_supplier_id, draft.proposed_supplier_id)
            if draft.proposed_supplier_id is not None
            else None
        )

        enriched.append(
            HitlDraftResponse(
                draft_id=draft.draft_id,
                run_id=draft.run_id,
                status=draft.status,  # type: ignore[arg-type]
                snapshot_timestamp=ensure_utc(draft.snapshot_timestamp),
                target_branch_id=draft.target_branch_id,
                target_branch_name=branch_names.get(
                    draft.target_branch_id, draft.target_branch_id
                ),
                source_branch_id=draft.source_branch_id,
                source_branch_name=source_branch_name,
                locked_batch_id=draft.locked_batch_id,
                ingredient_id=draft.ingredient_id,
                ingredient_name=ingredient_name,
                ingredient_unit=ingredient_unit,
                net_deficit_qty=draft.net_deficit_qty,
                proposed_transfer_qty=draft.proposed_transfer_qty,
                estimated_transfer_cost_idr=draft.estimated_transfer_cost_idr,
                saved_waste_value_idr=draft.saved_waste_value_idr,
                proposed_supplier_id=draft.proposed_supplier_id,
                proposed_supplier_name=proposed_supplier_name,
                proposed_po_qty=draft.proposed_po_qty,
                estimated_po_cost_idr=draft.estimated_po_cost_idr,
                waste_risk_warning=draft.waste_risk_warning,
                reject_count=draft.reject_count,
                badges=list(draft.badges or []),
                reasoning_summary=draft.reasoning_summary,
                created_at=ensure_utc(draft.created_at),
            )
        )
    return enriched


def _build_approval_summary(enriched: HitlDraftResponse) -> str:
    """Build a concise human-readable Indonesian audit summary for HITL approval."""
    parts = [
        (
            f"Manajer mengesahkan draf HITL {enriched.draft_id} untuk "
            f"{enriched.target_branch_name} ({enriched.ingredient_name})."
        )
    ]
    if enriched.proposed_transfer_qty > 0 and enriched.source_branch_name:
        batch_note = f" ({enriched.locked_batch_id})" if enriched.locked_batch_id else ""
        parts.append(
            f"Rencana transfer FEFO {float(enriched.proposed_transfer_qty):.2f} "
            f"{enriched.ingredient_unit} dari {enriched.source_branch_name}{batch_note}."
        )
    if enriched.proposed_po_qty > 0 and enriched.proposed_supplier_name:
        parts.append(
            f"Rencana PO {float(enriched.proposed_po_qty):.2f} {enriched.ingredient_unit} "
            f"ke {enriched.proposed_supplier_name}."
        )
    return " ".join(parts)


def _build_approval_metadata(
    draft: HitlQueue,
    *,
    transfer_ticket_id: uuid.UUID | None,
    purchase_order_id: uuid.UUID | None,
    idempotency_key: uuid.UUID | None,
    duplicate_prevented: bool,
) -> dict[str, Any]:
    """Build a 17-key JSON-safe forensic snapshot stored in AuditLog.metadata_json."""
    return {
        "draft_id": str(draft.draft_id),
        "run_id": str(draft.run_id),
        "target_branch_id": str(draft.target_branch_id),
        "source_branch_id": (
            str(draft.source_branch_id) if draft.source_branch_id is not None else None
        ),
        "locked_batch_id": (
            str(draft.locked_batch_id) if draft.locked_batch_id is not None else None
        ),
        "ingredient_id": str(draft.ingredient_id),
        "proposed_transfer_qty": float(draft.proposed_transfer_qty),
        "proposed_po_qty": float(draft.proposed_po_qty),
        "proposed_supplier_id": (
            str(draft.proposed_supplier_id)
            if draft.proposed_supplier_id is not None
            else None
        ),
        "estimated_transfer_cost_idr": float(draft.estimated_transfer_cost_idr),
        "estimated_po_cost_idr": float(draft.estimated_po_cost_idr),
        "saved_waste_value_idr": float(draft.saved_waste_value_idr),
        "waste_risk_warning": bool(draft.waste_risk_warning),
        "transfer_ticket_id": (
            str(transfer_ticket_id) if transfer_ticket_id is not None else None
        ),
        "purchase_order_id": (
            str(purchase_order_id) if purchase_order_id is not None else None
        ),
        "idempotency_key": (
            str(idempotency_key) if idempotency_key is not None else None
        ),
        "duplicate_prevented": bool(duplicate_prevented),
    }


def _build_approval_message(
    *,
    transfer_ticket_id: uuid.UUID | None,
    purchase_order_id: uuid.UUID | None,
    duplicate_prevented: bool,
) -> str:
    """Build a clear Indonesian status message reflecting actual issued downstream records."""
    actions: list[str] = []
    if transfer_ticket_id is not None:
        actions.append("tiket transfer FEFO berstatus IN_TRANSIT diterbitkan")
    if purchase_order_id is not None:
        if duplicate_prevented:
            actions.append("PO pemasok memakai ulang nota idempoten (duplikat dicegah)")
        else:
            actions.append("PO dikirim ke Mock Webhook pemasok")

    if not actions:
        return "Draf keputusan HITL berhasil disetujui dan tercatat di Audit Log."
    return (
        "Draf keputusan HITL disetujui: "
        + " serta ".join(actions)
        + ", dan seluruh jejak tercatat di Audit Log."
    )


# ---------------------------------------------------------------------------
# HITL Queue Read & Atomic Basic Approve (FR-07, RULE-02, RULE-06, RULE-12)
# ---------------------------------------------------------------------------


def list_hitl_queue(
    db: Session,
    status_filter: HitlStatus | None = None,
) -> list[HitlDraftResponse]:
    """List HITL drafts newest-first with optional status filter (public read-only)."""
    stmt = select(HitlQueue).order_by(HitlQueue.created_at.desc(), HitlQueue.draft_id.desc())
    if status_filter is not None:
        stmt = stmt.where(HitlQueue.status == status_filter)

    try:
        drafts = list(db.scalars(stmt).all())
        return _enrich_drafts(db, drafts)
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Antrean keputusan HITL sementara tidak dapat dimuat dari database.",
        ) from exc


def get_hitl_draft(db: Session, draft_id: uuid.UUID) -> HitlDraftResponse:
    """Fetch a single server-enriched HITL draft by UUID (public read-only)."""
    try:
        draft = db.get(HitlQueue, draft_id)
        if draft is None:
            raise ApiError(
                status_code=404,
                code="HITL_DRAFT_NOT_FOUND",
                message=f"Draf HITL '{draft_id}' tidak ditemukan.",
            )
        return _enrich_drafts(db, [draft])[0]
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Detail draf HITL sementara tidak dapat dimuat dari database.",
        ) from exc


def approve_hitl_draft(
    db: Session,
    draft_id: uuid.UUID,
    idempotency_key: uuid.UUID | None = None,
) -> HitlApproveResponse:
    """Atomically approve PENDING_APPROVAL draft, execute transfer & PO, and record AuditLog."""
    try:
        draft = db.get(HitlQueue, draft_id)
        if draft is None:
            raise ApiError(
                status_code=404,
                code="HITL_DRAFT_NOT_FOUND",
                message=f"Draf HITL '{draft_id}' tidak ditemukan.",
            )

        # Tangkap status sebelum rollback agar tidak memicu lazy-select atribut expired
        current_status = draft.status
        updated_badges = [
            badge for badge in (draft.badges or []) if badge != "PENDING_APPROVAL"
        ]

        update_result = db.execute(
            update(HitlQueue)
            .where(
                HitlQueue.draft_id == draft_id,
                HitlQueue.status == "PENDING_APPROVAL",
            )
            .values(status="APPROVED", badges=updated_badges)
        )
        if (update_result.rowcount or 0) != 1:
            if current_status == "PENDING_APPROVAL":
                conflict_message = (
                    f"Draf HITL '{draft_id}' baru saja diproses oleh permintaan lain."
                )
                reported_status = "ALREADY_PROCESSED"
            else:
                conflict_message = (
                    f"Draf HITL '{draft_id}' tidak dapat disetujui karena berstatus "
                    f"'{current_status}' (hanya draf PENDING_APPROVAL yang dapat disetujui)."
                )
                reported_status = current_status
            raise ApiError(
                status_code=409,
                code="HITL_DRAFT_ALREADY_PROCESSED",
                message=conflict_message,
                detail={
                    "draft_id": str(draft_id),
                    "current_status": reported_status,
                },
            )

        db.refresh(draft)

        # Fail-fast guard kolom nullable sebelum menyentuh stok donor `batches`
        validate_draft_execution_fields(draft)

        transfer_ticket_id: uuid.UUID | None = None
        purchase_order_id: uuid.UUID | None = None
        resolved_idempotency_key: uuid.UUID | None = None
        duplicate_prevented = False

        if draft.proposed_transfer_qty > ZERO_DECIMAL:
            transfer_ticket = issue_transfer_ticket_for_draft(db, draft)
            transfer_ticket_id = transfer_ticket.ticket_id

        if draft.proposed_po_qty > ZERO_DECIMAL:
            assert draft.proposed_supplier_id is not None
            po_key = derive_po_idempotency_key(draft.draft_id, idempotency_key)
            po_payload = MockSupplierPoRequest(
                idempotency_key=po_key,
                supplier_id=draft.proposed_supplier_id,
                target_branch_id=draft.target_branch_id,
                ingredient_id=draft.ingredient_id,
                qty=draft.proposed_po_qty,
                total_cost_idr=draft.estimated_po_cost_idr,
            )
            purchase_order, duplicate_prevented = dispatch_mock_supplier_po(
                db,
                po_payload,
                commit=False,
            )
            purchase_order_id = purchase_order.po_id
            resolved_idempotency_key = purchase_order.idempotency_key

        enriched = _enrich_drafts(db, [draft])[0]

        audit_log = AuditLog(
            event_type=APPROVED_EVENT_TYPE,
            actor_role=MANAGER_ACTOR_ROLE,
            summary=_build_approval_summary(enriched),
            snapshot_timestamp=ensure_utc(draft.snapshot_timestamp),
            idempotency_key=resolved_idempotency_key,
            manual_override=False,
            reject_reason=None,
            metadata_json=_build_approval_metadata(
                draft,
                transfer_ticket_id=transfer_ticket_id,
                purchase_order_id=purchase_order_id,
                idempotency_key=resolved_idempotency_key,
                duplicate_prevented=duplicate_prevented,
            ),
        )
        db.add(audit_log)
        db.commit()
        db.refresh(audit_log)
        audit_log_id = audit_log.id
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
            message="Gagal mengesahkan draf HITL di database. Silakan coba lagi.",
        ) from exc

    return HitlApproveResponse(
        draft=enriched,
        audit_log_id=audit_log_id,
        message=_build_approval_message(
            transfer_ticket_id=transfer_ticket_id,
            purchase_order_id=purchase_order_id,
            duplicate_prevented=duplicate_prevented,
        ),
        transfer_ticket_id=transfer_ticket_id,
        purchase_order_id=purchase_order_id,
        idempotency_key=resolved_idempotency_key,
        duplicate_prevented=duplicate_prevented,
    )


# ---------------------------------------------------------------------------
# Demo Simulation Reset Orchestration (FR-03, RULE-03, RULE-12)
# ---------------------------------------------------------------------------


def execute_demo_reset(db: Session) -> DemoResetResponse:
    """Guard active SSE runs, wipe & reseed all 9 tables atomically, then clear agent runs."""
    if has_active_agent_run():
        raise ApiError(
            status_code=409,
            code="AGENT_RUN_IN_PROGRESS",
            message=(
                "Simulasi agen AI masih berjalan. Tunggu hingga selesai sebelum "
                "mereset data simulasi."
            ),
        )

    try:
        counts_dict = reset_simulation_data(db)
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal mereset data simulasi di database. Silakan coba lagi.",
        ) from exc

    # Bersihkan memori agent runs HANYA setelah commit DB berhasil; _ACTIVE_SESSIONS tetap utuh
    clear_agent_runs()

    return DemoResetResponse(
        message="Seluruh data simulasi berhasil dipulihkan ke kondisi awal bersih.",
        reset_at=datetime.now(timezone.utc),  # noqa: UP017 — Python 3.10 compatibility
        counts=ResetCounts(**counts_dict),
    )
