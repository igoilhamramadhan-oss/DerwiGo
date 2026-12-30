"""Linear service functions for HITL Queue, Pre-Flight Check, Edit & Override, Reject, & Reset.

Keputusan arsitektur terkunci (/design-review #11 & #20):
- Isu 1 (#20): Pemisahan 2 fase pada /approve & /edit-approve agar status STALE_REPLAN_REQUIRED
  dan PREFLIGHT_STALE_BLOCKED AuditLog ter-commit permanen sebelum ApiError(409) dilempar.
- Isu 2 (#20): Evaluasi 3 pagar risiko lunak (waste/MOQ/biaya) memakai effective_burn_rate_per_hour
  dari AgentRun.context_json (fallback compute_branch_burn_rate_per_hour) + kalkulasi biaya server.
- Isu 3 (#20): /replan & /reject mewarisi AgentRun.request_json serta filter koreksi deterministik
  via _build_replan_context() hingga batas MAX_AGENT_REPLAN_REJECTS = 2.
- CS50 Simplicity (#20): Alur panjang dipecah menjadi helper datar dengan early return.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.agent import (
    clear_agent_runs,
    create_agent_run,
    has_active_agent_run,
)
from backend.app.demo_session import acquire_agent_run_quota
from backend.app.dependencies import ApiError
from backend.app.models import (
    AgentRun,
    AuditLog,
    Batch,
    Branch,
    HitlQueue,
    Ingredient,
    SalesLog,
    Supplier,
)
from backend.app.schemas import (
    AgentRunStartResponse,
    DemoResetResponse,
    HitlApproveResponse,
    HitlDraftResponse,
    HitlEditApproveRequest,
    HitlRejectRequest,
    HitlRejectResponse,
    HitlStatus,
    MockSupplierPoRequest,
    ResetCounts,
    WhatIfRequest,
)
from backend.app.seed import reset_simulation_data
from backend.app.services.execution_service import (
    ZERO_DECIMAL,
    derive_po_idempotency_key,
    dispatch_mock_supplier_po,
    issue_transfer_ticket_for_draft,
    validate_draft_execution_fields,
)
from backend.app.services.inventory_service import (
    CRITICAL_EXPIRY_HOURS,
    TWO_DECIMAL_PLACES,
    compute_effective_unit_price,
    compute_hours_to_expiry,
    ensure_utc,
)
from backend.app.tools import (
    MAX_RECORDED_REJECT_COUNT,
    compute_branch_burn_rate_per_hour,
)

APPROVED_EVENT_TYPE = "HITL_APPROVED"
MANUAL_OVERRIDE_EVENT_TYPE = "HITL_MANUAL_OVERRIDE"
PREFLIGHT_STALE_EVENT_TYPE = "PREFLIGHT_STALE_BLOCKED"
REJECTED_EVENT_TYPE = "HITL_REJECTED"
REJECT_LIMIT_EVENT_TYPE = "HITL_REJECT_LIMIT_REACHED"
MANAGER_ACTOR_ROLE = "MANAGER"
SYSTEM_ACTOR_ROLE = "SYSTEM"
MAX_AGENT_REPLAN_REJECTS = 2


def _quantize_money_or_qty(value: Decimal) -> Decimal:
    return value.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)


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


def _build_approval_summary(
    enriched: HitlDraftResponse,
    *,
    manual_override: bool = False,
) -> str:
    """Build a concise human-readable Indonesian audit summary for HITL approval."""
    verb = (
        "mengesahkan draf HITL dengan MANUAL_OVERRIDE"
        if manual_override
        else "mengesahkan draf HITL"
    )
    parts = [
        (
            f"Manajer {verb} {enriched.draft_id} untuk "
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
    extra_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build JSON-safe forensic snapshot stored in AuditLog.metadata_json."""
    metadata: dict[str, Any] = {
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
    if extra_metadata:
        metadata.update(extra_metadata)
    return metadata


def _build_approval_message(
    *,
    transfer_ticket_id: uuid.UUID | None,
    purchase_order_id: uuid.UUID | None,
    duplicate_prevented: bool,
    manual_override: bool = False,
) -> str:
    """Build a clear Indonesian status message reflecting issued downstream records."""
    actions: list[str] = []
    if transfer_ticket_id is not None:
        actions.append("tiket transfer FEFO berstatus IN_TRANSIT diterbitkan")
    if purchase_order_id is not None:
        if duplicate_prevented:
            actions.append("PO pemasok memakai ulang nota idempoten (duplikat dicegah)")
        else:
            actions.append("PO dikirim ke Mock Webhook pemasok")

    prefix = (
        "Draf keputusan HITL disetujui dengan MANUAL_OVERRIDE"
        if manual_override
        else "Draf keputusan HITL disetujui"
    )
    if not actions:
        return f"{prefix} dan tercatat di Audit Log."
    return f"{prefix}: " + " serta ".join(actions) + ", dan seluruh jejak tercatat di Audit Log."


def _raise_draft_not_pending(draft_id: uuid.UUID, current_status: str) -> None:
    if current_status == "PENDING_APPROVAL":
        conflict_message = (
            f"Draf HITL '{draft_id}' baru saja diproses oleh permintaan lain."
        )
        reported_status = "ALREADY_PROCESSED"
    else:
        conflict_message = (
            f"Draf HITL '{draft_id}' tidak dapat diproses karena berstatus "
            f"'{current_status}' (hanya draf PENDING_APPROVAL yang dapat diproses)."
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


# ---------------------------------------------------------------------------
# Phase-1 Pre-Flight State Check (FR-09, RULE-09 — Commit Stale Before 409)
# ---------------------------------------------------------------------------


def _check_donor_batch_staleness(db: Session, draft: HitlQueue) -> str | None:
    """Return a stale reason string if donor batch vanished, emptied, or dropped <= 12h."""
    if draft.locked_batch_id is None:
        return None
    donor_batch = db.get(Batch, draft.locked_batch_id)
    if donor_batch is None:
        return f"Batch FEFO donor '{draft.locked_batch_id}' tidak lagi ditemukan."
    if (
        donor_batch.branch_id != draft.source_branch_id
        or donor_batch.ingredient_id != draft.ingredient_id
    ):
        return None
    if donor_batch.remaining_qty <= ZERO_DECIMAL:
        return f"Stok batch FEFO donor '{draft.locked_batch_id}' sudah habis (0)."

    now = datetime.now(timezone.utc)  # noqa: UP017
    hours_left = compute_hours_to_expiry(donor_batch.expires_at, now)
    if hours_left <= CRITICAL_EXPIRY_HOURS:
        return (
            f"Sisa umur simpan batch donor '{draft.locked_batch_id}' tinggal "
            f"{hours_left:.2f} jam (<= ambang kritis {int(CRITICAL_EXPIRY_HOURS)} jam)."
        )
    return None


def _enforce_preflight_or_mark_stale(
    db: Session,
    draft: HitlQueue,
    *,
    effective_transfer_qty: Decimal | None = None,
) -> None:
    """Validate donor expiry (>12h) & post-snapshot POS logs; commit STALE before 409."""
    resolved_transfer_qty = (
        effective_transfer_qty
        if effective_transfer_qty is not None
        else draft.proposed_transfer_qty
    )
    stale_reasons: list[str] = []

    try:
        watched_branches = [draft.target_branch_id]
        if resolved_transfer_qty > ZERO_DECIMAL and draft.source_branch_id is not None:
            watched_branches.append(draft.source_branch_id)

        max_recorded_at = db.scalars(
            select(func.max(SalesLog.recorded_at)).where(
                SalesLog.ingredient_id == draft.ingredient_id,
                SalesLog.branch_id.in_(watched_branches),
            )
        ).first()
        if max_recorded_at is not None and ensure_utc(max_recorded_at) > ensure_utc(
            draft.snapshot_timestamp
        ):
            stale_reasons.append(
                "Terdapat transaksi penjualan POS baru pada cabang terkait setelah "
                "snapshot_timestamp draf dibuat."
            )

        if resolved_transfer_qty > ZERO_DECIMAL:
            donor_reason = _check_donor_batch_staleness(db, draft)
            if donor_reason is not None:
                stale_reasons.append(donor_reason)

        if stale_reasons:
            stale_badges = [
                badge
                for badge in (draft.badges or [])
                if badge != "PENDING_APPROVAL"
            ]
            if "STALE_REPLAN_REQUIRED" not in stale_badges:
                stale_badges.append("STALE_REPLAN_REQUIRED")

            update_res = db.execute(
                update(HitlQueue)
                .where(
                    HitlQueue.draft_id == draft.draft_id,
                    HitlQueue.status == "PENDING_APPROVAL",
                )
                .values(status="STALE_REPLAN_REQUIRED", badges=stale_badges)
            )
            if (update_res.rowcount or 0) == 1:
                audit_log = AuditLog(
                    event_type=PREFLIGHT_STALE_EVENT_TYPE,
                    actor_role=SYSTEM_ACTOR_ROLE,
                    summary=(
                        f"Pre-Flight State Check menahan draf HITL {draft.draft_id}: "
                        + " ".join(stale_reasons)
                    ),
                    snapshot_timestamp=ensure_utc(draft.snapshot_timestamp),
                    idempotency_key=None,
                    manual_override=False,
                    reject_reason=None,
                    metadata_json={
                        "draft_id": str(draft.draft_id),
                        "run_id": str(draft.run_id),
                        "status": "STALE_REPLAN_REQUIRED",
                        "reasons": stale_reasons,
                    },
                )
                db.add(audit_log)
            db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal menjalankan Pre-Flight State Check di database.",
        ) from exc

    if stale_reasons:
        raise ApiError(
            status_code=409,
            code="PREFLIGHT_STALE_REPLAN_REQUIRED",
            message=(
                "Kondisi stok atau umur simpan telah berubah setelah draf dibuat. "
                "Eksekusi ditahan dan draf ditandai perlu dihitung ulang oleh agen."
            ),
            detail={
                "draft_id": str(draft.draft_id),
                "status": "STALE_REPLAN_REQUIRED",
                "reasons": stale_reasons,
            },
        )


# ---------------------------------------------------------------------------
# Shared Flat Helpers (Phase-2 Atomic Approval & Re-Plan Context Inheritance)
# ---------------------------------------------------------------------------


def _finalize_hitl_approval_transaction(
    db: Session,
    draft: HitlQueue,
    *,
    idempotency_key: uuid.UUID | None = None,
    target_status: Literal["APPROVED", "MANUAL_OVERRIDE"] = "APPROVED",
    event_type: str = APPROVED_EVENT_TYPE,
    manual_override: bool = False,
    updated_badges: list[str] | None = None,
    field_updates: dict[str, Any] | None = None,
    extra_metadata: dict[str, Any] | None = None,
) -> HitlApproveResponse:
    """Atomically transition PENDING_APPROVAL draft, issue transfer/PO, and write AuditLog."""
    try:
        current_status = draft.status
        final_badges = (
            updated_badges
            if updated_badges is not None
            else [badge for badge in (draft.badges or []) if badge != "PENDING_APPROVAL"]
        )
        values_to_update: dict[str, Any] = {
            "status": target_status,
            "badges": final_badges,
        }
        if field_updates:
            values_to_update.update(field_updates)

        update_result = db.execute(
            update(HitlQueue)
            .where(
                HitlQueue.draft_id == draft.draft_id,
                HitlQueue.status == "PENDING_APPROVAL",
            )
            .values(**values_to_update)
        )
        if (update_result.rowcount or 0) != 1:
            _raise_draft_not_pending(draft.draft_id, current_status)

        db.refresh(draft)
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
            event_type=event_type,
            actor_role=MANAGER_ACTOR_ROLE,
            summary=_build_approval_summary(enriched, manual_override=manual_override),
            snapshot_timestamp=ensure_utc(draft.snapshot_timestamp),
            idempotency_key=resolved_idempotency_key,
            manual_override=manual_override,
            reject_reason=None,
            metadata_json=_build_approval_metadata(
                draft,
                transfer_ticket_id=transfer_ticket_id,
                purchase_order_id=purchase_order_id,
                idempotency_key=resolved_idempotency_key,
                duplicate_prevented=duplicate_prevented,
                extra_metadata=extra_metadata,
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
            manual_override=manual_override,
        ),
        transfer_ticket_id=transfer_ticket_id,
        purchase_order_id=purchase_order_id,
        idempotency_key=resolved_idempotency_key,
        duplicate_prevented=duplicate_prevented,
    )


