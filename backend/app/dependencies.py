"""Shared FastAPI dependencies & domain error primitives for DerwiGo."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from backend.app.database import get_db


class ApiError(Exception):
    """Domain HTTP error rendered as ErrorResponse JSON by main.py."""

    def __init__(
        self,
        status_code: int,
        code: str,
        message: str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message
        self.detail = detail


def require_demo_session(
    db: Annotated[Session, Depends(get_db)],
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> str:
    """Validate that an active demo session token exists in PostgreSQL `demo_sessions`."""
    from backend.app.demo_session import is_demo_session_active, normalize_session_token

    token = normalize_session_token(x_demo_session)
    if not token or not is_demo_session_active(db, token):
        raise ApiError(
            status_code=401,
            code="DEMO_SESSION_REQUIRED",
            message=(
                "Sesi Demo 1-Klik belum aktif atau token tidak valid. "
                "Aktifkan sesi demo terlebih dahulu melalui /api/demo/activate."
            ),
        )
    return token
