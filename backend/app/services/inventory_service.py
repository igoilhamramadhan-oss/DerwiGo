"""Linear service functions for FEFO Inventory Batches, Manual POS, & Mock Supplier Catalog.

Single source of truth untuk konstanta ambang kedaluwarsa FEFO (diimpor juga oleh
`master_data_service.py`) serta siap dipakai ulang oleh 5 tool Agen AI pada E1-S3.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.dependencies import ApiError
from backend.app.models import Batch, Branch, Ingredient, SalesLog, Supplier
from backend.app.schemas import (
    InventoryBatchResponse,
    SalesLogCreate,
    SalesLogItem,
    SalesLogResponse,
    StockHealthBadge,
    SupplierCatalogItem,
)

# Konstanta aturan bisnis FEFO (selaras ambang kritis 12 jam pada RULE-09)
CRITICAL_EXPIRY_HOURS = 12.0
EXPIRING_SOON_HOURS = 24.0
TWO_DECIMAL_PLACES = Decimal("0.01")


def ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g. SQLite fallback) to timezone-aware UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)  # noqa: UP017
    return dt.astimezone(timezone.utc)  # noqa: UP017


def compute_hours_to_expiry(expires_at: datetime, now: datetime) -> float:
    """Return remaining hours before expiry rounded to 2 decimal places."""
    delta_seconds = (ensure_utc(expires_at) - now).total_seconds()
    return round(delta_seconds / 3600.0, 2)


def classify_expiry_badge(hours_to_expiry: float) -> StockHealthBadge:
    """Map remaining hours to FEFO status badge (CRITICAL / EXPIRING_SOON / SAFE)."""
    if hours_to_expiry <= CRITICAL_EXPIRY_HOURS:
        return "CRITICAL"
    if hours_to_expiry <= EXPIRING_SOON_HOURS:
        return "EXPIRING_SOON"
    return "SAFE"


def list_batches(
    db: Session,
    branch_id: str | None = None,
    ingredient_id: str | None = None,
    only_available: bool = False,
) -> list[InventoryBatchResponse]:
    """List inventory batches strictly ordered by FEFO (expires_at ASC) in 1 JOIN query."""
    stmt = (
        select(
            Batch,
            Branch.name.label("branch_name"),
            Ingredient.name.label("ingredient_name"),
            Ingredient.unit.label("unit"),
        )
        .join(Branch, Batch.branch_id == Branch.id)
        .join(Ingredient, Batch.ingredient_id == Ingredient.id)
        .order_by(Batch.expires_at.asc(), Batch.batch_id.asc())
    )

    if branch_id:
        stmt = stmt.where(Batch.branch_id == branch_id)
    if ingredient_id:
        stmt = stmt.where(Batch.ingredient_id == ingredient_id)
    if only_available:
        stmt = stmt.where(Batch.remaining_qty > Decimal("0.00"))

    rows = db.execute(stmt).all()
    now = datetime.now(timezone.utc)  # noqa: UP017

    results: list[InventoryBatchResponse] = []
    for batch, branch_name, ingredient_name, unit in rows:
        hours_left = compute_hours_to_expiry(batch.expires_at, now)
        results.append(
            InventoryBatchResponse(
                batch_id=batch.batch_id,
                branch_id=batch.branch_id,
                branch_name=branch_name,
                ingredient_id=batch.ingredient_id,
                ingredient_name=ingredient_name,
                remaining_qty=batch.remaining_qty,
                unit=unit,
                received_at=ensure_utc(batch.received_at),
                expires_at=ensure_utc(batch.expires_at),
                hours_to_expiry=hours_left,
                status_badge=classify_expiry_badge(hours_left),
            )
        )
    return results


def list_sales_logs(
    db: Session,
    branch_id: str | None = None,
    ingredient_id: str | None = None,
) -> list[SalesLogItem]:
    """List synthetic POS sales logs ordered newest-first."""
    stmt = select(SalesLog).order_by(SalesLog.recorded_at.desc(), SalesLog.id.desc())
    if branch_id:
        stmt = stmt.where(SalesLog.branch_id == branch_id)
    if ingredient_id:
        stmt = stmt.where(SalesLog.ingredient_id == ingredient_id)

    logs = list(db.scalars(stmt).all())
    return [
        SalesLogItem(
            id=log.id,
            branch_id=log.branch_id,
            ingredient_id=log.ingredient_id,
            qty_used=log.qty_used,
            note=log.note,
            recorded_at=ensure_utc(log.recorded_at),
        )
        for log in logs
    ]


def record_manual_sale(db: Session, payload: SalesLogCreate) -> SalesLogResponse:
    """Record a manual POS sale and deduct branch batches atomically in FEFO order (1A)."""
    branch = db.get(Branch, payload.branch_id)
    if branch is None:
        raise ApiError(
            status_code=404,
            code="BRANCH_NOT_FOUND",
            message=f"Cabang '{payload.branch_id}' tidak ditemukan.",
        )

    ingredient = db.get(Ingredient, payload.ingredient_id)
    if ingredient is None:
        raise ApiError(
            status_code=404,
            code="INGREDIENT_NOT_FOUND",
            message=f"Bahan baku '{payload.ingredient_id}' tidak ditemukan.",
        )

    available_batches = list(
        db.scalars(
            select(Batch)
            .where(
                Batch.branch_id == payload.branch_id,
                Batch.ingredient_id == payload.ingredient_id,
                Batch.remaining_qty > Decimal("0.00"),
            )
            .order_by(Batch.expires_at.asc(), Batch.batch_id.asc())
        ).all()
    )

    total_available = sum(
        (batch.remaining_qty for batch in available_batches),
        Decimal("0.00"),
    )
    requested_qty = payload.qty_used.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)

    if total_available < requested_qty:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INSUFFICIENT_STOCK",
            message=(
                f"Stok {ingredient.name} di cabang {branch.name} tidak mencukupi "
                f"(tersedia {total_available} {ingredient.unit}, diminta {requested_qty} {ingredient.unit})."
            ),
            detail={
                "branch_id": branch.id,
                "ingredient_id": ingredient.id,
                "available_qty": float(total_available),
                "requested_qty": float(requested_qty),
            },
        )

    remaining_to_deduct = requested_qty
    for batch in available_batches:
        if remaining_to_deduct <= Decimal("0.00"):
            break
        deduct = min(batch.remaining_qty, remaining_to_deduct)
        batch.remaining_qty = (batch.remaining_qty - deduct).quantize(
            TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP
        )
        remaining_to_deduct = (remaining_to_deduct - deduct).quantize(
            TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP
        )

    sale = SalesLog(
        branch_id=payload.branch_id,
        ingredient_id=payload.ingredient_id,
        qty_used=requested_qty,
        note=payload.note,
        recorded_at=datetime.now(timezone.utc),  # noqa: UP017
    )
    db.add(sale)

    try:
        db.commit()
        db.refresh(sale)
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="POS_TRANSACTION_FAILED",
            message="Gagal menyimpan transaksi POS dan memotong stok batch.",
        ) from exc

    # Hook E1-S3: `trigger_agent` diterima sekarang, agent_run_id tetap None hingga E1-S3 terpasang.
    return SalesLogResponse(
        sale=SalesLogItem(
            id=sale.id,
            branch_id=sale.branch_id,
            ingredient_id=sale.ingredient_id,
            qty_used=sale.qty_used,
            note=sale.note,
            recorded_at=ensure_utc(sale.recorded_at),
        ),
        agent_run_id=None,
    )


def compute_effective_unit_price(
    supplier: Supplier,
    ingredient: Ingredient | None,
) -> Decimal | None:
    """Compute effective supplier unit price in IDR (2-decimal Decimal)."""
    if supplier.unit_price_idr > Decimal("0.00"):
        return supplier.unit_price_idr.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)
    if ingredient is not None:
        return (ingredient.unit_cost_idr * supplier.price_multiplier).quantize(
            TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP
        )
    return None


def get_mock_supplier_catalog(
    db: Session,
    ingredient_id: str | None = None,
) -> list[SupplierCatalogItem]:
    """Return mock supplier catalog with backend-calculated `effective_unit_price_idr` (Decimal)."""
    target_ingredient: Ingredient | None = None
    stmt = select(Supplier)

    if ingredient_id:
        target_ingredient = db.get(Ingredient, ingredient_id)
        if target_ingredient is None:
            raise ApiError(
                status_code=404,
                code="INGREDIENT_NOT_FOUND",
                message=f"Bahan baku '{ingredient_id}' tidak ditemukan.",
            )
        stmt = stmt.where(
            or_(Supplier.ingredient_id.is_(None), Supplier.ingredient_id == ingredient_id)
        )

    suppliers = list(db.scalars(stmt).all())

    # Muat bahan baku khusus yang dirujuk pemasok dalam 1 query (bebas N+1)
    referenced_ids = {s.ingredient_id for s in suppliers if s.ingredient_id is not None}
    ingredients_by_id: dict[str, Ingredient] = {}
    if referenced_ids:
        referenced_rows = db.scalars(
            select(Ingredient).where(Ingredient.id.in_(referenced_ids))
        ).all()
        ingredients_by_id = {ing.id: ing for ing in referenced_rows}

    catalog_items: list[SupplierCatalogItem] = []
    for supplier in suppliers:
        if target_ingredient is not None:
            resolved_ingredient = target_ingredient
        elif supplier.ingredient_id is not None:
            resolved_ingredient = ingredients_by_id.get(supplier.ingredient_id)
        else:
            resolved_ingredient = None

        effective_price = compute_effective_unit_price(supplier, resolved_ingredient)

        catalog_items.append(
            SupplierCatalogItem(
                id=supplier.id,
                name=supplier.name,
                tier=supplier.tier,  # type: ignore[arg-type]
                ingredient_id=supplier.ingredient_id,
                unit_price_idr=supplier.unit_price_idr,
                price_multiplier=supplier.price_multiplier,
                moq_qty=supplier.moq_qty,
                lead_time_hours=supplier.lead_time_hours,
                is_mock_api=supplier.is_mock_api,
                created_at=ensure_utc(supplier.created_at),
                target_ingredient_id=resolved_ingredient.id if resolved_ingredient else None,
                target_ingredient_name=resolved_ingredient.name if resolved_ingredient else None,
                effective_unit_price_idr=effective_price,
            )
        )

    catalog_items.sort(
        key=lambda item: (
            item.effective_unit_price_idr is None,
            item.effective_unit_price_idr if item.effective_unit_price_idr is not None else Decimal("0.00"),
            item.lead_time_hours,
            item.id,
        )
    )
    return catalog_items