def _build_replan_context(
    db: Session,
    draft: HitlQueue,
    *,
    reject_feedback: str | None = None,
) -> tuple[WhatIfRequest, dict[str, Any]]:
    """Inherit WhatIfRequest & deterministic constraints from parent AgentRun."""
    parent_run = db.get(AgentRun, draft.run_id)
    if parent_run is not None and parent_run.request_json:
        base_req = WhatIfRequest.model_validate(parent_run.request_json)
        replan_request = (
            base_req.model_copy(update={"reject_feedback": reject_feedback})
            if reject_feedback is not None
            else base_req
        )
    else:
        replan_request = WhatIfRequest(
            scenario_code="CUSTOM",
            target_branch_id=draft.target_branch_id,
            target_ingredient_id=draft.ingredient_id,
            demand_multiplier=1.0,
            reject_feedback=reject_feedback,
        )

    parent_ctx = dict(parent_run.context_json or {}) if parent_run is not None else {}
    inherited_constraints: dict[str, Any] = {
        "avoid_supplier_id": parent_ctx.get("avoid_supplier_id"),
        "avoid_source_branch_id": parent_ctx.get("avoid_source_branch_id"),
        "prefer_fastest_lead_time": bool(
            parent_ctx.get("prefer_fastest_lead_time", False)
        ),
    }
    return replan_request, inherited_constraints


