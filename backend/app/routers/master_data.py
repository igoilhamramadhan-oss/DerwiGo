"""Thin FastAPI router for Master Data CRUD (Branches, Ingredients, Suppliers)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies import require_demo_session
from backend.app.schemas import (
    BranchCreate,
    BranchSummary,
    ErrorResponse,
    IngredientCreate,
    IngredientResponse,
    MessageResponse,
    SupplierCreate,
    SupplierResponse,
)
from backend.app.services import master_data_service

router = APIRouter(prefix="/api", tags=["Master Data"])


# ---------------------------------------------------------------------------
# Branches
# ---------------------------------------------------------------------------


@router.get(
    "/branches",
    operation_id="listBranches",
    response_model=list[BranchSummary],
    responses={503: {"model": ErrorResponse}},
    summary="Daftar seluruh cabang beserta ringkasan kesehatan stok",
)
def list_branches_endpoint(
    db: Annotated[Session, Depends(get_db)],
) -> list[BranchSummary]:
    return master_data_service.list_branches(db)


@router.post(
    "/branches",
    operation_id="createBranch",
    status_code=status.HTTP_201_CREATED,
    response_model=BranchSummary,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Tambah data master cabang baru (FR-15)",
)
def create_branch_endpoint(
    payload: BranchCreate,
    db: Annotated[Session, Depends(get_db)],
) -> BranchSummary:
    return master_data_service.create_branch(db, payload)


@router.put(
    "/branches/{branch_id}",
    operation_id="updateBranch",
    response_model=BranchSummary,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Ubah data master cabang (FR-15)",
)
def update_branch_endpoint(
    branch_id: str,
    payload: BranchCreate,
    db: Annotated[Session, Depends(get_db)],
) -> BranchSummary:
    return master_data_service.update_branch(db, branch_id, payload)


@router.delete(
    "/branches/{branch_id}",
    operation_id="deleteBranch",
    response_model=MessageResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Hapus cabang dengan proteksi integritas referensial (RULE-11)",
)
def delete_branch_endpoint(
    branch_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    return master_data_service.delete_branch(db, branch_id)


# ---------------------------------------------------------------------------
# Ingredients
# ---------------------------------------------------------------------------


@router.get(
    "/ingredients",
    operation_id="listIngredients",
    response_model=list[IngredientResponse],
    summary="Daftar katalog bahan baku segar beserta umur simpan & safety stock",
)
def list_ingredients_endpoint(
    db: Annotated[Session, Depends(get_db)],
) -> list[IngredientResponse]:
    return master_data_service.list_ingredients(db)


@router.post(
    "/ingredients",
    operation_id="createIngredient",
    status_code=status.HTTP_201_CREATED,
    response_model=IngredientResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Tambah bahan baku baru (FR-15)",
)
def create_ingredient_endpoint(
    payload: IngredientCreate,
    db: Annotated[Session, Depends(get_db)],
) -> IngredientResponse:
    return master_data_service.create_ingredient(db, payload)


@router.put(
    "/ingredients/{ingredient_id}",
    operation_id="updateIngredient",
    response_model=IngredientResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Ubah data bahan baku (FR-15)",
)
def update_ingredient_endpoint(
    ingredient_id: str,
    payload: IngredientCreate,
    db: Annotated[Session, Depends(get_db)],
) -> IngredientResponse:
    return master_data_service.update_ingredient(db, ingredient_id, payload)


@router.delete(
    "/ingredients/{ingredient_id}",
    operation_id="deleteIngredient",
    response_model=MessageResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Hapus bahan baku dengan proteksi integritas referensial (RULE-11)",
)
def delete_ingredient_endpoint(
    ingredient_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    return master_data_service.delete_ingredient(db, ingredient_id)


# ---------------------------------------------------------------------------
# Suppliers
# ---------------------------------------------------------------------------


@router.get(
    "/suppliers",
    operation_id="listSuppliers",
    response_model=list[SupplierResponse],
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    summary="Daftar pemasok simulasi (Mock API) beserta harga, MOQ, dan lead time (FR-14)",
)
def list_suppliers_endpoint(
    db: Annotated[Session, Depends(get_db)],
    ingredient_id: Annotated[str | None, Query()] = None,
) -> list[SupplierResponse]:
    return master_data_service.list_suppliers(db, ingredient_id=ingredient_id)


@router.post(
    "/suppliers",
    operation_id="createSupplier",
    status_code=status.HTTP_201_CREATED,
    response_model=SupplierResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Tambah pemasok simulasi baru (FR-15)",
)
def create_supplier_endpoint(
    payload: SupplierCreate,
    db: Annotated[Session, Depends(get_db)],
) -> SupplierResponse:
    return master_data_service.create_supplier(db, payload)


@router.put(
    "/suppliers/{supplier_id}",
    operation_id="updateSupplier",
    response_model=SupplierResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Ubah data pemasok simulasi (FR-15)",
)
def update_supplier_endpoint(
    supplier_id: str,
    payload: SupplierCreate,
    db: Annotated[Session, Depends(get_db)],
) -> SupplierResponse:
    return master_data_service.update_supplier(db, supplier_id, payload)


@router.delete(
    "/suppliers/{supplier_id}",
    operation_id="deleteSupplier",
    response_model=MessageResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
    summary="Hapus pemasok dengan proteksi integritas referensial (RULE-11)",
)
def delete_supplier_endpoint(
    supplier_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> MessageResponse:
    return master_data_service.delete_supplier(db, supplier_id)
