"""Shared FastAPI dependencies & domain error primitives for DerwiGo.

Modul ini menyatukan:
1. `ApiError`: exception ringan untuk memetakan error bisnis (401/404/409) ke format
   JSON standar `ErrorResponse {code, message, detail}` di `backend/app/main.py`.
2. `require_demo_session`: guard terpusat untuk seluruh endpoint mutasi (`POST`/`PUT`/`DELETE`)
   sesuai RULE-02 (read-only preview publik vs sesi demo aktif).

Catatan cutover E1-S2: saat store sesi `/api/demo/activate` siap, cukup perbarui isi
fungsi `require_demo_session` di 1 file ini tanpa mengubah router mana pun.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import Header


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
    """Validate that an active demo session header is present on mutating requests."""
    if x_demo_session is None or not x_demo_session.strip():
        raise ApiError(
            status_code=401,
            code="DEMO_SESSION_REQUIRED",
            message=(
                "Sesi Demo 1-Klik belum aktif. Kirim header X-Demo-Session "
                "untuk melakukan perubahan data."
            ),
        )
    return x_demo_session.strip()