def _resolve_max_consumable_qty(
    db: Session,
    draft: HitlQueue,
    ingredient: Ingredient,
) -> Decimal:
    """Resolve max consumable quantity from AgentRun context (fallback 24h SalesLog)."""
    parent_run = db.get(AgentRun, draft.run_id)
    if parent_run is not None and parent_run.context_json:
        raw_rate = parent_run.context_json.get("effective_burn_rate_per_hour")
        if raw_rate is not None:
            effective_rate = Decimal(str(raw_rate))
            if effective_rate > ZERO_DECIMAL:
                return _quantize_money_or_qty(
                    effective_rate * Decimal(ingredient.default_shelf_life_hours)
                )

    _, base_rate, _ = compute_branch_burn_rate_per_hour(
        db,
        draft.target_branch_id,
        ingredient,
        datetime.now(timezone.utc),  # noqa: UP017
    )
    return _quantize_money_or_qty(
        base_rate * Decimal(ingredient.default_shelf_life_hours)
    )


def _evaluate_edit_risks(
    *,
    proposed_po_qty: Decimal,
    max_consumable_qty: Decimal,
    supplier: Supplier | None,
    original_total_cost_idr: Decimal,
    new_total_cost_idr: Decimal,
) -> list[dict[str, Any]]:
    """Evaluate the 3 soft risk guards (waste, MOQ, budget) for RULE-07 MANUAL_OVERRIDE."""
    risks: list[dict[str, Any]] = []
    if (
        proposed_po_qty > ZERO_DECIMAL
        and max_consumable_qty > ZERO_DECIMAL
        and proposed_po_qty > max_consumable_qty
    ):
        risks.append(
            {
                "code": "WASTE_SHELF_LIFE_EXCEEDED",
                "message": (
                    f"Kuantitas PO ({float(proposed_po_qty):.2f}) melebihi kapasitas "
                    f"konsumsi aman sebelum kedaluwarsa ({float(max_consumable_qty):.2f})."
                ),
            }
        )
    if (
        proposed_po_qty > ZERO_DECIMAL
        and supplier is not None
        and supplier.moq_qty > ZERO_DECIMAL
        and proposed_po_qty < supplier.moq_qty
    ):
        risks.append(
            {
                "code": "PO_BELOW_MOQ",
                "message": (
                    f"Kuantitas PO ({float(proposed_po_qty):.2f}) di bawah MOQ pemasok "
                    f"'{supplier.name}' ({float(supplier.moq_qty):.2f})."
                ),
            }
        )
    if new_total_cost_idr > original_total_cost_idr:
        risks.append(
            {
                "code": "BUDGET_EXCEEDED",
                "message": (
                    f"Total estimasi biaya baru (Rp {float(new_total_cost_idr):,.0f}) "
                    f"melebihi rencana awal agen (Rp {float(original_total_cost_idr):,.0f})."
                ),
            }
        )
    return risks


