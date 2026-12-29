"""DerwiGo FastAPI application entry point (backend.app.main:app)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.demo_session import activate_demo_session, get_demo_status
from backend.app.dependencies import ApiError
from backend.app.routers import inventory, master_data, mock_suppliers
from backend.app.schemas import (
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


@app.exception_handler(ApiError)
def handle_api_error(_request: Request, exc: ApiError) -> JSONResponse:
    """Render domain errors consistently as ErrorResponse without leaking internals."""
    return JSONResponse(
        status_code=exc.status_code,
        content=ErrorResponse(
            code=exc.code,
            message=exc.message,
            detail=exc.detail,
        ).model_dump(),
    )


@app.exception_handler(RequestValidationError)
def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    """Render Pydantic/FastAPI 422 errors in the same ErrorResponse contract."""
    return JSONResponse(
        status_code=422,
        content=ErrorResponse(
            code="VALIDATION_ERROR",
            message="Data input tidak valid. Periksa kembali field yang dikirim.",
            detail={"errors": jsonable_encoder(exc.errors())},
        ).model_dump(),
    )


@app.exception_handler(IntegrityError)
def handle_integrity_error(_request: Request, _exc: IntegrityError) -> JSONResponse:
    """Fallback sanitizer so unexpected DB constraint errors never leak raw SQL as 500."""
    return JSONResponse(
        status_code=409,
        content=ErrorResponse(
            code="INTEGRITY_CONFLICT",
            message="Operasi ditolak karena konflik batasan integritas data di database.",
        ).model_dump(),
    )


@app.get(
    "/api/health",
    tags=["System"],
    operation_id="getHealth",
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


@app.post(
    "/api/demo/activate",
    tags=["Demo & Quota"],
    operation_id="activateDemoSession",
    response_model=DemoActivateResponse,
    summary="Aktifkan Sesi Demo 1-Klik tanpa layar login pemblokir (FR-01, RULE-02)",
)
def post_demo_activate() -> DemoActivateResponse:
    """Issue a new 1-click demo session token and baseline Q1 status."""
    return activate_demo_session()


@app.get(
    "/api/demo/status",
    tags=["Demo & Quota"],
    operation_id="getDemoStatus",
    response_model=DemoStatusResponse,
    summary="Ambil status sesi demo & kuota awal Q1 berdasarkan header X-Demo-Session",
)
def get_demo_session_status(
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> DemoStatusResponse:
    """Check whether the provided X-Demo-Session token is active."""
    return get_demo_status(x_demo_session)


app.include_router(master_data.router)
app.include_router(inventory.router)
app.include_router(mock_suppliers.router)
