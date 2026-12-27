"""DerwiGo FastAPI application entry point (backend.app.main:app)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.demo_session import activate_demo_session, get_demo_status
from backend.app.models import Branch
from backend.app.schemas import (
    BranchSummary,
    DemoActivateResponse,
    DemoStatusResponse,
    ErrorResponse,
    HealthResponse,
)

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


@app.get(
    "/api/branches",
    tags=["Master Data"],
    response_model=list[BranchSummary],
    responses={503: {"model": ErrorResponse}},
    summary="Daftar seluruh cabang terurut kode beserta ringkasan awal kesehatan stok",
)
def list_branches(
    db: Annotated[Session, Depends(get_db)],
) -> list[BranchSummary] | JSONResponse:
    """Return ordered synthetic branches for Role Switcher and overview pages."""
    try:
        branches = list(
            db.execute(select(Branch).order_by(Branch.code.asc())).scalars().all()
        )
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                code="DATABASE_UNAVAILABLE",
                message="Daftar cabang sementara tidak dapat dimuat dari database.",
            ).model_dump(),
        )

    return [
        BranchSummary(
            id=branch.id,
            code=branch.code,
            name=branch.name,
            location=branch.location,
            transfer_cost_base_idr=float(branch.transfer_cost_base_idr),
            health_status="SAFE",
            expiring_batch_count=0,
            critical_ingredient_count=0,
        )
        for branch in branches
    ]


@app.post(
    "/api/demo/activate",
    tags=["Demo & Quota"],
    response_model=DemoActivateResponse,
    summary="Aktifkan Sesi Demo 1-Klik tanpa layar login pemblokir (FR-01, RULE-02)",
)
def post_demo_activate() -> DemoActivateResponse:
    """Issue a new 1-click demo session token and baseline Q1 status."""
    return activate_demo_session()


@app.get(
    "/api/demo/status",
    tags=["Demo & Quota"],
    response_model=DemoStatusResponse,
    summary="Ambil status sesi demo & kuota awal Q1 berdasarkan header X-Demo-Session",
)
def get_demo_session_status(
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> DemoStatusResponse:
    """Check whether the provided X-Demo-Session token is active."""
    return get_demo_status(x_demo_session)