# ---------------------------------------------------------------------------
# HITL Queue Read & Basic Approve (FR-07, FR-09, RULE-02, RULE-06, RULE-09)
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
    """Run Phase-1 Pre-Flight Check, then atomically approve & execute transfer + PO."""
    try:
        draft = db.get(HitlQueue, draft_id)
        if draft is None:
            raise ApiError(
                status_code=404,
                code="HITL_DRAFT_NOT_FOUND",
                message=f"Draf HITL '{draft_id}' tidak ditemukan.",
            )
        if draft.status != "PENDING_APPROVAL":
            _raise_draft_not_pending(draft.draft_id, draft.status)
        validate_draft_execution_fields(draft)
    except ApiError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal memverifikasi draf HITL di database. Silakan coba lagi.",
        ) from exc

    # Fase 1: Pre-Flight State Check (commit STALE_REPLAN_REQUIRED sebelum 409)
    _enforce_preflight_or_mark_stale(db, draft)

    # Fase 2: Eksekusi atomik transfer, PO idempoten, & AuditLog
    return _finalize_hitl_approval_transaction(
        db,
        draft,
        idempotency_key=idempotency_key,
    )


# ---------------------------------------------------------------------------
# Advanced HITL: Replan Stale, Edit & Approve (RULE-07), & Reject (RULE-08)
# ---------------------------------------------------------------------------


def replan_stale_hitl_draft(
    db: Session,
    draft_id: uuid.UUID,
    *,
    session_token: str,
) -> AgentRunStartResponse:
    """Start a fresh agent run from a STALE_REPLAN_REQUIRED draft preserving constraints."""
    try:
        draft = db.get(HitlQueue, draft_id)
        if draft is None:
            raise ApiError(
                status_code=404,
                code="HITL_DRAFT_NOT_FOUND",
                message=f"Draf HITL '{draft_id}' tidak ditemukan.",
            )
        if draft.status != "STALE_REPLAN_REQUIRED":
            raise ApiError(
                status_code=409,
                code="HITL_DRAFT_NOT_STALE",
                message=(
                    f"Draf HITL '{draft_id}' berstatus '{draft.status}' "
                    "(hanya draf STALE_REPLAN_REQUIRED yang dapat dihitung ulang via /replan)."
                ),
                detail={
                    "draft_id": str(draft_id),
                    "current_status": draft.status,
                },
            )

        replan_request, constraints = _build_replan_context(db, draft)
        quota_decision = acquire_agent_run_quota(
            db=db,
            session_token=session_token,
            commit=False,
        )
        run = create_agent_run(
            session_token=session_token,
            request=replan_request,
            mode=quota_decision.mode,
            db=db,
            commit=True,
            initial_reject_count=draft.reject_count,
            avoid_supplier_id=constraints["avoid_supplier_id"],
            avoid_source_branch_id=constraints["avoid_source_branch_id"],
            prefer_fastest_lead_time=constraints["prefer_fastest_lead_time"],
        )
    except ApiError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal memulai perhitungan ulang agen di database.",
        ) from exc

    return AgentRunStartResponse(
        run_id=run.run_id,
        stream_url=f"/api/agent/runs/{run.run_id}/stream",
        mode=run.mode,
        checkpoint_step=run.checkpoint_step,
        replay_reason=quota_decision.replay_reason,
        quota_status=quota_decision.quota_status,
    )


