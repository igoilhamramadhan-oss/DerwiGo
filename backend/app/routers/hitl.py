"""Thin FastAPI router for HITL Decision Queue, Pre-Flight, Edit/Override, & Reject."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.dependencies import require_demo_session
from backend.app.schemas import (
    AgentRunStartResponse,
    ErrorResponse,
    HitlApproveResponse,
    HitlDraftResponse,
    HitlEditApproveRequest,
    HitlRejectRequest,
    HitlRejectResponse,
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
    summary="Validasi Pre-Flight 12 jam, sahkan draf HITL, & terbitkan tiket IN_TRANSIT + PO idempoten",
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


@router.post(
    "/{draft_id}/replan",
    operation_id="replanStaleHitlDraft",
    status_code=202,
    response_model=AgentRunStartResponse,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Picu evaluasi ulang agen untuk draf berstatus STALE_REPLAN_REQUIRED (RULE-09, RULE-03)",
)
def replan_stale_hitl_draft_endpoint(
    draft_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str, Depends(require_demo_session)],
) -> AgentRunStartResponse:
    return hitl_service.replan_stale_hitl_draft(
        db=db,
        draft_id=draft_id,
        session_token=session_token,
    )


@router.post(
    "/{draft_id}/edit-approve",
    operation_id="editAndApproveHitlDraft",
    response_model=HitlApproveResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Sesuaikan kuantitas/pemasok, evaluasi pagar risiko (MANUAL_OVERRIDE), & sahkan (FR-08, RULE-07)",
)
def edit_and_approve_hitl_draft_endpoint(
    draft_id: uuid.UUID,
    payload: HitlEditApproveRequest,
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[
        uuid.UUID | None,
        Header(alias="Idempotency-Key"),
    ] = None,
) -> HitlApproveResponse:
    return hitl_service.edit_and_approve_hitl_draft(
        db=db,
        draft_id=draft_id,
        payload=payload,
        idempotency_key=idempotency_key,
    )


@router.post(
    "/{draft_id}/reject",
    operation_id="rejectHitlDraft",
    response_model=HitlRejectResponse,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Tolak draf HITL dengan catatan koreksi & re-plan agen maks 2x sebelum mode manual (FR-08, RULE-08, RULE-03)",
)
def reject_hitl_draft_endpoint(
    draft_id: uuid.UUID,
    payload: HitlRejectRequest,
    db: Annotated[Session, Depends(get_db)],
    session_token: Annotated[str, Depends(require_demo_session)],
) -> HitlRejectResponse:
    return hitl_service.reject_hitl_draft(
        db=db,
        draft_id=draft_id,
        payload=payload,
        session_token=session_token,
    )
