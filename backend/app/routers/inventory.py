"""Thin FastAPI router for FEFO Inventory Batches & Manual POS Sales Logs."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies import require_demo_session
from backend.app.schemas import (
    ErrorResponse,
    InventoryBatchResponse,
    SalesLogCreate,
    SalesLogItem,
    SalesLogResponse,
)
from backend.app.services import inventory_service

router = APIRouter(prefix="/api", tags=["Inventory & POS"])


@router.get(
    "/batches",
    operation_id="listBatches",
    response_model=list[InventoryBatchResponse],
    summary="Daftar batch stok per cabang & bahan, diurutkan FEFO (expires_at ASC)",
)
def list_batches_endpoint(
    db: Annotated[Session, Depends(get_db)],
    branch_id: Annotated[str | None, Query()] = None,
    ingredient_id: Annotated[str | None, Query()] = None,
    only_available: Annotated[bool, Query()] = False,
) -> list[InventoryBatchResponse]:
    return inventory_service.list_batches(
        db=db,
        branch_id=branch_id,
        ingredient_id=ingredient_id,
        only_available=only_available,
    )


@router.get(
    "/sales-logs",
    operation_id="listSalesLogs",
    response_model=list[SalesLogItem],
    summary="Riwayat transaksi penjualan POS sintetis terbaru (FR-14)",
)
def list_sales_logs_endpoint(
    db: Annotated[Session, Depends(get_db)],
    branch_id: Annotated[str | None, Query()] = None,
    ingredient_id: Annotated[str | None, Query()] = None,
) -> list[SalesLogItem]:
    return inventory_service.list_sales_logs(
        db=db,
        branch_id=branch_id,
        ingredient_id=ingredient_id,
    )


@router.post(
    "/sales-logs",
    operation_id="recordManualSale",
    status_code=status.HTTP_201_CREATED,
    response_model=SalesLogResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Catat transaksi POS manual & potong batch stok secara FEFO atomik (FR-04)",
)
def record_manual_sale_endpoint(
    payload: SalesLogCreate,
    db: Annotated[Session, Depends(get_db)],
) -> SalesLogResponse:
    return inventory_service.record_manual_sale(db=db, payload=payload)
