"""Idempotent synthetic baseline seeder for DerwiGo (FR-03, RULE-11).

Run manually via:
    python -m backend.app.seed

Reusable programmatically by POST /api/demo/reset via:
    reset_simulation_data(session)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.database import get_session_factory
from backend.app.models import (
    AgentRun,
    AuditLog,
    Batch,
    Branch,
    HitlQueue,
    Ingredient,
    PurchaseOrder,
    SalesLog,
    Supplier,
    TransferTicket,
)

SEED_NAMESPACE = uuid.UUID("a3f0c8d2-5a7b-4f10-8f2a-9a1b2c3d4e5f")

# Urutan hapus anak -> induk agar 100% aman terhadap seluruh Foreign Key ON DELETE RESTRICT
RESET_DELETE_ORDER = (
    AgentRun,
    AuditLog,
    PurchaseOrder,
    TransferTicket,
    HitlQueue,
    SalesLog,
    Batch,
    Supplier,
    Ingredient,
    Branch,
)

BRANCH_SEED: tuple[dict[str, object], ...] = (
    {
        "id": "CBG-A",
        "code": "CBG-A",
        "name": "Dapur Pusat Kemang",
        "location": "Jakarta Selatan",
        "transfer_cost_base_idr": Decimal("25000.00"),
    },
    {
        "id": "CBG-B",
        "code": "CBG-B",
        "name": "Cabang Senopati",
        "location": "Jakarta Selatan",
        "transfer_cost_base_idr": Decimal("25000.00"),
    },
    {
        "id": "CBG-C",
        "code": "CBG-C",
        "name": "Cabang Tebet",
        "location": "Jakarta Selatan",
        "transfer_cost_base_idr": Decimal("30000.00"),
    },
)

INGREDIENT_SEED: tuple[dict[str, object], ...] = (
    {
        "id": "BHM-SALMON",
        "sku": "BHM-01",
        "name": "Fillet Salmon Segar",
        "unit": "kg",
        "default_shelf_life_hours": 48,
        "safety_stock_qty": Decimal("5.00"),
        "unit_cost_idr": Decimal("185000.00"),
    },
    {
        "id": "BHM-AYAM",
        "sku": "BHM-02",
        "name": "Dada Ayam Segar",
        "unit": "kg",
        "default_shelf_life_hours": 72,
        "safety_stock_qty": Decimal("8.00"),
        "unit_cost_idr": Decimal("58000.00"),
    },
    {
        "id": "BHM-SUSU",
        "sku": "BHM-03",
        "name": "Susu Segar Barista",
        "unit": "L",
        "default_shelf_life_hours": 96,
        "safety_stock_qty": Decimal("12.00"),
        "unit_cost_idr": Decimal("24000.00"),
    },
    {
        "id": "BHM-TOMAT",
        "sku": "BHM-04",
        "name": "Tomat Cherry",
        "unit": "kg",
        "default_shelf_life_hours": 72,
        "safety_stock_qty": Decimal("4.00"),
        "unit_cost_idr": Decimal("36000.00"),
    },
    {
        "id": "BHM-SELADA",
        "sku": "BHM-05",
        "name": "Selada Romaine",
        "unit": "kg",
        "default_shelf_life_hours": 48,
        "safety_stock_qty": Decimal("3.50"),
        "unit_cost_idr": Decimal("32000.00"),
    },
    {
        "id": "BHM-SAPI",
        "sku": "BHM-06",
        "name": "Daging Sapi Slice",
        "unit": "kg",
        "default_shelf_life_hours": 120,
        "safety_stock_qty": Decimal("6.00"),
        "unit_cost_idr": Decimal("145000.00"),
    },
)

# For generic cross-ingredient mock suppliers (ingredient_id=None), unit_price_idr is 0.00;
# E1-S3 computes effective unit price as ingredient.unit_cost_idr * supplier.price_multiplier.
SUPPLIER_SEED: tuple[dict[str, object], ...] = (
    {
        "id": "SUP-PRIMARY",
        "name": "CV Segar Nusantara",
        "tier": "PRIMARY",
        "ingredient_id": None,
        "unit_price_idr": Decimal("0.00"),
        "price_multiplier": Decimal("1.00"),
        "moq_qty": Decimal("10.00"),
        "lead_time_hours": 24,
        "is_mock_api": True,
    },
    {
        "id": "SUP-BACKUP",
        "name": "PT Pangan Cepat Jakarta",
        "tier": "BACKUP",
        "ingredient_id": None,
        "unit_price_idr": Decimal("0.00"),
        "price_multiplier": Decimal("1.18"),
        "moq_qty": Decimal("5.00"),
        "lead_time_hours": 12,
        "is_mock_api": True,
    },
    {
        "id": "SUP-EMERGENCY",
        "name": "UD Express Dapur 24J",
        "tier": "EMERGENCY",
        "ingredient_id": None,
        "unit_price_idr": Decimal("0.00"),
        "price_multiplier": Decimal("1.35"),
        "moq_qty": Decimal("0.00"),
        "lead_time_hours": 4,
        "is_mock_api": True,
    },
)

# Relative timestamps (hours from now) so the demo starts with a clear FEFO transfer scenario:
# - CBG-A is low on Salmon (3.0 kg vs safety stock 5.0 kg)
# - CBG-B holds a surplus Salmon batch expiring in ~30h (ready for FEFO anti-waste transfer)
BATCH_SEED_SPEC: tuple[dict[str, object], ...] = (
    {
        "batch_id": "BATCH-A-SLM-01",
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-SALMON",
        "remaining_qty": Decimal("3.00"),
        "received_hours_ago": 18,
        "expires_in_hours": 30,
    },
    {
        "batch_id": "BATCH-B-SLM-01",
        "branch_id": "CBG-B",
        "ingredient_id": "BHM-SALMON",
        "remaining_qty": Decimal("14.00"),
        "received_hours_ago": 18,
        "expires_in_hours": 30,
    },
    {
        "batch_id": "BATCH-C-SLM-01",
        "branch_id": "CBG-C",
        "ingredient_id": "BHM-SALMON",
        "remaining_qty": Decimal("8.00"),
        "received_hours_ago": 6,
        "expires_in_hours": 42,
    },
    {
        "batch_id": "BATCH-A-AYM-01",
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-AYAM",
        "remaining_qty": Decimal("16.00"),
        "received_hours_ago": 12,
        "expires_in_hours": 60,
    },
    {
        "batch_id": "BATCH-B-AYM-01",
        "branch_id": "CBG-B",
        "ingredient_id": "BHM-AYAM",
        "remaining_qty": Decimal("12.00"),
        "received_hours_ago": 24,
        "expires_in_hours": 48,
    },
    {
        "batch_id": "BATCH-A-SUS-01",
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-SUSU",
        "remaining_qty": Decimal("24.00"),
        "received_hours_ago": 12,
        "expires_in_hours": 84,
    },
    {
        "batch_id": "BATCH-B-SLD-01",
        "branch_id": "CBG-B",
        "ingredient_id": "BHM-SELADA",
        "remaining_qty": Decimal("9.50"),
        "received_hours_ago": 24,
        "expires_in_hours": 24,
    },
    {
        "batch_id": "BATCH-C-TMT-01",
        "branch_id": "CBG-C",
        "ingredient_id": "BHM-TOMAT",
        "remaining_qty": Decimal("10.00"),
        "received_hours_ago": 12,
        "expires_in_hours": 60,
    },
    {
        "batch_id": "BATCH-A-SAP-01",
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-SAPI",
        "remaining_qty": Decimal("15.00"),
        "received_hours_ago": 10,
        "expires_in_hours": 110,
    },
)

SALES_LOG_SEED_SPEC: tuple[dict[str, object], ...] = (
    {
        "seed_key": "sale-a-salmon-01",
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-SALMON",
        "qty_used": Decimal("4.20"),
        "note": "Baseline penjualan makan siang Kemang",
        "hours_ago": 6,
    },
    {
        "seed_key": "sale-a-salmon-02",
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-SALMON",
        "qty_used": Decimal("3.80"),
        "note": "Baseline penjualan makan malam Kemang",
        "hours_ago": 2,
    },
    {
        "seed_key": "sale-b-salmon-01",
        "branch_id": "CBG-B",
        "ingredient_id": "BHM-SALMON",
        "qty_used": Decimal("1.50"),
        "note": "Baseline penjualan normal Senopati",
        "hours_ago": 4,
    },
    {
        "seed_key": "sale-c-salmon-01",
        "branch_id": "CBG-C",
        "ingredient_id": "BHM-SALMON",
        "qty_used": Decimal("2.00"),
        "note": "Baseline penjualan normal Tebet",
        "hours_ago": 5,
    },
    {
        "seed_key": "sale-a-ayam-01",
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-AYAM",
        "qty_used": Decimal("5.00"),
        "note": "Baseline operasional harian ayam",
        "hours_ago": 3,
    },
)


def seed_baseline(session: Session, *, commit: bool = True) -> dict[str, int]:
    """Insert missing synthetic baseline records without duplicating existing rows."""
    now = datetime.now(timezone.utc)  # noqa: UP017 — Python 3.10 compatibility
    inserted = {
        "branches": 0,
        "ingredients": 0,
        "suppliers": 0,
        "batches": 0,
        "sales_logs": 0,
    }

    for item in BRANCH_SEED:
        if session.get(Branch, item["id"]) is None:
            session.add(Branch(**item))
            inserted["branches"] += 1

    for item in INGREDIENT_SEED:
        if session.get(Ingredient, item["id"]) is None:
            session.add(Ingredient(**item))
            inserted["ingredients"] += 1

    # Flush master rows so foreign keys resolve cleanly before inserting dependent rows.
    session.flush()

    for item in SUPPLIER_SEED:
        if session.get(Supplier, item["id"]) is None:
            session.add(Supplier(**item))
            inserted["suppliers"] += 1

    for spec in BATCH_SEED_SPEC:
        batch_id = str(spec["batch_id"])
        if session.get(Batch, batch_id) is None:
            session.add(
                Batch(
                    batch_id=batch_id,
                    branch_id=str(spec["branch_id"]),
                    ingredient_id=str(spec["ingredient_id"]),
                    remaining_qty=spec["remaining_qty"],
                    received_at=now - timedelta(hours=int(spec["received_hours_ago"])),
                    expires_at=now + timedelta(hours=int(spec["expires_in_hours"])),
                )
            )
            inserted["batches"] += 1

    for spec in SALES_LOG_SEED_SPEC:
        log_id = uuid.uuid5(SEED_NAMESPACE, str(spec["seed_key"]))
        if session.get(SalesLog, log_id) is None:
            session.add(
                SalesLog(
                    id=log_id,
                    branch_id=str(spec["branch_id"]),
                    ingredient_id=str(spec["ingredient_id"]),
                    qty_used=spec["qty_used"],
                    note=str(spec["note"]),
                    recorded_at=now - timedelta(hours=int(spec["hours_ago"])),
                )
            )
            inserted["sales_logs"] += 1

    if commit:
        session.commit()
    else:
        session.flush()
    return inserted


def reset_simulation_data(session: Session) -> dict[str, int]:
    """Wipe all 10 tables in FK-safe order and restore synthetic baseline atomically."""
    try:
        for model in RESET_DELETE_ORDER:
            session.execute(delete(model))

        # Kosongkan objek pending/expired di identity_map (aman terhadap autoflush=False)
        session.expunge_all()

        seeded = seed_baseline(session, commit=False)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise

    return {
        "branches": seeded["branches"],
        "ingredients": seeded["ingredients"],
        "suppliers": seeded["suppliers"],
        "batches": seeded["batches"],
        "sales_logs": seeded["sales_logs"],
        "hitl_queue": 0,
        "transfer_tickets": 0,
        "purchase_orders": 0,
        "audit_logs": 0,
    }


def main() -> None:
    session_factory = get_session_factory()
    with session_factory() as session:
        counts = seed_baseline(session)
    print(f"[OK] Seed baseline selesai (baris baru ditambahkan): {counts}")


if __name__ == "__main__":
    main()