def _load_and_validate_edit_targets(
    db: Session,
    draft_id: uuid.UUID,
    *,
    edited_transfer_qty: Decimal,
    edited_po_qty: Decimal,
    effective_supplier_id: str | None,
) -> tuple[HitlQueue, Ingredient, Supplier | None]:
    """Load draft, ingredient, and optional supplier while enforcing static edit guards."""
    draft = db.get(HitlQueue, draft_id)
    if draft is None:
        raise ApiError(
            status_code=404,
            code="HITL_DRAFT_NOT_FOUND",
            message=f"Draf HITL '{draft_id}' tidak ditemukan.",
        )
    if draft.status != "PENDING_APPROVAL":
        _raise_draft_not_pending(draft.draft_id, draft.status)

    if edited_transfer_qty > ZERO_DECIMAL and (
        draft.source_branch_id is None or draft.locked_batch_id is None
    ):
        raise ApiError(
            status_code=409,
            code="INVALID_HITL_DRAFT_STATE",
            message=(
                f"Draf HITL '{draft_id}' tidak memiliki cabang donor atau batch FEFO "
                "terkunci untuk rencana transfer."
            ),
            detail={"draft_id": str(draft_id)},
        )

    ingredient = db.get(Ingredient, draft.ingredient_id)
    if ingredient is None:
        raise ApiError(
            status_code=404,
            code="INGREDIENT_NOT_FOUND",
            message=f"Bahan baku '{draft.ingredient_id}' tidak ditemukan.",
        )

    supplier: Supplier | None = None
    if edited_po_qty > ZERO_DECIMAL:
        assert effective_supplier_id is not None
        supplier = db.get(Supplier, effective_supplier_id)
        if supplier is None:
            raise ApiError(
                status_code=404,
                code="SUPPLIER_NOT_FOUND",
                message=f"Pemasok '{effective_supplier_id}' tidak ditemukan.",
            )
        if supplier.ingredient_id is not None and supplier.ingredient_id != ingredient.id:
            raise ApiError(
                status_code=409,
                code="SUPPLIER_INGREDIENT_MISMATCH",
                message=(
                    f"Pemasok '{supplier.name}' khusus menyediakan bahan "
                    f"'{supplier.ingredient_id}', bukan '{ingredient.id}'."
                ),
            )

    return draft, ingredient, supplier


def _recalculate_edit_costs_and_risks(
    db: Session,
    draft: HitlQueue,
    ingredient: Ingredient,
    supplier: Supplier | None,
    *,
    edited_transfer_qty: Decimal,
    edited_po_qty: Decimal,
    confirm_override: bool,
) -> dict[str, Any]:
    """Validate physical donor stock, recalculate costs on server, and check 3 risk guards."""
    new_transfer_cost_idr = ZERO_DECIMAL
    new_saved_waste_value_idr = ZERO_DECIMAL
    if edited_transfer_qty > ZERO_DECIMAL:
        assert draft.locked_batch_id is not None and draft.source_branch_id is not None
        donor_batch = db.get(Batch, draft.locked_batch_id)
        if (
            donor_batch is None
            or donor_batch.branch_id != draft.source_branch_id
            or donor_batch.ingredient_id != draft.ingredient_id
            or donor_batch.remaining_qty < edited_transfer_qty
        ):
            available = float(donor_batch.remaining_qty) if donor_batch is not None else 0.0
            raise ApiError(
                status_code=409,
                code="INSUFFICIENT_DONOR_BATCH_STOCK",
                message=(
                    f"Kuantitas transfer ({float(edited_transfer_qty):.2f}) melebihi "
                    f"stok fisik batch donor '{draft.locked_batch_id}' ({available:.2f})."
                ),
                detail={
                    "draft_id": str(draft.draft_id),
                    "locked_batch_id": draft.locked_batch_id,
                    "requested_qty": float(edited_transfer_qty),
                    "available_qty": available,
                },
            )
        source_branch = db.get(Branch, draft.source_branch_id)
        new_transfer_cost_idr = (
            _quantize_money_or_qty(source_branch.transfer_cost_base_idr)
            if source_branch is not None
            else ZERO_DECIMAL
        )
        new_saved_waste_value_idr = _quantize_money_or_qty(
            edited_transfer_qty * ingredient.unit_cost_idr
        )

    new_po_cost_idr = ZERO_DECIMAL
    if edited_po_qty > ZERO_DECIMAL:
        assert supplier is not None
        unit_price = compute_effective_unit_price(supplier, ingredient) or ZERO_DECIMAL
        new_po_cost_idr = _quantize_money_or_qty(unit_price * edited_po_qty)

    original_total_cost = _quantize_money_or_qty(
        draft.estimated_transfer_cost_idr + draft.estimated_po_cost_idr
    )
    new_total_cost = _quantize_money_or_qty(new_transfer_cost_idr + new_po_cost_idr)
    max_consumable_qty = _resolve_max_consumable_qty(db, draft, ingredient)

    risk_reasons = _evaluate_edit_risks(
        proposed_po_qty=edited_po_qty,
        max_consumable_qty=max_consumable_qty,
        supplier=supplier,
        original_total_cost_idr=original_total_cost,
        new_total_cost_idr=new_total_cost,
    )
    if risk_reasons and not confirm_override:
        raise ApiError(
            status_code=409,
            code="OVERRIDE_CONFIRMATION_REQUIRED",
            message=(
                "Angka ubahan Manajer melewati batas risiko pengadaan. Konfirmasi "
                "ulang dengan confirm_override=true untuk mengesahkan sebagai MANUAL_OVERRIDE."
            ),
            detail={
                "draft_id": str(draft.draft_id),
                "risk_reasons": risk_reasons,
                "original_total_cost_idr": float(original_total_cost),
                "new_total_cost_idr": float(new_total_cost),
                "max_consumable_qty": float(max_consumable_qty),
            },
        )

    return {
        "new_transfer_cost_idr": new_transfer_cost_idr,
        "new_saved_waste_value_idr": new_saved_waste_value_idr,
        "new_po_cost_idr": new_po_cost_idr,
        "original_total_cost_idr": original_total_cost,
        "new_total_cost_idr": new_total_cost,
        "max_consumable_qty": max_consumable_qty,
        "risk_reasons": risk_reasons,
    }


