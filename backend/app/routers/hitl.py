"""Thin FastAPI router for HITL Decision Queue & Basic Approval (E1-S4a)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies import require_demo_session
from backend.app.schemas import (
    ErrorResponse,
    HitlApproveResponse,
    HitlDraftResponse,
    OptionalHitlStatus,
)
from backend.app.services import hitl_service

router = APIRouter(prefix="/api/hitl", tags=["HITL Approval"])


@router.get(
    "/queue",
    operation_id="listHitlQueue",
    response_model=list[HitlDraftResponse],
    responses={
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Daftar antrean Kartu Keputusan HITL (terurut terbaru, mode read-only preview)",
)
def list_hitl_queue_endpoint(
    db: Annotated[Session, Depends(get_db)],
    status: Annotated[OptionalHitlStatus, Query()] = None,
) -> list[HitlDraftResponse]:
    return hitl_service.list_hitl_queue(db=db, status_filter=status)


@router.get(
    "/{draft_id}",
    operation_id="getHitlDraft",
    response_model=HitlDraftResponse,
    responses={
        404: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Detail satu draf Kartu Keputusan HITL lengkap dengan nama master",
)
def get_hitl_draft_endpoint(
    draft_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> HitlDraftResponse:
    return hitl_service.get_hitl_draft(db=db, draft_id=draft_id)


@router.post(
    "/{draft_id}/approve",
    operation_id="approveHitlDraft",
    response_model=HitlApproveResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Sahkan draf HITL PENDING_APPROVAL + terbitkan tiket IN_TRANSIT & PO idempoten (FR-07, FR-09)",
)
def approve_hitl_draft_endpoint(
    draft_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[
        uuid.UUID | None,
        Header(alias="Idempotency-Key"),
    ] = None,
) -> HitlApproveResponse:
    return hitl_service.approve_hitl_draft(
        db=db,
        draft_id=draft_id,
        idempotency_key=idempotency_key,
    )
