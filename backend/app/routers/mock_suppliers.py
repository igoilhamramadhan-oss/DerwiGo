"""Thin FastAPI router for Mock Supplier Catalog & Idempotent PO Webhook API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies import require_demo_session
from backend.app.schemas import (
    ErrorResponse,
    MockSupplierPoRequest,
    PurchaseOrderResponse,
    SupplierCatalogItem,
)
from backend.app.services import execution_service, inventory_service

router = APIRouter(prefix="/api/mock-suppliers", tags=["Mock Supplier Webhook"])


@router.get(
    "/catalog",
    operation_id="getMockSupplierCatalog",
    response_model=list[SupplierCatalogItem],
    responses={404: {"model": ErrorResponse}},
    summary="Katalog harga efektif, MOQ, dan lead time pemasok simulasi (FR-14)",
)
def get_mock_supplier_catalog_endpoint(
    db: Annotated[Session, Depends(get_db)],
    ingredient_id: Annotated[str | None, Query()] = None,
) -> list[SupplierCatalogItem]:
    return inventory_service.get_mock_supplier_catalog(db=db, ingredient_id=ingredient_id)


@router.post(
    "/webhook/po",
    operation_id="receiveMockSupplierPoWebhook",
    status_code=201,
    response_model=PurchaseOrderResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        200: {
            "model": PurchaseOrderResponse,
            "description": "Idempotent replay: mengembalikan PO asli dengan duplicate_prevented=true",
        },
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Terima Purchase Order idempoten (UUID anti-ganda) ke Mock Webhook pemasok (FR-09, RULE-10)",
)
def receive_mock_supplier_po_webhook_endpoint(
    payload: MockSupplierPoRequest,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> PurchaseOrderResponse:
    po, is_duplicate = execution_service.dispatch_mock_supplier_po(
        db=db,
        payload=payload,
        commit=True,
    )
    if is_duplicate:
        response.status_code = 200
    return execution_service.to_purchase_order_response(po)