def edit_and_approve_hitl_draft(
    db: Session,
    draft_id: uuid.UUID,
    payload: HitlEditApproveRequest,
    *,
    idempotency_key: uuid.UUID | None = None,
) -> HitlApproveResponse:
    """Validate physical limits & Pre-Flight, evaluate 3 risk guards, then approve/override."""
    edited_transfer_qty = _quantize_money_or_qty(payload.proposed_transfer_qty)
    edited_po_qty = _quantize_money_or_qty(payload.proposed_po_qty)
    effective_supplier_id = (
        payload.proposed_supplier_id if edited_po_qty > ZERO_DECIMAL else None
    )

    try:
        draft, ingredient, supplier = _load_and_validate_edit_targets(
            db,
            draft_id,
            edited_transfer_qty=edited_transfer_qty,
            edited_po_qty=edited_po_qty,
            effective_supplier_id=effective_supplier_id,
        )
    except ApiError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal memvalidasi draf HITL di database. Silakan coba lagi.",
        ) from exc

    # Fase 1: Pre-Flight State Check (tidak bisa di-override, commit STALE sebelum 409)
    _enforce_preflight_or_mark_stale(
        db,
        draft,
        effective_transfer_qty=edited_transfer_qty,
    )

    # Fase 1c: Batas fisik stok donor + hitung ulang biaya server + 3 pagar risiko lunak
    try:
        calc = _recalculate_edit_costs_and_risks(
            db,
            draft,
            ingredient,
            supplier,
            edited_transfer_qty=edited_transfer_qty,
            edited_po_qty=edited_po_qty,
            confirm_override=payload.confirm_override,
        )
    except ApiError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal mengevaluasi risiko penyesuaian draf HITL di database.",
        ) from exc

    risk_reasons: list[dict[str, Any]] = calc["risk_reasons"]
    is_override = bool(risk_reasons)
    waste_warning = any(
        item["code"] == "WASTE_SHELF_LIFE_EXCEEDED" for item in risk_reasons
    )
    effective_source_branch_id = (
        draft.source_branch_id if edited_transfer_qty > ZERO_DECIMAL else None
    )
    effective_locked_batch_id = (
        draft.locked_batch_id if edited_transfer_qty > ZERO_DECIMAL else None
    )

    next_badges = [
        badge
        for badge in (draft.badges or [])
        if badge not in ("PENDING_APPROVAL", "WASTE_RISK_WARNING")
    ]
    if waste_warning:
        next_badges.append("WASTE_RISK_WARNING")
    if is_override and "MANUAL_OVERRIDE" not in next_badges:
        next_badges.append("MANUAL_OVERRIDE")

    field_updates: dict[str, Any] = {
        "source_branch_id": effective_source_branch_id,
        "locked_batch_id": effective_locked_batch_id,
        "proposed_transfer_qty": edited_transfer_qty,
        "estimated_transfer_cost_idr": calc["new_transfer_cost_idr"],
        "saved_waste_value_idr": calc["new_saved_waste_value_idr"],
        "proposed_supplier_id": effective_supplier_id,
        "proposed_po_qty": edited_po_qty,
        "estimated_po_cost_idr": calc["new_po_cost_idr"],
        "waste_risk_warning": waste_warning,
    }
    extra_metadata: dict[str, Any] = {
        "original_source_branch_id": draft.source_branch_id,
        "original_locked_batch_id": draft.locked_batch_id,
        "original_transfer_qty": float(draft.proposed_transfer_qty),
        "edited_transfer_qty": float(edited_transfer_qty),
        "original_po_qty": float(draft.proposed_po_qty),
        "edited_po_qty": float(edited_po_qty),
        "original_supplier_id": draft.proposed_supplier_id,
        "edited_supplier_id": effective_supplier_id,
        "original_total_cost_idr": float(calc["original_total_cost_idr"]),
        "new_total_cost_idr": float(calc["new_total_cost_idr"]),
        "max_consumable_qty": float(calc["max_consumable_qty"]),
        "risk_reasons": risk_reasons,
    }

    return _finalize_hitl_approval_transaction(
        db,
        draft,
        idempotency_key=idempotency_key,
        target_status="MANUAL_OVERRIDE" if is_override else "APPROVED",
        event_type=MANUAL_OVERRIDE_EVENT_TYPE if is_override else APPROVED_EVENT_TYPE,
        manual_override=is_override,
        updated_badges=next_badges,
        field_updates=field_updates,
        extra_metadata=extra_metadata,
    )


