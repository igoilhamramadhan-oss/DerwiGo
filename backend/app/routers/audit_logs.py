"""Thin FastAPI router for Append-Only Audit Logs (Issue #21 / E2-S4a)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from backend.app.database import get_db
from backend.app.schemas import (
    AuditLogResponse,
    ErrorResponse,
    OptionalAuditActorRole,
)
from backend.app.services import logistics_service

router = APIRouter(prefix="/api/audit-logs", tags=["Logistics & Audit"])


@router.get(
    "",
    operation_id="listAuditLogs",
    response_model=list[AuditLogResponse],
    responses={
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Jejak audit kronologis permanen (mode read-only preview, filter peran & event)",
)
def list_audit_logs_endpoint(
    db: Annotated[Session, Depends(get_db)],
    actor_role: Annotated[OptionalAuditActorRole, Query()] = None,
    event_type: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[AuditLogResponse]:
    return logistics_service.list_audit_logs(
        db=db,
        actor_role=actor_role,
        event_type=event_type,
        limit=limit,
    )
