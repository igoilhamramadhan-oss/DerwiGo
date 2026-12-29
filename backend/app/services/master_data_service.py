"""Linear service functions for Master Data CRUD & RULE-11 referential delete guards."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.dependencies import ApiError
from backend.app.models import (
    Batch,
    Branch,
    HitlQueue,
    Ingredient,
    PurchaseOrder,
    SalesLog,
    Supplier,
    TransferTicket,
)
from backend.app.schemas import (
    BranchCreate,
    BranchSummary,
    IngredientCreate,
    IngredientResponse,
    MessageResponse,
    StockHealthBadge,
    SupplierCreate,
    SupplierResponse,
)
from backend.app.services.inventory_service import (
    CRITICAL_EXPIRY_HOURS,
    EXPIRING_SOON_HOURS,
    compute_hours_to_expiry,
    ensure_utc,
)
from backend.app.tools import calculate_effective_unit_price

MAX_SLUG_LENGTH = 64


def generate_master_slug(
    db: Session,
    model: type[Branch | Ingredient | Supplier],
    prefix: str,
    raw_text: str,
) -> str:
    """Generate a deterministic, collision-safe slug ID <= 64 chars (anti-spoofing)."""
    normalized = re.sub(r"[^A-Z0-9]+", "-", raw_text.upper()).strip("-")
    if not normalized:
        normalized = "ITEM"

    prefix_token = f"{prefix}-"
    base = normalized if normalized.startswith(prefix_token) else f"{prefix_token}{normalized}"
    base = base[:MAX_SLUG_LENGTH].rstrip("-")

    candidate = base
    counter = 2
    while db.get(model, candidate) is not None:
        suffix = f"-{counter}"
        candidate = f"{base[: MAX_SLUG_LENGTH - len(suffix)].rstrip('-')}{suffix}"
        counter += 1
    return candidate


def _has_rows(db: Session, statement: Select[tuple[int]]) -> bool:
    """Execute a lightweight COUNT query and return True if at least 1 row matches."""
    return int(db.scalar(statement) or 0) > 0


def _build_branch_summaries(db: Session, branches: list[Branch]) -> list[BranchSummary]:
    """Compute stock health summaries for branches in 1 batch+ingredient query (no N+1)."""
    if not branches:
        return []

    branch_ids = [branch.id for branch in branches]
    batch_result = db.execute(
        select(
            Batch.branch_id,
            Batch.ingredient_id,
            Batch.remaining_qty,
            Batch.expires_at,
            Ingredient.safety_stock_qty,
        )
        .join(Ingredient, Batch.ingredient_id == Ingredient.id)
        .where(Batch.branch_id.in_(branch_ids))
    )
    rows = batch_result.all() if hasattr(batch_result, "all") else []

    now = datetime.now(timezone.utc)  # noqa: UP017
    totals_per_branch: dict[str, dict[str, Decimal]] = {bid: {} for bid in branch_ids}
    safety_by_ingredient: dict[str, Decimal] = {}
    expiring_counts: dict[str, int] = {bid: 0 for bid in branch_ids}
    has_critical_expiry: dict[str, bool] = {bid: False for bid in branch_ids}

    for branch_id, ingredient_id, remaining_qty, expires_at, safety_stock_qty in rows:
        # Tetap catat bahan meski remaining_qty == 0 agar stockout penuh tetap terbaca CRITICAL
        branch_totals = totals_per_branch[branch_id]
        branch_totals[ingredient_id] = branch_totals.get(ingredient_id, Decimal("0.00")) + remaining_qty
        safety_by_ingredient[ingredient_id] = safety_stock_qty

        if remaining_qty > Decimal("0.00"):
            hours_left = compute_hours_to_expiry(expires_at, now)
            if hours_left <= EXPIRING_SOON_HOURS:
                expiring_counts[branch_id] += 1
            if hours_left <= CRITICAL_EXPIRY_HOURS:
                has_critical_expiry[branch_id] = True

    summaries: list[BranchSummary] = []
    for branch in branches:
        branch_totals = totals_per_branch[branch.id]
        critical_ingredient_count = sum(
            1
            for ing_id, total_qty in branch_totals.items()
            if total_qty < safety_by_ingredient[ing_id]
        )
        expiring_batch_count = expiring_counts[branch.id]

        health_status: StockHealthBadge
        if critical_ingredient_count > 0 or has_critical_expiry[branch.id]:
            health_status = "CRITICAL"
        elif expiring_batch_count > 0:
            health_status = "EXPIRING_SOON"
        else:
            health_status = "SAFE"

        branch_created_at = getattr(branch, "created_at", None)
        summaries.append(
            BranchSummary(
                id=branch.id,
                code=branch.code,
                name=branch.name,
                location=branch.location,
                transfer_cost_base_idr=branch.transfer_cost_base_idr,
                health_status=health_status,
                expiring_batch_count=expiring_batch_count,
                critical_ingredient_count=critical_ingredient_count,
                created_at=ensure_utc(branch_created_at) if branch_created_at is not None else None,
            )
        )
    return summaries


# ---------------------------------------------------------------------------
# Branches CRUD & RULE-11 Delete Guard
# ---------------------------------------------------------------------------


def list_branches(db: Session) -> list[BranchSummary]:
    try:
        branches = list(
            db.execute(select(Branch).order_by(Branch.code.asc(), Branch.id.asc()))
            .scalars()
            .all()
        )
        return _build_branch_summaries(db, branches)
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Daftar cabang sementara tidak dapat dimuat dari database.",
        ) from exc


def create_branch(db: Session, payload: BranchCreate) -> BranchSummary:
    if _has_rows(db, select(func.count()).select_from(Branch).where(Branch.code == payload.code)):
        raise ApiError(
            status_code=409,
            code="DUPLICATE_BRANCH_CODE",
            message=f"Kode cabang '{payload.code}' sudah digunakan.",
        )

    branch = Branch(
        id=generate_master_slug(db, Branch, "CBG", payload.code),
        code=payload.code,
        name=payload.name,
        location=payload.location,
        transfer_cost_base_idr=payload.transfer_cost_base_idr,
    )
    db.add(branch)
    try:
        db.commit()
        db.refresh(branch)
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Cabang gagal disimpan karena konflik keunikan atau batasan integritas data.",
        ) from exc

    return _build_branch_summaries(db, [branch])[0]


def update_branch(db: Session, branch_id: str, payload: BranchCreate) -> BranchSummary:
    branch = db.get(Branch, branch_id)
    if branch is None:
        raise ApiError(
            status_code=404,
            code="BRANCH_NOT_FOUND",
            message=f"Cabang '{branch_id}' tidak ditemukan.",
        )

    duplicate_exists = _has_rows(
        db,
        select(func.count())
        .select_from(Branch)
        .where(Branch.code == payload.code, Branch.id != branch_id),
    )
    if duplicate_exists:
        raise ApiError(
            status_code=409,
            code="DUPLICATE_BRANCH_CODE",
            message=f"Kode cabang '{payload.code}' sudah digunakan cabang lain.",
        )

    branch.code = payload.code
    branch.name = payload.name
    branch.location = payload.location
    branch.transfer_cost_base_idr = payload.transfer_cost_base_idr

    try:
        db.commit()
        db.refresh(branch)
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Perubahan cabang ditolak karena konflik keunikan atau batasan integritas data.",
        ) from exc

    return _build_branch_summaries(db, [branch])[0]


def _ensure_branch_deletable(db: Session, branch_id: str) -> None:
    """Enforce RULE-11 (2A): prioritize active operational blockers, then historical references."""
    if _has_rows(
        db,
        select(func.count())
        .select_from(Batch)
        .where(Batch.branch_id == branch_id, Batch.remaining_qty > Decimal("0.00")),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Cabang tidak dapat dihapus karena masih memiliki batch stok aktif (remaining_qty > 0).",
        )

    if _has_rows(
        db,
        select(func.count())
        .select_from(HitlQueue)
        .where(
            HitlQueue.status == "PENDING_APPROVAL",
            or_(
                HitlQueue.target_branch_id == branch_id,
                HitlQueue.source_branch_id == branch_id,
            ),
        ),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Cabang tidak dapat dihapus karena masih terikat pada antrean persetujuan HITL (PENDING_APPROVAL).",
        )

    if _has_rows(
        db,
        select(func.count())
        .select_from(TransferTicket)
        .where(
            TransferTicket.status == "IN_TRANSIT",
            or_(
                TransferTicket.source_branch_id == branch_id,
                TransferTicket.target_branch_id == branch_id,
            ),
        ),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Cabang tidak dapat dihapus karena masih memiliki tiket transfer internal berstatus IN_TRANSIT.",
        )

    history_queries = [
        select(func.count()).select_from(Batch).where(Batch.branch_id == branch_id),
        select(func.count()).select_from(SalesLog).where(SalesLog.branch_id == branch_id),
        select(func.count())
        .select_from(PurchaseOrder)
        .where(PurchaseOrder.target_branch_id == branch_id),
        select(func.count())
        .select_from(HitlQueue)
        .where(
            or_(
                HitlQueue.target_branch_id == branch_id,
                HitlQueue.source_branch_id == branch_id,
            )
        ),
        select(func.count())
        .select_from(TransferTicket)
        .where(
            or_(
                TransferTicket.source_branch_id == branch_id,
                TransferTicket.target_branch_id == branch_id,
            )
        ),
    ]
    if any(_has_rows(db, stmt) for stmt in history_queries):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Cabang tidak dapat dihapus karena masih memiliki riwayat transaksi atau batch historis demi integritas audit.",
        )


def delete_branch(db: Session, branch_id: str) -> MessageResponse:
    branch = db.get(Branch, branch_id)
    if branch is None:
        raise ApiError(
            status_code=404,
            code="BRANCH_NOT_FOUND",
            message=f"Cabang '{branch_id}' tidak ditemukan.",
        )

    _ensure_branch_deletable(db, branch_id)
    db.delete(branch)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Cabang tidak dapat dihapus karena masih direferensikan data lain.",
        ) from exc

    return MessageResponse(message=f"Cabang '{branch.name}' berhasil dihapus.")


# ---------------------------------------------------------------------------
# Ingredients CRUD & RULE-11 Delete Guard
# ---------------------------------------------------------------------------


def _to_ingredient_response(ingredient: Ingredient) -> IngredientResponse:
    return IngredientResponse(
        id=ingredient.id,
        sku=ingredient.sku,
        name=ingredient.name,
        unit=ingredient.unit,
        default_shelf_life_hours=ingredient.default_shelf_life_hours,
        safety_stock_qty=ingredient.safety_stock_qty,
        unit_cost_idr=ingredient.unit_cost_idr,
        created_at=ensure_utc(ingredient.created_at),
    )


def list_ingredients(db: Session) -> list[IngredientResponse]:
    rows = list(
        db.scalars(select(Ingredient).order_by(Ingredient.sku.asc(), Ingredient.id.asc())).all()
    )
    return [_to_ingredient_response(row) for row in rows]


def create_ingredient(db: Session, payload: IngredientCreate) -> IngredientResponse:
    if _has_rows(db, select(func.count()).select_from(Ingredient).where(Ingredient.sku == payload.sku)):
        raise ApiError(
            status_code=409,
            code="DUPLICATE_INGREDIENT_SKU",
            message=f"SKU bahan baku '{payload.sku}' sudah digunakan.",
        )

    ingredient = Ingredient(
        id=generate_master_slug(db, Ingredient, "BHM", payload.name),
        sku=payload.sku,
        name=payload.name,
        unit=payload.unit,
        default_shelf_life_hours=payload.default_shelf_life_hours,
        safety_stock_qty=payload.safety_stock_qty,
        unit_cost_idr=payload.unit_cost_idr,
    )
    db.add(ingredient)
    try:
        db.commit()
        db.refresh(ingredient)
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Bahan baku gagal disimpan karena konflik keunikan atau batasan integritas data.",
        ) from exc

    return _to_ingredient_response(ingredient)


def update_ingredient(
    db: Session,
    ingredient_id: str,
    payload: IngredientCreate,
) -> IngredientResponse:
    ingredient = db.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise ApiError(
            status_code=404,
            code="INGREDIENT_NOT_FOUND",
            message=f"Bahan baku '{ingredient_id}' tidak ditemukan.",
        )

    duplicate_exists = _has_rows(
        db,
        select(func.count())
        .select_from(Ingredient)
        .where(Ingredient.sku == payload.sku, Ingredient.id != ingredient_id),
    )
    if duplicate_exists:
        raise ApiError(
            status_code=409,
            code="DUPLICATE_INGREDIENT_SKU",
            message=f"SKU bahan baku '{payload.sku}' sudah digunakan bahan lain.",
        )

    ingredient.sku = payload.sku
    ingredient.name = payload.name
    ingredient.unit = payload.unit
    ingredient.default_shelf_life_hours = payload.default_shelf_life_hours
    ingredient.safety_stock_qty = payload.safety_stock_qty
    ingredient.unit_cost_idr = payload.unit_cost_idr

    try:
        db.commit()
        db.refresh(ingredient)
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Perubahan bahan baku ditolak karena konflik keunikan atau batasan integritas data.",
        ) from exc

    return _to_ingredient_response(ingredient)


def _ensure_ingredient_deletable(db: Session, ingredient_id: str) -> None:
    """Enforce RULE-11 (2A) for Ingredient deletion."""
    if _has_rows(
        db,
        select(func.count())
        .select_from(Batch)
        .where(Batch.ingredient_id == ingredient_id, Batch.remaining_qty > Decimal("0.00")),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Bahan baku tidak dapat dihapus karena masih memiliki batch stok aktif (remaining_qty > 0).",
        )

    if _has_rows(
        db,
        select(func.count())
        .select_from(HitlQueue)
        .where(HitlQueue.ingredient_id == ingredient_id, HitlQueue.status == "PENDING_APPROVAL"),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Bahan baku tidak dapat dihapus karena masih terikat pada antrean persetujuan HITL (PENDING_APPROVAL).",
        )

    if _has_rows(
        db,
        select(func.count())
        .select_from(TransferTicket)
        .where(TransferTicket.ingredient_id == ingredient_id, TransferTicket.status == "IN_TRANSIT"),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Bahan baku tidak dapat dihapus karena masih terikat pada tiket transfer internal berstatus IN_TRANSIT.",
        )

    if _has_rows(
        db,
        select(func.count()).select_from(Supplier).where(Supplier.ingredient_id == ingredient_id),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Bahan baku tidak dapat dihapus karena masih direferensikan oleh katalog pemasok.",
        )

    history_queries = [
        select(func.count()).select_from(Batch).where(Batch.ingredient_id == ingredient_id),
        select(func.count()).select_from(SalesLog).where(SalesLog.ingredient_id == ingredient_id),
        select(func.count())
        .select_from(PurchaseOrder)
        .where(PurchaseOrder.ingredient_id == ingredient_id),
        select(func.count()).select_from(HitlQueue).where(HitlQueue.ingredient_id == ingredient_id),
        select(func.count())
        .select_from(TransferTicket)
        .where(TransferTicket.ingredient_id == ingredient_id),
    ]
    if any(_has_rows(db, stmt) for stmt in history_queries):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Bahan baku tidak dapat dihapus karena masih memiliki riwayat transaksi atau batch historis demi integritas audit.",
        )


def delete_ingredient(db: Session, ingredient_id: str) -> MessageResponse:
    ingredient = db.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise ApiError(
            status_code=404,
            code="INGREDIENT_NOT_FOUND",
            message=f"Bahan baku '{ingredient_id}' tidak ditemukan.",
        )

    _ensure_ingredient_deletable(db, ingredient_id)
    db.delete(ingredient)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Bahan baku tidak dapat dihapus karena masih direferensikan data lain.",
        ) from exc

    return MessageResponse(message=f"Bahan baku '{ingredient.name}' berhasil dihapus.")


# ---------------------------------------------------------------------------
# Suppliers CRUD & RULE-11 Delete Guard
# ---------------------------------------------------------------------------


def _to_supplier_response(
    supplier: Supplier,
    *,
    effective_unit_price: Decimal | None = None,
) -> SupplierResponse:
    return SupplierResponse(
        id=supplier.id,
        name=supplier.name,
        tier=supplier.tier,  # type: ignore[arg-type]
        ingredient_id=supplier.ingredient_id,
        unit_price_idr=(
            effective_unit_price
            if effective_unit_price is not None
            else supplier.unit_price_idr
        ),
        price_multiplier=supplier.price_multiplier,
        moq_qty=supplier.moq_qty,
        lead_time_hours=supplier.lead_time_hours,
        is_mock_api=supplier.is_mock_api,
        created_at=ensure_utc(supplier.created_at),
    )


def list_suppliers(
    db: Session,
    *,
    ingredient_id: str | None = None,
) -> list[SupplierResponse]:
    try:
        ingredient: Ingredient | None = None
        if ingredient_id:
            ingredient = db.get(Ingredient, ingredient_id)
            if ingredient is None:
                raise ApiError(
                    status_code=404,
                    code="INGREDIENT_NOT_FOUND",
                    message=f"Bahan baku '{ingredient_id}' tidak ditemukan.",
                )

        query = select(Supplier).order_by(
            Supplier.lead_time_hours.asc(), Supplier.id.asc()
        )
        if ingredient_id:
            query = query.where(
                (Supplier.ingredient_id == ingredient_id)
                | (Supplier.ingredient_id.is_(None))
            )
        rows = list(db.scalars(query).all())
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Katalog pemasok sementara tidak dapat dimuat dari database.",
        ) from exc

    return [
        _to_supplier_response(
            row,
            effective_unit_price=(
                calculate_effective_unit_price(row, ingredient)
                if ingredient is not None
                else None
            ),
        )
        for row in rows
    ]


def create_supplier(db: Session, payload: SupplierCreate) -> SupplierResponse:
    if _has_rows(db, select(func.count()).select_from(Supplier).where(Supplier.name == payload.name)):
        raise ApiError(
            status_code=409,
            code="DUPLICATE_SUPPLIER_NAME",
            message=f"Nama pemasok '{payload.name}' sudah terdaftar.",
        )

    if payload.ingredient_id is not None and db.get(Ingredient, payload.ingredient_id) is None:
        raise ApiError(
            status_code=404,
            code="INGREDIENT_NOT_FOUND",
            message=f"Bahan baku '{payload.ingredient_id}' tidak ditemukan.",
        )

    supplier = Supplier(
        id=generate_master_slug(db, Supplier, "SUP", payload.name),
        name=payload.name,
        tier=payload.tier,
        ingredient_id=payload.ingredient_id,
        unit_price_idr=payload.unit_price_idr,
        price_multiplier=payload.price_multiplier,
        moq_qty=payload.moq_qty,
        lead_time_hours=payload.lead_time_hours,
        is_mock_api=True,
    )
    db.add(supplier)
    try:
        db.commit()
        db.refresh(supplier)
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Pemasok gagal disimpan karena konflik keunikan atau batasan integritas data.",
        ) from exc

    return _to_supplier_response(supplier)


def update_supplier(db: Session, supplier_id: str, payload: SupplierCreate) -> SupplierResponse:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise ApiError(
            status_code=404,
            code="SUPPLIER_NOT_FOUND",
            message=f"Pemasok '{supplier_id}' tidak ditemukan.",
        )

    duplicate_exists = _has_rows(
        db,
        select(func.count())
        .select_from(Supplier)
        .where(Supplier.name == payload.name, Supplier.id != supplier_id),
    )
    if duplicate_exists:
        raise ApiError(
            status_code=409,
            code="DUPLICATE_SUPPLIER_NAME",
            message=f"Nama pemasok '{payload.name}' sudah digunakan pemasok lain.",
        )

    if payload.ingredient_id is not None and db.get(Ingredient, payload.ingredient_id) is None:
        raise ApiError(
            status_code=404,
            code="INGREDIENT_NOT_FOUND",
            message=f"Bahan baku '{payload.ingredient_id}' tidak ditemukan.",
        )

    supplier.name = payload.name
    supplier.tier = payload.tier
    supplier.ingredient_id = payload.ingredient_id
    supplier.unit_price_idr = payload.unit_price_idr
    supplier.price_multiplier = payload.price_multiplier
    supplier.moq_qty = payload.moq_qty
    supplier.lead_time_hours = payload.lead_time_hours

    try:
        db.commit()
        db.refresh(supplier)
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Perubahan pemasok ditolak karena konflik keunikan atau batasan integritas data.",
        ) from exc

    return _to_supplier_response(supplier)


def _ensure_supplier_deletable(db: Session, supplier_id: str) -> None:
    """Enforce RULE-11 (2A) for Supplier deletion."""
    if _has_rows(
        db,
        select(func.count())
        .select_from(HitlQueue)
        .where(
            HitlQueue.proposed_supplier_id == supplier_id,
            HitlQueue.status == "PENDING_APPROVAL",
        ),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Pemasok tidak dapat dihapus karena masih terikat pada antrean persetujuan HITL (PENDING_APPROVAL).",
        )

    if _has_rows(
        db,
        select(func.count())
        .select_from(PurchaseOrder)
        .where(PurchaseOrder.supplier_id == supplier_id),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Pemasok tidak dapat dihapus karena masih memiliki riwayat Purchase Order (PO) demi integritas audit.",
        )

    if _has_rows(
        db,
        select(func.count())
        .select_from(HitlQueue)
        .where(HitlQueue.proposed_supplier_id == supplier_id),
    ):
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Pemasok tidak dapat dihapus karena masih tercatat pada riwayat keputusan HITL.",
        )


def delete_supplier(db: Session, supplier_id: str) -> MessageResponse:
    supplier = db.get(Supplier, supplier_id)
    if supplier is None:
        raise ApiError(
            status_code=404,
            code="SUPPLIER_NOT_FOUND",
            message=f"Pemasok '{supplier_id}' tidak ditemukan.",
        )

    _ensure_supplier_deletable(db, supplier_id)
    db.delete(supplier)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(
            status_code=409,
            code="INTEGRITY_CONFLICT",
            message="Pemasok tidak dapat dihapus karena masih direferensikan data lain.",
        ) from exc

    return MessageResponse(message=f"Pemasok '{supplier.name}' berhasil dihapus.")
