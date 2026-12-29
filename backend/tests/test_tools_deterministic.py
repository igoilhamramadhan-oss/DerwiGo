"""Unit tests for the 5 deterministic stock & procurement tools (Issue #8 / E1-S3).

Covers FR-05, FR-06, RULE-04 (FEFO anti-waste transfer priority),
RULE-05 (shelf-life cap vs MOQ & WASTE_RISK_WARNING), and RULE-06 (HITL staging only).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import (
    Batch,
    Branch,
    HitlQueue,
    Ingredient,
    PurchaseOrder,
    Supplier,
    TransferTicket,
)
from backend.app.tools import (
    CRITICAL_SHELF_LIFE_HOURS,
    MIN_TRANSFER_SHELF_LIFE_HOURS,
    PROJECTION_WINDOW_HOURS,
    SALES_LOOKBACK_HOURS,
    SCENARIO_PRESETS,
    TOOL_SEQUENCE,
    TRANSFER_TRAVEL_HOURS,
    RunContext,
    audit_inventory_and_pos,
    calculate_effective_unit_price,
    calculate_shelf_life_procurement,
    compare_supplier_catalog,
    evaluate_internal_transfer,
    stage_operational_drafts,
)


def _make_context(
    scenario_code: str = "DEMAND_SPIKE_DELAY",
    branch_id: str | None = None,
    ingredient_id: str | None = None,
    demand_multiplier: Decimal | None = None,
    replay_mode: bool = False,
) -> RunContext:
    preset = SCENARIO_PRESETS[scenario_code]
    return RunContext(
        run_id=uuid.uuid4(),
        scenario_code=scenario_code,
        target_branch_id=branch_id or preset.default_branch_id,
        target_ingredient_id=ingredient_id or preset.default_ingredient_id,
        demand_multiplier=demand_multiplier or preset.default_multiplier,
        overlay=preset,
        replay_mode=replay_mode,
    )


def test_business_constants_and_tool_sequence_match_spec() -> None:
    assert TRANSFER_TRAVEL_HOURS == 2
    assert PROJECTION_WINDOW_HOURS == 24
    assert CRITICAL_SHELF_LIFE_HOURS == 12
    assert MIN_TRANSFER_SHELF_LIFE_HOURS == 14
    assert SALES_LOOKBACK_HOURS == 24
    assert TOOL_SEQUENCE == (
        "audit_inventory_and_pos",
        "evaluate_internal_transfer",
        "compare_supplier_catalog",
        "calculate_shelf_life_procurement",
        "stage_operational_drafts",
    )


def test_audit_inventory_and_pos_computes_burn_rate_fefo_and_decimal_precision(
    seeded_db: Session,
) -> None:
    ctx = _make_context("DEMAND_SPIKE_DELAY")
    output = audit_inventory_and_pos(seeded_db, ctx)

    assert ctx.snapshot_timestamp is not None
    assert ctx.snapshot_timestamp.tzinfo is not None
    assert output["burn_rate_source"] == "SALES_LOG_24H"
    # Baseline CBG-A Salmon: 4.20 + 3.80 = 8.00 kg in 24h; x2.0 -> exactly 16.00 (no 15.99 drift)
    assert Decimal(str(output["projected_demand_24h"])) == Decimal("16.00")
    assert ctx.net_deficit_qty == Decimal("18.00")  # 16.00 + 5.00 safety - 3.00 stock
    # Batches across branches must be sorted FEFO (expires_at ASC)
    hours_list = [batch["hours_to_expiry"] for batch in output["fefo_batches"]]
    assert hours_list == sorted(hours_list)


def test_audit_inventory_and_pos_handles_zero_and_single_sales_log_safely(
    seeded_db: Session,
) -> None:
    # Zero sales logs for BHM-SELADA at CBG-A -> deterministic safety_stock / 24 fallback
    ctx_zero = _make_context(
        scenario_code="CUSTOM",
        branch_id="CBG-A",
        ingredient_id="BHM-SELADA",
        demand_multiplier=Decimal("1.00"),
    )
    out_zero = audit_inventory_and_pos(seeded_db, ctx_zero)
    assert out_zero["burn_rate_source"] == "SAFETY_STOCK_FALLBACK"
    assert Decimal(str(out_zero["projected_demand_24h"])) == Decimal("3.50")
    assert ctx_zero.net_deficit_qty == Decimal("7.00")  # 3.50 + 3.50 safety - 0.00 stock

    # Single sales log for BHM-SALMON at CBG-B (1.50 kg) -> must NOT raise ZeroDivisionError
    ctx_single = _make_context(
        scenario_code="CUSTOM",
        branch_id="CBG-B",
        ingredient_id="BHM-SALMON",
        demand_multiplier=Decimal("1.00"),
    )
    out_single = audit_inventory_and_pos(seeded_db, ctx_single)
    assert out_single["burn_rate_source"] == "SALES_LOG_24H"
    assert Decimal(str(out_single["projected_demand_24h"])) == Decimal("1.50")
    assert ctx_single.net_deficit_qty == Decimal("0.00")


def test_evaluate_internal_transfer_selects_fefo_donor_cbg_b_to_cbg_a(
    seeded_db: Session,
) -> None:
    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    output = evaluate_internal_transfer(seeded_db, ctx)

    assert output["transfer_feasible"] is True
    assert ctx.source_branch_id == "CBG-B"
    assert ctx.locked_batch_id == "BATCH-B-SLM-01"
    # CBG-B has 14.00 kg; reserve safety (5.00) + donor 24h sales (1.50) = 6.50 -> 7.50 transferable
    assert ctx.proposed_transfer_qty == Decimal("7.50")
    assert ctx.estimated_transfer_cost_idr == Decimal("25000.00")
    assert ctx.saved_waste_value_idr == Decimal("1387500.00")
    assert ctx.saved_waste_value_idr > ctx.estimated_transfer_cost_idr


def test_evaluate_internal_transfer_rejects_when_expiry_at_or_below_14_hours(
    seeded_db: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017 — Python 3.10 compatibility
    for batch_id in ("BATCH-B-SLM-01", "BATCH-C-SLM-01"):
        batch = seeded_db.get(Batch, batch_id)
        assert batch is not None
        batch.expires_at = now + timedelta(hours=14)
    seeded_db.commit()

    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    output = evaluate_internal_transfer(seeded_db, ctx)

    assert output["transfer_feasible"] is False
    assert ctx.source_branch_id is None
    assert ctx.locked_batch_id is None
    assert ctx.proposed_transfer_qty == Decimal("0.00")


def test_evaluate_internal_transfer_rejects_when_donor_below_safety_stock(
    seeded_db: Session,
) -> None:
    for batch_id in ("BATCH-B-SLM-01", "BATCH-C-SLM-01"):
        batch = seeded_db.get(Batch, batch_id)
        assert batch is not None
        batch.remaining_qty = Decimal("5.00")  # At safety stock -> zero surplus
    seeded_db.commit()

    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    output = evaluate_internal_transfer(seeded_db, ctx)

    assert output["transfer_feasible"] is False
    assert ctx.proposed_transfer_qty == Decimal("0.00")


def test_evaluate_internal_transfer_rejects_when_transfer_cost_not_below_saved_value(
    seeded_db: Session,
) -> None:
    for branch_id in ("CBG-B", "CBG-C"):
        branch = seeded_db.get(Branch, branch_id)
        assert branch is not None
        branch.transfer_cost_base_idr = Decimal("5000000.00")
    seeded_db.commit()

    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    output = evaluate_internal_transfer(seeded_db, ctx)

    assert output["transfer_feasible"] is False
    assert ctx.proposed_transfer_qty == Decimal("0.00")


def test_compare_supplier_catalog_computes_effective_price_and_overlay(
    seeded_db: Session,
) -> None:
    salmon = seeded_db.get(Ingredient, "BHM-SALMON")
    backup = seeded_db.get(Supplier, "SUP-BACKUP")
    assert salmon is not None and backup is not None
    assert calculate_effective_unit_price(backup, salmon) == Decimal("218300.00")

    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    output = compare_supplier_catalog(seeded_db, ctx)

    by_id = {offer["supplier_id"]: offer for offer in output["offers"]}
    assert by_id["SUP-PRIMARY"]["status"] == "delayed"
    assert Decimal(str(by_id["SUP-PRIMARY"]["effective_unit_price_idr"])) == Decimal("185000.00")
    assert by_id["SUP-BACKUP"]["status"] == "available"
    assert Decimal(str(by_id["SUP-BACKUP"]["effective_unit_price_idr"])) == Decimal("218300.00")
    assert by_id["SUP-EMERGENCY"]["status"] == "available"
    assert Decimal(str(by_id["SUP-EMERGENCY"]["effective_unit_price_idr"])) == Decimal("249750.00")


def test_procurement_demand_spike_delay_skips_delayed_primary_and_picks_backup(
    seeded_db: Session,
) -> None:
    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    evaluate_internal_transfer(seeded_db, ctx)
    compare_supplier_catalog(seeded_db, ctx)
    output = calculate_shelf_life_procurement(seeded_db, ctx)

    # Net deficit 18.00 - transfer 7.50 = 10.50; SUP-PRIMARY delayed -> pick SUP-BACKUP (MOQ 5)
    assert Decimal(str(output["remaining_deficit_qty"])) == Decimal("10.50")
    assert ctx.proposed_supplier_id == "SUP-BACKUP"
    assert ctx.proposed_po_qty == Decimal("10.50")
    assert ctx.estimated_po_cost_idr == Decimal("2292150.00")
    assert ctx.waste_risk_warning is False


def test_procurement_expiry_surplus_rescue_uses_zero_moq_without_waste_warning(
    seeded_db: Session,
) -> None:
    ctx = _make_context("EXPIRY_SURPLUS_RESCUE")
    audit_inventory_and_pos(seeded_db, ctx)
    evaluate_internal_transfer(seeded_db, ctx)
    compare_supplier_catalog(seeded_db, ctx)
    output = calculate_shelf_life_procurement(seeded_db, ctx)

    # 1.0x multiplier -> net deficit 10.00 - transfer 7.50 = 2.50 (< MOQ 5 & 10)
    # RULE-05: choose zero-MOQ SUP-EMERGENCY with waste_risk_warning = False
    assert Decimal(str(output["remaining_deficit_qty"])) == Decimal("2.50")
    assert ctx.proposed_supplier_id == "SUP-EMERGENCY"
    assert ctx.proposed_po_qty == Decimal("2.50")
    assert ctx.waste_risk_warning is False


def test_procurement_moq_waste_trap_triggers_waste_risk_warning(
    seeded_db: Session,
) -> None:
    ctx = _make_context("MOQ_WASTE_TRAP")
    audit_inventory_and_pos(seeded_db, ctx)
    evaluate_internal_transfer(seeded_db, ctx)
    compare_supplier_catalog(seeded_db, ctx)
    output = calculate_shelf_life_procurement(seeded_db, ctx)

    # SUP-EMERGENCY unavailable -> forced smallest available MOQ (SUP-BACKUP MOQ 5.00)
    assert Decimal(str(output["remaining_deficit_qty"])) == Decimal("2.50")
    assert ctx.proposed_supplier_id == "SUP-BACKUP"
    assert ctx.proposed_po_qty == Decimal("5.00")
    assert ctx.waste_risk_warning is True


def test_procurement_handles_empty_available_suppliers_without_value_error(
    seeded_db: Session,
) -> None:
    for supplier in seeded_db.scalars(select(Supplier)).all():
        seeded_db.delete(supplier)
    seeded_db.commit()

    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    evaluate_internal_transfer(seeded_db, ctx)
    compare_supplier_catalog(seeded_db, ctx)
    output = calculate_shelf_life_procurement(seeded_db, ctx)

    assert output["available_supplier_count"] == 0
    assert ctx.proposed_supplier_id is None
    assert ctx.proposed_po_qty == Decimal("0.00")
    assert ctx.estimated_po_cost_idr == Decimal("0.00")
    assert ctx.waste_risk_warning is True


def test_procurement_caps_order_by_shelf_life_consumption_capacity(
    seeded_db: Session,
) -> None:
    salmon = seeded_db.get(Ingredient, "BHM-SALMON")
    assert salmon is not None
    salmon.default_shelf_life_hours = 12  # max_consumable at 16/24 kg/h = 8.00 kg (< 10.50)
    seeded_db.commit()

    ctx = _make_context("DEMAND_SPIKE_DELAY")
    audit_inventory_and_pos(seeded_db, ctx)
    evaluate_internal_transfer(seeded_db, ctx)
    compare_supplier_catalog(seeded_db, ctx)
    output = calculate_shelf_life_procurement(seeded_db, ctx)

    assert output["shelf_life_capped"] is True
    assert ctx.proposed_po_qty == Decimal("8.00")
    assert ctx.proposed_supplier_id == "SUP-BACKUP"
    assert ctx.waste_risk_warning is False


def test_stage_operational_drafts_writes_only_hitl_queue_pending_approval(
    seeded_db: Session,
) -> None:
    batches_before = {
        b.batch_id: b.remaining_qty for b in seeded_db.scalars(select(Batch)).all()
    }
    ctx = _make_context("MOQ_WASTE_TRAP", replay_mode=True)
    audit_inventory_and_pos(seeded_db, ctx)
    evaluate_internal_transfer(seeded_db, ctx)
    compare_supplier_catalog(seeded_db, ctx)
    calculate_shelf_life_procurement(seeded_db, ctx)
    staged = stage_operational_drafts(
        seeded_db,
        ctx,
        reasoning_summary="Transfer FEFO CBG-B 7.5 kg + PO SUP-BACKUP 5 kg dengan peringatan waste.",
    )

    draft_id = uuid.UUID(str(staged["draft_id"]))
    draft = seeded_db.get(HitlQueue, draft_id)
    assert draft is not None
    assert int(seeded_db.scalar(select(func.count()).select_from(HitlQueue)) or 0) == 1
    assert draft.status == "PENDING_APPROVAL"
    assert draft.run_id == ctx.run_id
    assert draft.source_branch_id == "CBG-B"
    assert draft.locked_batch_id == "BATCH-B-SLM-01"
    assert draft.proposed_transfer_qty == Decimal("7.50")
    assert draft.proposed_po_qty == Decimal("5.00")
    assert draft.waste_risk_warning is True
    assert "PENDING_APPROVAL" in draft.badges
    assert "EXPIRING_SOON" in draft.badges
    assert "WASTE_RISK_WARNING" in draft.badges
    assert "REPLAY_MODE" in draft.badges

    # RULE-06 Hard-Block: zero mutations to batches, transfer_tickets, or purchase_orders
    batches_after = {
        b.batch_id: b.remaining_qty for b in seeded_db.scalars(select(Batch)).all()
    }
    assert batches_after == batches_before
    assert int(seeded_db.scalar(select(func.count()).select_from(TransferTicket)) or 0) == 0
    assert int(seeded_db.scalar(select(func.count()).select_from(PurchaseOrder)) or 0) == 0
