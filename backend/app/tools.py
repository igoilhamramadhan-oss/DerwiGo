"""5 deterministic stock & procurement calculation tools for DerwiGo (Issue #8 / E1-S3).

All numeric calculations (burn rate, FEFO transfer priority, supplier effective price,
shelf-life consumption cap vs MOQ, and HITL staging) run purely in Python with Decimal
precision so LLM outputs never hallucinate operational figures (RULE-04, RULE-05, RULE-06).
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import Batch, Branch, HitlQueue, Ingredient, SalesLog, Supplier
from backend.app.schemas import AgentToolName, WhatIfRequest

# Explicit business rule constants (anti magic numbers — PRD RULE-04, RULE-05, RULE-09)
TRANSFER_TRAVEL_HOURS = 2
PROJECTION_WINDOW_HOURS = 24
CRITICAL_SHELF_LIFE_HOURS = 12
MIN_TRANSFER_SHELF_LIFE_HOURS = CRITICAL_SHELF_LIFE_HOURS + TRANSFER_TRAVEL_HOURS
SALES_LOOKBACK_HOURS = 24
EXPIRING_SOON_THRESHOLD_HOURS = 36
DEFAULT_SHELF_LIFE_HOURS = 48
MAX_RECORDED_REJECT_COUNT = 3

TWO_DP = Decimal("0.01")
ZERO = Decimal("0.00")

TOOL_SEQUENCE: tuple[AgentToolName, ...] = (
    "audit_inventory_and_pos",
    "evaluate_internal_transfer",
    "compare_supplier_catalog",
    "calculate_shelf_life_procurement",
    "stage_operational_drafts",
)


def round_decimal(value: Decimal) -> Decimal:
    """Round a Decimal cleanly to 2 decimal places using standard half-up rounding."""
    return value.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017 — Python 3.10 compatibility


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize both timezone-aware (Postgres) and naive (SQLite test) datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)  # noqa: UP017 — Python 3.10 compatibility
    return dt.astimezone(timezone.utc)  # noqa: UP017 — Python 3.10 compatibility


@dataclass(frozen=True)
class ScenarioOverlay:
    """Read-only simulation parameters for What-If presets (never mutates DB tables)."""

    scenario_code: str
    default_branch_id: str
    default_ingredient_id: str
    default_multiplier: Decimal
    delayed_tiers: frozenset[str] = field(default_factory=frozenset)
    unavailable_tiers: frozenset[str] = field(default_factory=frozenset)
    description: str = ""


SCENARIO_PRESETS: dict[str, ScenarioOverlay] = {
    "DEMAND_SPIKE_DELAY": ScenarioOverlay(
        scenario_code="DEMAND_SPIKE_DELAY",
        default_branch_id="CBG-A",
        default_ingredient_id="BHM-SALMON",
        default_multiplier=Decimal("2.00"),
        delayed_tiers=frozenset({"PRIMARY"}),
        description=(
            "Lonjakan permintaan 2x di Cabang Kemang dengan simulasi keterlambatan "
            "pemasok utama (PRIMARY) serta surplus Salmon di Cabang Senopati."
        ),
    ),
    "EXPIRY_SURPLUS_RESCUE": ScenarioOverlay(
        scenario_code="EXPIRY_SURPLUS_RESCUE",
        default_branch_id="CBG-A",
        default_ingredient_id="BHM-SALMON",
        default_multiplier=Decimal("1.00"),
        description=(
            "Penyelamatan surplus batch FEFO mendekati kedaluwarsa sebelum membeli "
            "sisa defisit kecil ke pemasok tanpa MOQ."
        ),
    ),
    "MOQ_WASTE_TRAP": ScenarioOverlay(
        scenario_code="MOQ_WASTE_TRAP",
        default_branch_id="CBG-A",
        default_ingredient_id="BHM-SALMON",
        default_multiplier=Decimal("1.00"),
        unavailable_tiers=frozenset({"EMERGENCY"}),
        description=(
            "Simulasi pemasok darurat tanpa MOQ sedang tidak tersedia sehingga sisa "
            "defisit kecil terpaksa menabrak MOQ minimum (memicu WASTE_RISK_WARNING)."
        ),
    ),
    "CUSTOM": ScenarioOverlay(
        scenario_code="CUSTOM",
        default_branch_id="CBG-A",
        default_ingredient_id="BHM-SALMON",
        default_multiplier=Decimal("2.00"),
        description="Evaluasi kustom murni membaca kondisi database tanpa overlay pemasok.",
    ),
}


@dataclass
class RunContext:
    """Server-side numeric state passed across the 5 deterministic tools.

    Keeping all Decimal figures inside this Python context guarantees Gemini cannot
    alter or hallucinate quantities, costs, or risk flags between tool calls.
    """

    run_id: uuid.UUID
    scenario_code: str
    target_branch_id: str
    target_ingredient_id: str
    demand_multiplier: Decimal
    overlay: ScenarioOverlay
    replay_mode: bool = False
    reject_feedback: str | None = None
    initial_reject_count: int = 0
    avoid_supplier_id: str | None = None
    avoid_source_branch_id: str | None = None
    prefer_fastest_lead_time: bool = False

    # Populated by Tool 1: audit_inventory_and_pos
    snapshot_timestamp: datetime | None = None
    ingredient_name: str = ""
    ingredient_unit: str = ""
    unit_cost_idr: Decimal = ZERO
    safety_stock_qty: Decimal = ZERO
    default_shelf_life_hours: int = DEFAULT_SHELF_LIFE_HOURS
    burn_rate_source: str = ""
    base_burn_rate_per_hour: Decimal = ZERO
    effective_burn_rate_per_hour: Decimal = ZERO
    projected_demand_24h: Decimal = ZERO
    current_valid_stock_qty: Decimal = ZERO
    net_deficit_qty: Decimal = ZERO
    target_earliest_hours_to_expiry: Decimal | None = None

    # Populated by Tool 2: evaluate_internal_transfer
    source_branch_id: str | None = None
    locked_batch_id: str | None = None
    locked_batch_hours_to_expiry: Decimal | None = None
    proposed_transfer_qty: Decimal = ZERO
    estimated_transfer_cost_idr: Decimal = ZERO
    saved_waste_value_idr: Decimal = ZERO

    # Populated by Tool 3: compare_supplier_catalog
    supplier_offers: list[dict[str, Any]] = field(default_factory=list)

    # Populated by Tool 4: calculate_shelf_life_procurement
    proposed_supplier_id: str | None = None
    proposed_po_qty: Decimal = ZERO
    estimated_po_cost_idr: Decimal = ZERO
    waste_risk_warning: bool = False
    shelf_life_capped: bool = False

    # Populated by Tool 5: stage_operational_drafts
    draft_id: uuid.UUID | None = None
    reasoning_summary: str = ""


def resolve_what_if_params(
    request: WhatIfRequest,
) -> tuple[str, str, Decimal, ScenarioOverlay]:
    """Resolve effective branch, ingredient, multiplier, and overlay from WhatIfRequest."""
    overlay = SCENARIO_PRESETS[request.scenario_code]
    branch_id = (
        request.target_branch_id.strip()
        if request.target_branch_id and request.target_branch_id.strip()
        else overlay.default_branch_id
    )
    ingredient_id = (
        request.target_ingredient_id.strip()
        if request.target_ingredient_id and request.target_ingredient_id.strip()
        else overlay.default_ingredient_id
    )
    multiplier = (
        round_decimal(Decimal(str(request.demand_multiplier)))
        if request.demand_multiplier is not None
        else overlay.default_multiplier
    )
    return branch_id, ingredient_id, multiplier, overlay


def calculate_effective_unit_price(
    supplier: Supplier,
    ingredient: Ingredient | None,
) -> Decimal:
    """Compute effective unit price (shared by Tool 3 and GET /api/suppliers)."""
    if supplier.unit_price_idr > ZERO:
        return round_decimal(supplier.unit_price_idr)
    if ingredient is not None:
        return round_decimal(ingredient.unit_cost_idr * supplier.price_multiplier)
    return ZERO


def _sum_recent_sales_by_branch(
    session: Session,
    ingredient_id: str,
    since_utc: datetime,
) -> dict[str, Decimal]:
    """Aggregate 24h sales quantities per branch in a single query (avoids N+1)."""
    logs = session.scalars(
        select(SalesLog).where(SalesLog.ingredient_id == ingredient_id)
    ).all()
    totals: dict[str, Decimal] = {}
    for row in logs:
        if _ensure_utc(row.recorded_at) >= since_utc:
            totals[row.branch_id] = totals.get(row.branch_id, ZERO) + row.qty_used
    return totals


def compute_branch_burn_rate_per_hour(
    session: Session,
    branch_id: str,
    ingredient: Ingredient,
    now: datetime,
) -> tuple[Decimal, Decimal, str]:
    """Compute base 24h demand & hourly burn rate (shared by Tool 1 and HITL risk check)."""
    cutoff = now - timedelta(hours=SALES_LOOKBACK_HOURS)
    sales_by_branch = _sum_recent_sales_by_branch(session, ingredient.id, cutoff)
    target_sales_24h = sales_by_branch.get(branch_id, ZERO)
    if target_sales_24h > ZERO:
        burn_rate_source = "SALES_LOG_24H"
        base_24h_demand = target_sales_24h
    else:
        burn_rate_source = "SAFETY_STOCK_FALLBACK"
        base_24h_demand = ingredient.safety_stock_qty

    base_burn_rate = base_24h_demand / Decimal(SALES_LOOKBACK_HOURS)
    return base_24h_demand, base_burn_rate, burn_rate_source


def audit_inventory_and_pos(session: Session, ctx: RunContext) -> dict[str, Any]:
    """Tool 1: Audit 24h POS burn rate, FEFO batches, and net deficit for target branch."""
    now = _utc_now()
    ctx.snapshot_timestamp = now

    branch = session.get(Branch, ctx.target_branch_id)
    ingredient = session.get(Ingredient, ctx.target_ingredient_id)
    if branch is None:
        raise ValueError(f"Cabang tidak ditemukan: {ctx.target_branch_id}")
    if ingredient is None:
        raise ValueError(f"Bahan baku tidak ditemukan: {ctx.target_ingredient_id}")

    ctx.ingredient_name = ingredient.name
    ctx.ingredient_unit = ingredient.unit
    ctx.unit_cost_idr = round_decimal(ingredient.unit_cost_idr)
    ctx.safety_stock_qty = round_decimal(ingredient.safety_stock_qty)
    ctx.default_shelf_life_hours = int(ingredient.default_shelf_life_hours)

    batches = list(
        session.scalars(
            select(Batch)
            .where(Batch.ingredient_id == ctx.target_ingredient_id)
            .order_by(Batch.expires_at.asc())
        ).all()
    )

    fefo_batches: list[dict[str, Any]] = []
    target_valid_stock = ZERO
    target_earliest_hours: Decimal | None = None

    for batch in batches:
        hours_left = Decimal(
            str((_ensure_utc(batch.expires_at) - now).total_seconds() / 3600.0)
        )
        rounded_hours = round_decimal(hours_left)
        is_valid = hours_left > ZERO and batch.remaining_qty > ZERO
        if batch.branch_id == ctx.target_branch_id and is_valid:
            target_valid_stock += batch.remaining_qty
            if target_earliest_hours is None or rounded_hours < target_earliest_hours:
                target_earliest_hours = rounded_hours

        fefo_batches.append(
            {
                "batch_id": batch.batch_id,
                "branch_id": batch.branch_id,
                "remaining_qty": float(round_decimal(batch.remaining_qty)),
                "hours_to_expiry": float(rounded_hours),
                "is_valid": is_valid,
            }
        )

    base_24h_demand, base_burn_rate, burn_rate_source = compute_branch_burn_rate_per_hour(
        session, ctx.target_branch_id, ingredient, now
    )
    ctx.burn_rate_source = burn_rate_source
    ctx.base_burn_rate_per_hour = base_burn_rate
    ctx.effective_burn_rate_per_hour = (
        ctx.base_burn_rate_per_hour * ctx.demand_multiplier
    )
    # Keep exact 24h precision when projection and lookback windows match
    if PROJECTION_WINDOW_HOURS == SALES_LOOKBACK_HOURS:
        ctx.projected_demand_24h = round_decimal(
            base_24h_demand * ctx.demand_multiplier
        )
    else:
        ctx.projected_demand_24h = round_decimal(
            ctx.effective_burn_rate_per_hour * Decimal(PROJECTION_WINDOW_HOURS)
        )
    ctx.current_valid_stock_qty = round_decimal(target_valid_stock)
    ctx.target_earliest_hours_to_expiry = target_earliest_hours

    raw_deficit = (
        ctx.projected_demand_24h + ctx.safety_stock_qty - ctx.current_valid_stock_qty
    )
    ctx.net_deficit_qty = round_decimal(max(ZERO, raw_deficit))

    return {
        "snapshot_timestamp": now.isoformat(),
        "target_branch_id": branch.id,
        "target_branch_name": branch.name,
        "ingredient_id": ingredient.id,
        "ingredient_name": ingredient.name,
        "unit": ingredient.unit,
        "burn_rate_source": ctx.burn_rate_source,
        "effective_burn_rate_per_hour": float(
            round_decimal(ctx.effective_burn_rate_per_hour)
        ),
        "projected_demand_24h": float(ctx.projected_demand_24h),
        "safety_stock_qty": float(ctx.safety_stock_qty),
        "current_valid_stock_qty": float(ctx.current_valid_stock_qty),
        "net_deficit_qty": float(ctx.net_deficit_qty),
        "fefo_batches": fefo_batches,
    }


def evaluate_internal_transfer(session: Session, ctx: RunContext) -> dict[str, Any]:
    """Tool 2: Select the earliest-expiring FEFO donor batch satisfying RULE-04."""
    ctx.source_branch_id = None
    ctx.locked_batch_id = None
    ctx.locked_batch_hours_to_expiry = None
    ctx.proposed_transfer_qty = ZERO
    ctx.estimated_transfer_cost_idr = ZERO
    ctx.saved_waste_value_idr = ZERO

    if ctx.net_deficit_qty <= ZERO:
        return {
            "transfer_feasible": False,
            "reason": "Cabang target tidak memiliki defisit bersih.",
            "proposed_transfer_qty": 0.0,
        }

    now = ctx.snapshot_timestamp or _utc_now()
    branches_by_id = {
        branch.id: branch for branch in session.scalars(select(Branch)).all()
    }
    donor_batches = list(
        session.scalars(
            select(Batch)
            .where(
                Batch.ingredient_id == ctx.target_ingredient_id,
                Batch.branch_id != ctx.target_branch_id,
            )
            .order_by(Batch.expires_at.asc())
        ).all()
    )
    sales_by_branch = _sum_recent_sales_by_branch(
        session,
        ctx.target_ingredient_id,
        now - timedelta(hours=SALES_LOOKBACK_HOURS),
    )

    donor_valid_stock: dict[str, Decimal] = {}
    for batch in donor_batches:
        hours_left = (_ensure_utc(batch.expires_at) - now).total_seconds() / 3600.0
        if hours_left > 0 and batch.remaining_qty > ZERO:
            donor_valid_stock[batch.branch_id] = (
                donor_valid_stock.get(batch.branch_id, ZERO) + batch.remaining_qty
            )

    rejected_reasons: list[str] = []
    for batch in donor_batches:
        if batch.remaining_qty <= ZERO:
            continue
        if ctx.avoid_source_branch_id and batch.branch_id == ctx.avoid_source_branch_id:
            rejected_reasons.append(
                f"{batch.batch_id}: cabang donor {batch.branch_id} dikecualikan oleh koreksi Manajer"
            )
            continue

        hours_left = Decimal(
            str((_ensure_utc(batch.expires_at) - now).total_seconds() / 3600.0)
        )
        rounded_hours = round_decimal(hours_left)
        if hours_left <= Decimal(MIN_TRANSFER_SHELF_LIFE_HOURS):
            rejected_reasons.append(
                f"{batch.batch_id}: sisa umur simpan {rounded_hours}j <= {MIN_TRANSFER_SHELF_LIFE_HOURS}j"
            )
            continue

        donor_sales_24h = sales_by_branch.get(batch.branch_id, ZERO)
        donor_surplus = round_decimal(
            donor_valid_stock.get(batch.branch_id, ZERO)
            - ctx.safety_stock_qty
            - donor_sales_24h
        )
        if donor_surplus <= ZERO:
            rejected_reasons.append(
                f"{batch.batch_id}: stok donor tidak melampaui safety stock + konsumsi 24j"
            )
            continue

        donor_branch = branches_by_id.get(batch.branch_id)
        if donor_branch is None:
            continue

        transfer_qty = round_decimal(
            min(batch.remaining_qty, donor_surplus, ctx.net_deficit_qty)
        )
        saved_waste_value = round_decimal(transfer_qty * ctx.unit_cost_idr)
        transfer_cost = round_decimal(donor_branch.transfer_cost_base_idr)
        if saved_waste_value <= transfer_cost:
            rejected_reasons.append(
                f"{batch.batch_id}: biaya kirim Rp {transfer_cost} >= nilai bahan diselamatkan Rp {saved_waste_value}"
            )
            continue

        # Lock first FEFO candidate passing all 3 RULE-04 guards
        ctx.source_branch_id = batch.branch_id
        ctx.locked_batch_id = batch.batch_id
        ctx.locked_batch_hours_to_expiry = rounded_hours
        ctx.proposed_transfer_qty = transfer_qty
        ctx.estimated_transfer_cost_idr = transfer_cost
        ctx.saved_waste_value_idr = saved_waste_value

        return {
            "transfer_feasible": True,
            "source_branch_id": batch.branch_id,
            "source_branch_name": donor_branch.name,
            "locked_batch_id": batch.batch_id,
            "hours_to_expiry": float(rounded_hours),
            "proposed_transfer_qty": float(transfer_qty),
            "estimated_transfer_cost_idr": float(transfer_cost),
            "saved_waste_value_idr": float(saved_waste_value),
        }

    return {
        "transfer_feasible": False,
        "reason": "; ".join(rejected_reasons)
        or "Tidak ada batch donor yang memenuhi syarat FEFO RULE-04.",
        "proposed_transfer_qty": 0.0,
    }


def compare_supplier_catalog(session: Session, ctx: RunContext) -> dict[str, Any]:
    """Tool 3: Load Mock Supplier catalog, effective prices, and scenario availability."""
    ingredient = session.get(Ingredient, ctx.target_ingredient_id)
    suppliers = list(
        session.scalars(
            select(Supplier)
            .where(
                (Supplier.ingredient_id == ctx.target_ingredient_id)
                | (Supplier.ingredient_id.is_(None))
            )
            .order_by(Supplier.id.asc())
        ).all()
    )

    offers: list[dict[str, Any]] = []
    for supplier in suppliers:
        effective_price = calculate_effective_unit_price(supplier, ingredient)
        if ctx.avoid_supplier_id and supplier.id == ctx.avoid_supplier_id:
            availability = "excluded"
        elif supplier.tier in ctx.overlay.unavailable_tiers:
            availability = "unavailable"
        elif supplier.tier in ctx.overlay.delayed_tiers:
            availability = "delayed"
        else:
            availability = "available"

        offers.append(
            {
                "supplier_id": supplier.id,
                "name": supplier.name,
                "tier": supplier.tier,
                "effective_unit_price_idr": float(effective_price),
                "price_multiplier": float(round_decimal(supplier.price_multiplier)),
                "moq_qty": float(round_decimal(supplier.moq_qty)),
                "lead_time_hours": int(supplier.lead_time_hours),
                "status": availability,
            }
        )

    offers.sort(
        key=lambda item: (
            item["status"] != "available",
            item["effective_unit_price_idr"],
            item["lead_time_hours"],
        )
    )
    ctx.supplier_offers = offers

    return {
        "ingredient_id": ctx.target_ingredient_id,
        "scenario_overlay_active": bool(
            ctx.overlay.delayed_tiers or ctx.overlay.unavailable_tiers
        ),
        "offers": offers,
    }


def calculate_shelf_life_procurement(
    session: Session,
    ctx: RunContext,
) -> dict[str, Any]:
    """Tool 4: Compute remaining PO volume under shelf-life capacity vs MOQ (RULE-05)."""
    del session  # Pure deterministic calculation from validated RunContext
    ctx.proposed_supplier_id = None
    ctx.proposed_po_qty = ZERO
    ctx.estimated_po_cost_idr = ZERO
    ctx.waste_risk_warning = False
    ctx.shelf_life_capped = False

    remaining_deficit = round_decimal(
        max(ZERO, ctx.net_deficit_qty - ctx.proposed_transfer_qty)
    )
    max_consumable = round_decimal(
        ctx.effective_burn_rate_per_hour * Decimal(ctx.default_shelf_life_hours)
    )
    available_offers = [
        offer for offer in ctx.supplier_offers if offer["status"] == "available"
    ]

    if remaining_deficit <= ZERO:
        return {
            "remaining_deficit_qty": 0.0,
            "max_consumable_qty": float(max_consumable),
            "shelf_life_capped": False,
            "available_supplier_count": len(available_offers),
            "proposed_supplier_id": None,
            "proposed_po_qty": 0.0,
            "estimated_po_cost_idr": 0.0,
            "waste_risk_warning": False,
        }

    if not available_offers:
        ctx.waste_risk_warning = True
        return {
            "remaining_deficit_qty": float(remaining_deficit),
            "max_consumable_qty": float(max_consumable),
            "shelf_life_capped": False,
            "available_supplier_count": 0,
            "proposed_supplier_id": None,
            "proposed_po_qty": 0.0,
            "estimated_po_cost_idr": 0.0,
            "waste_risk_warning": True,
            "reason": "Tidak ada pemasok berstatus available untuk menutup sisa defisit.",
        }

    capped_target = (
        round_decimal(min(remaining_deficit, max_consumable))
        if max_consumable > ZERO
        else remaining_deficit
    )
    ctx.shelf_life_capped = capped_target < remaining_deficit

    # Branch 1 (Normal / zero-MOQ): cheapest available supplier whose MOQ fits capped_target
    fitting_offers = [
        offer
        for offer in available_offers
        if Decimal(str(offer["moq_qty"])) <= capped_target
    ]
    if fitting_offers:
        if ctx.prefer_fastest_lead_time:
            chosen = min(
                fitting_offers,
                key=lambda offer: (
                    int(offer["lead_time_hours"]),
                    Decimal(str(offer["effective_unit_price_idr"])) * capped_target,
                ),
            )
        else:
            chosen = min(
                fitting_offers,
                key=lambda offer: (
                    Decimal(str(offer["effective_unit_price_idr"])) * capped_target,
                    int(offer["lead_time_hours"]),
                ),
            )
        unit_price = Decimal(str(chosen["effective_unit_price_idr"]))
        ctx.proposed_supplier_id = str(chosen["supplier_id"])
        ctx.proposed_po_qty = capped_target
        ctx.estimated_po_cost_idr = round_decimal(unit_price * capped_target)
        ctx.waste_risk_warning = False
    else:
        # Branch 2 (RULE-05 MOQ trap): smallest MOQ supplier + mandatory WASTE_RISK_WARNING
        chosen = min(
            available_offers,
            key=lambda offer: (
                Decimal(str(offer["moq_qty"])),
                Decimal(str(offer["effective_unit_price_idr"])),
            ),
        )
        forced_qty = round_decimal(Decimal(str(chosen["moq_qty"])))
        unit_price = Decimal(str(chosen["effective_unit_price_idr"]))
        ctx.proposed_supplier_id = str(chosen["supplier_id"])
        ctx.proposed_po_qty = forced_qty
        ctx.estimated_po_cost_idr = round_decimal(unit_price * forced_qty)
        ctx.waste_risk_warning = True

    return {
        "remaining_deficit_qty": float(remaining_deficit),
        "max_consumable_qty": float(max_consumable),
        "capped_target_qty": float(capped_target),
        "shelf_life_capped": ctx.shelf_life_capped,
        "available_supplier_count": len(available_offers),
        "proposed_supplier_id": ctx.proposed_supplier_id,
        "proposed_po_qty": float(ctx.proposed_po_qty),
        "estimated_po_cost_idr": float(ctx.estimated_po_cost_idr),
        "waste_risk_warning": ctx.waste_risk_warning,
    }


def _build_default_reasoning_summary(ctx: RunContext) -> str:
    parts: list[str] = [
        (
            f"Audit {ctx.target_branch_id} ({ctx.ingredient_name or ctx.target_ingredient_id}) "
            f"mendeteksi defisit bersih {ctx.net_deficit_qty} {ctx.ingredient_unit}."
        )
    ]
    if ctx.proposed_transfer_qty > ZERO and ctx.source_branch_id and ctx.locked_batch_id:
        parts.append(
            f"Prioritas FEFO mengunci transfer {ctx.proposed_transfer_qty} {ctx.ingredient_unit} "
            f"dari {ctx.source_branch_id} ({ctx.locked_batch_id}) untuk menyelamatkan bahan "
            f"senilai Rp {ctx.saved_waste_value_idr:,.0f}."
        )
    if ctx.proposed_po_qty > ZERO and ctx.proposed_supplier_id:
        parts.append(
            f"Sisa kebutuhan diajukan sebagai PO {ctx.proposed_po_qty} {ctx.ingredient_unit} "
            f"ke {ctx.proposed_supplier_id} (Rp {ctx.estimated_po_cost_idr:,.0f})."
        )
    if ctx.waste_risk_warning:
        if ctx.proposed_supplier_id is None:
            parts.append(
                "Peringatan WASTE_RISK_WARNING aktif karena tidak ada pemasok tersedia "
                "untuk menutup sisa defisit."
            )
        else:
            parts.append(
                "Peringatan WASTE_RISK_WARNING aktif karena MOQ melebihi kebutuhan aman."
            )
    return " ".join(parts)


def stage_operational_drafts(
    session: Session,
    ctx: RunContext,
    reasoning_summary: str = "",
) -> dict[str, Any]:
    """Tool 5: Persist exactly 1 PENDING_APPROVAL row to hitl_queue (RULE-06)."""
    badges: list[str] = ["PENDING_APPROVAL"]

    donor_expiring = (
        ctx.locked_batch_hours_to_expiry is not None
        and ctx.locked_batch_hours_to_expiry <= Decimal(EXPIRING_SOON_THRESHOLD_HOURS)
    )
    target_expiring = (
        ctx.target_earliest_hours_to_expiry is not None
        and ctx.target_earliest_hours_to_expiry <= Decimal(EXPIRING_SOON_THRESHOLD_HOURS)
    )
    if donor_expiring or target_expiring:
        badges.append("EXPIRING_SOON")
    if ctx.waste_risk_warning:
        badges.append("WASTE_RISK_WARNING")
    if ctx.replay_mode:
        badges.append("REPLAY_MODE")

    final_summary = (
        reasoning_summary.strip()
        if reasoning_summary and reasoning_summary.strip()
        else _build_default_reasoning_summary(ctx)
    )
    ctx.reasoning_summary = final_summary

    snapshot_ts = ctx.snapshot_timestamp or _utc_now()
    draft = HitlQueue(
        run_id=ctx.run_id,
        status="PENDING_APPROVAL",
        snapshot_timestamp=snapshot_ts,
        target_branch_id=ctx.target_branch_id,
        source_branch_id=ctx.source_branch_id,
        locked_batch_id=ctx.locked_batch_id,
        ingredient_id=ctx.target_ingredient_id,
        net_deficit_qty=round_decimal(ctx.net_deficit_qty),
        proposed_transfer_qty=round_decimal(ctx.proposed_transfer_qty),
        estimated_transfer_cost_idr=round_decimal(ctx.estimated_transfer_cost_idr),
        saved_waste_value_idr=round_decimal(ctx.saved_waste_value_idr),
        proposed_supplier_id=ctx.proposed_supplier_id,
        proposed_po_qty=round_decimal(ctx.proposed_po_qty),
        estimated_po_cost_idr=round_decimal(ctx.estimated_po_cost_idr),
        waste_risk_warning=ctx.waste_risk_warning,
        reject_count=min(max(ctx.initial_reject_count, 0), MAX_RECORDED_REJECT_COUNT),
        badges=badges,
        reasoning_summary=final_summary,
    )
    session.add(draft)
    session.commit()
    session.refresh(draft)
    ctx.draft_id = draft.draft_id

    return {
        "draft_id": str(draft.draft_id),
        "run_id": str(draft.run_id),
        "status": draft.status,
        "snapshot_timestamp": snapshot_ts.isoformat(),
        "badges": badges,
        "proposed_transfer_qty": float(draft.proposed_transfer_qty),
        "proposed_po_qty": float(draft.proposed_po_qty),
        "waste_risk_warning": draft.waste_risk_warning,
    }
