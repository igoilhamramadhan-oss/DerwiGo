"""DerwiGo FastAPI application entry point (backend.app.main:app)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.schemas import HealthResponse

settings = get_settings()

app = FastAPI(
    title="DerwiGo API",
    version="0.1.0",
    summary="Agen AI Mitigasi Risiko Stok & Pengadaan Kuliner Multi-Cabang",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get(
    "/api/health",
    tags=["System"],
    response_model=HealthResponse,
    responses={503: {"model": HealthResponse}},
    summary="Cek kesehatan backend FastAPI & PostgreSQL",
)
def get_health(
    db: Annotated[Session, Depends(get_db)],
) -> HealthResponse | JSONResponse:
    """Ping PostgreSQL safely without exposing connection strings or stack traces."""
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content=HealthResponse(
                status="degraded",
                database="unavailable",
            ).model_dump(),
        )
    return HealthResponse(status="ok", database="connected")