def _reject_and_schedule_replan(
    db: Session,
    draft: HitlQueue,
    payload: HitlRejectRequest,
    *,
    session_token: str,
) -> HitlRejectResponse:
    """Reject draft (attempt 1 or 2) and schedule a deterministic agent re-plan run."""
    quota_decision = acquire_agent_run_quota(
        db=db,
        session_token=session_token,
        commit=False,
    )
    current_status = draft.status
    next_reject_count = draft.reject_count + 1
    rejected_badges = [
        badge for badge in (draft.badges or []) if badge != "PENDING_APPROVAL"
    ]
    update_res = db.execute(
        update(HitlQueue)
        .where(
            HitlQueue.draft_id == draft.draft_id,
            HitlQueue.status == "PENDING_APPROVAL",
        )
        .values(status="REJECTED", badges=rejected_badges)
    )
    if (update_res.rowcount or 0) != 1:
        _raise_draft_not_pending(draft.draft_id, current_status)
    db.refresh(draft)

    replan_request, _ = _build_replan_context(
        db,
        draft,
        reject_feedback=payload.reject_reason,
    )
    replan_run = create_agent_run(
        session_token=session_token,
        request=replan_request,
        mode=quota_decision.mode,
        db=db,
        commit=False,
        initial_reject_count=next_reject_count,
        avoid_supplier_id=payload.avoid_supplier_id,
        avoid_source_branch_id=payload.avoid_source_branch_id,
        prefer_fastest_lead_time=payload.prefer_fastest_lead_time,
    )

    audit_log = AuditLog(
        event_type=REJECTED_EVENT_TYPE,
        actor_role=MANAGER_ACTOR_ROLE,
        summary=(
            f"Manajer menolak draf HITL {draft.draft_id} (revisi ke-{next_reject_count} "
            f"dari {MAX_AGENT_REPLAN_REJECTS}): {payload.reject_reason}"
        ),
        snapshot_timestamp=ensure_utc(draft.snapshot_timestamp),
        idempotency_key=None,
        manual_override=False,
        reject_reason=payload.reject_reason,
        metadata_json={
            "draft_id": str(draft.draft_id),
            "replan_run_id": str(replan_run.run_id),
            "reject_count": next_reject_count,
            "avoid_supplier_id": payload.avoid_supplier_id,
            "avoid_source_branch_id": payload.avoid_source_branch_id,
            "prefer_fastest_lead_time": payload.prefer_fastest_lead_time,
        },
    )
    db.add(audit_log)
    enriched = _enrich_drafts(db, [draft])[0]
    db.commit()
    db.refresh(audit_log)

    return HitlRejectResponse(
        draft=enriched,
        audit_log_id=audit_log.id,
        reject_count=next_reject_count,
        manual_adjustment_required=False,
        replan_run_id=replan_run.run_id,
        stream_url=f"/api/agent/runs/{replan_run.run_id}/stream",
        mode=replan_run.mode,
        replay_reason=quota_decision.replay_reason,
        quota_status=quota_decision.quota_status,
        message=(
            f"Draf ditolak dan evaluasi ulang agen ke-{next_reject_count} "
            "siap dijalankan via SSE."
        ),
    )


