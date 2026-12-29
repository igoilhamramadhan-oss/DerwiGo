"""Shared FastAPI dependencies & domain error primitives for DerwiGo.

Modul ini menyatukan:
1. `ApiError`: exception ringan untuk memetakan error bisnis (401/404/409/503) ke format
   JSON standar `ErrorResponse {code, message, detail}` di `backend/app/main.py`.
2. `require_demo_session`: guard terpusat untuk seluruh endpoint mutasi (`POST`/`PUT`/`DELETE`)
   sesuai RULE-02, terhubung langsung ke store sesi resmi `backend/app/demo_session.py` (E1-S2).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Header

from backend.app.demo_session import get_demo_status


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
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> str:
    """Validate that an active demo session token (issued via /api/demo/activate) is present."""
    token = x_demo_session.strip() if x_demo_session else ""
    if not token or not get_demo_status(token).session_active:
        raise ApiError(
            status_code=401,
            code="DEMO_SESSION_REQUIRED",
            message=(
                "Sesi Demo 1-Klik belum aktif atau token tidak valid. "
                "Aktifkan sesi demo terlebih dahulu melalui /api/demo/activate."
            ),
        )
    return token
