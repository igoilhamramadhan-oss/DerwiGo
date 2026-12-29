"""Thin FastAPI router for Mock Supplier Catalog API."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas import ErrorResponse, SupplierCatalogItem
from backend.app.services import inventory_service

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