def _reject_at_replan_limit(
    db: Session,
    draft: HitlQueue,
    payload: HitlRejectRequest,
) -> HitlRejectResponse:
    """Handle 3rd rejection (RULE-08): stop agent re-plan and unlock manual edit mode."""
    current_status = draft.status
    next_status = "REJECTED" if payload.close_permanently else "PENDING_APPROVAL"
    next_badges = (
        [badge for badge in (draft.badges or []) if badge != "PENDING_APPROVAL"]
        if payload.close_permanently
        else list(draft.badges or [])
    )
    update_res = db.execute(
        update(HitlQueue)
        .where(
            HitlQueue.draft_id == draft.draft_id,
            HitlQueue.status == "PENDING_APPROVAL",
        )
        .values(
            status=next_status,
            reject_count=MAX_RECORDED_REJECT_COUNT,
            badges=next_badges,
        )
    )
    if (update_res.rowcount or 0) != 1:
        _raise_draft_not_pending(draft.draft_id, current_status)
    db.refresh(draft)

    audit_log = AuditLog(
        event_type=REJECT_LIMIT_EVENT_TYPE,
        actor_role=MANAGER_ACTOR_ROLE,
        summary=(
            f"Batas maksimal {MAX_AGENT_REPLAN_REJECTS}x re-plan agen tercapai pada "
            f"draf HITL {draft.draft_id}; dialihkan ke mode penyesuaian manual: "
            f"{payload.reject_reason}"
        ),
        snapshot_timestamp=ensure_utc(draft.snapshot_timestamp),
        idempotency_key=None,
        manual_override=False,
        reject_reason=payload.reject_reason,
        metadata_json={
            "draft_id": str(draft.draft_id),
            "reject_count": MAX_RECORDED_REJECT_COUNT,
            "manual_adjustment_required": True,
            "close_permanently": payload.close_permanently,
        },
    )
    db.add(audit_log)
    enriched = _enrich_drafts(db, [draft])[0]
    db.commit()
    db.refresh(audit_log)

    return HitlRejectResponse(
        draft=enriched,
        audit_log_id=audit_log.id,
        reject_count=MAX_RECORDED_REJECT_COUNT,
        manual_adjustment_required=True,
        replan_run_id=None,
        stream_url=None,
        mode=None,
        message=(
            "Draf ditutup secara permanen setelah batas revisi agen tercapai."
            if payload.close_permanently
            else (
                "Batas re-plan agen (2x) telah tercapai. Silakan lakukan "
                "penyesuaian manual langsung melalui Edit & Approve."
            )
        ),
    )


def reject_hitl_draft(
    db: Session,
    draft_id: uuid.UUID,
    payload: HitlRejectRequest,
    *,
    session_token: str,
) -> HitlRejectResponse:
    """Reject a PENDING_APPROVAL draft, triggering deterministic re-plan up to 2 times."""
    try:
        draft = db.get(HitlQueue, draft_id)
        if draft is None:
            raise ApiError(
                status_code=404,
                code="HITL_DRAFT_NOT_FOUND",
                message=f"Draf HITL '{draft_id}' tidak ditemukan.",
            )
        if draft.status != "PENDING_APPROVAL":
            _raise_draft_not_pending(draft.draft_id, draft.status)

        if (
            payload.avoid_supplier_id is not None
            and db.get(Supplier, payload.avoid_supplier_id) is None
        ):
            raise ApiError(
                status_code=404,
                code="SUPPLIER_NOT_FOUND",
                message=f"Pemasok '{payload.avoid_supplier_id}' tidak ditemukan.",
            )
        if (
            payload.avoid_source_branch_id is not None
            and db.get(Branch, payload.avoid_source_branch_id) is None
        ):
            raise ApiError(
                status_code=404,
                code="BRANCH_NOT_FOUND",
                message=f"Cabang '{payload.avoid_source_branch_id}' tidak ditemukan.",
            )

        if draft.reject_count < MAX_AGENT_REPLAN_REJECTS:
            return _reject_and_schedule_replan(
                db, draft, payload, session_token=session_token
            )
        return _reject_at_replan_limit(db, draft, payload)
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
            message="Gagal memproses penolakan draf HITL di database. Silakan coba lagi.",
        ) from exc


# ---------------------------------------------------------------------------
# Demo Simulation Reset Orchestration (FR-03, RULE-03, RULE-12)
# ---------------------------------------------------------------------------


def execute_demo_reset(db: Session) -> DemoResetResponse:
    """Guard active SSE runs, wipe & reseed all tables atomically, then clear RAM mirror."""
    try:
        if has_active_agent_run(db=db):
            raise ApiError(
                status_code=409,
                code="AGENT_RUN_IN_PROGRESS",
                message=(
                    "Simulasi agen AI masih berjalan. Tunggu hingga selesai sebelum "
                    "mereset data simulasi."
                ),
            )
        counts_dict = reset_simulation_data(db)
    except ApiError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal mereset data simulasi di database. Silakan coba lagi.",
        ) from exc

    # Clear in-memory agent runs only after DB commit; demo_sessions & daily_quota_usage stay intact.
    clear_agent_runs()

    return DemoResetResponse(
        message="Seluruh data simulasi berhasil dipulihkan ke kondisi awal bersih.",
        reset_at=datetime.now(timezone.utc),  # noqa: UP017 — Python 3.10 compatibility
        counts=ResetCounts(**counts_dict),
    )
