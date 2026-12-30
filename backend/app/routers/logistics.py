"""Thin FastAPI router for Kitchen Logistics Transfers & Purchase Order List (Issue #21 / E2-S4a)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies import require_demo_session
from backend.app.schemas import (
    ErrorResponse,
    OptionalTransferStatus,
    PurchaseOrderListItem,
    TransferConfirmRequest,
    TransferConfirmResponse,
    TransferTicketResponse,
)
from backend.app.services import logistics_service

router = APIRouter(prefix="/api/logistics", tags=["Logistics & Audit"])


@router.get(
    "/transfers",
    operation_id="listLogisticsTransfers",
    response_model=list[TransferTicketResponse],
    responses={
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Daftar tiket transfer FEFO (IN_TRANSIT teratas, mode read-only preview)",
)
def list_logistics_transfers_endpoint(
    db: Annotated[Session, Depends(get_db)],
    target_branch_id: Annotated[str | None, Query()] = None,
    status: Annotated[OptionalTransferStatus, Query()] = None,
) -> list[TransferTicketResponse]:
    return logistics_service.list_transfer_tickets(
        db=db,
        target_branch_id=target_branch_id,
        status_filter=status,
    )


@router.get(
    "/purchase-orders",
    operation_id="listLogisticsPurchaseOrders",
    response_model=list[PurchaseOrderListItem],
    responses={503: {"model": ErrorResponse}},
    summary="Daftar Purchase Order (PO) terurut terbaru (mode read-only preview)",
)
def list_logistics_purchase_orders_endpoint(
    db: Annotated[Session, Depends(get_db)],
    target_branch_id: Annotated[str | None, Query()] = None,
) -> list[PurchaseOrderListItem]:
    return logistics_service.list_purchase_orders(
        db=db,
        target_branch_id=target_branch_id,
    )


@router.post(
    "/transfers/{ticket_id}/confirm",
    operation_id="confirmLogisticsTransfer",
    response_model=TransferConfirmResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Konfirmasi barang diterima Kepala Dapur (IN_TRANSIT -> RECEIVED + buat batch FEFO baru)",
)
def confirm_logistics_transfer_endpoint(
    ticket_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    payload: Annotated[TransferConfirmRequest | None, Body()] = None,
) -> TransferConfirmResponse:
    branch_id = payload.branch_id if payload is not None else None
    return logistics_service.confirm_transfer_ticket(
        db=db,
        ticket_id=ticket_id,
        branch_id=branch_id,
    )
