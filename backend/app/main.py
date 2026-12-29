"""DerwiGo FastAPI application entry point (backend.app.main:app)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.agent import create_agent_run, get_agent_run, stream_agent_run
from backend.app.config import get_settings
from backend.app.database import get_db, get_session_factory
from backend.app.demo_session import activate_demo_session, get_demo_status
from backend.app.models import Branch, Ingredient, Supplier
from backend.app.schemas import (
    AgentRunMode,
    AgentRunStartResponse,
    BranchSummary,
    DemoActivateResponse,
    DemoStatusResponse,
    ErrorResponse,
    HealthResponse,
    SupplierResponse,
    WhatIfRequest,
)
from backend.app.tools import calculate_effective_unit_price, resolve_what_if_params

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


@app.get(
    "/api/suppliers",
    tags=["Master Data"],
    response_model=list[SupplierResponse],
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
    summary="Daftar pemasok simulasi (Mock API) beserta harga, pengali tarif, MOQ, dan lead time",
)
def list_suppliers(
    db: Annotated[Session, Depends(get_db)],
    ingredient_id: Annotated[str | None, Query()] = None,
) -> list[SupplierResponse] | JSONResponse:
    """Return mock suppliers; computes effective unit_price_idr when ingredient_id is given."""
    try:
        ingredient: Ingredient | None = None
        if ingredient_id:
            ingredient = db.get(Ingredient, ingredient_id)
            if ingredient is None:
                return JSONResponse(
                    status_code=404,
                    content=ErrorResponse(
                        code="INGREDIENT_NOT_FOUND",
                        message=f"Bahan baku '{ingredient_id}' tidak ditemukan.",
                    ).model_dump(),
                )

        query = select(Supplier).order_by(Supplier.id.asc())
        if ingredient_id:
            query = query.where(
                (Supplier.ingredient_id == ingredient_id)
                | (Supplier.ingredient_id.is_(None))
            )
        suppliers = list(db.execute(query).scalars().all())
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                code="DATABASE_UNAVAILABLE",
                message="Katalog pemasok sementara tidak dapat dimuat dari database.",
            ).model_dump(),
        )

    results: list[SupplierResponse] = []
    for supplier in suppliers:
        unit_price = (
            calculate_effective_unit_price(supplier, ingredient)
            if ingredient is not None
            else supplier.unit_price_idr
        )
        results.append(
            SupplierResponse(
                id=supplier.id,
                name=supplier.name,
                tier=supplier.tier,  # type: ignore[arg-type]
                ingredient_id=supplier.ingredient_id,
                unit_price_idr=float(unit_price),
                price_multiplier=float(supplier.price_multiplier),
                moq_qty=float(supplier.moq_qty),
                lead_time_hours=int(supplier.lead_time_hours),
                is_mock_api=bool(supplier.is_mock_api),
            )
        )
    return results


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


@app.post(
    "/api/agent/what-if",
    tags=["AI Agent & SSE"],
    status_code=202,
    response_model=AgentRunStartResponse,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Picu skenario What-If Simulator untuk memulai 5 tool deterministik agen (FR-05, FR-06)",
)
def post_agent_what_if(
    payload: WhatIfRequest,
    db: Annotated[Session, Depends(get_db)],
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> AgentRunStartResponse | JSONResponse:
    """Validate demo session & targets, then register a lazy SSE agent run."""
    demo_status = get_demo_status(x_demo_session)
    if not demo_status.session_active or not x_demo_session:
        return JSONResponse(
            status_code=401,
            content=ErrorResponse(
                code="UNAUTHORIZED_DEMO",
                message=(
                    "Sesi Demo 1-Klik belum aktif. Aktifkan sesi demo terlebih dahulu "
                    "untuk menjalankan simulasi agen AI."
                ),
            ).model_dump(),
        )

    branch_id, ingredient_id, _, _ = resolve_what_if_params(payload)
    try:
        branch = db.get(Branch, branch_id)
        if branch is None:
            return JSONResponse(
                status_code=404,
                content=ErrorResponse(
                    code="BRANCH_NOT_FOUND",
                    message=f"Cabang target '{branch_id}' tidak ditemukan.",
                ).model_dump(),
            )
        ingredient = db.get(Ingredient, ingredient_id)
        if ingredient is None:
            return JSONResponse(
                status_code=404,
                content=ErrorResponse(
                    code="INGREDIENT_NOT_FOUND",
                    message=f"Bahan baku target '{ingredient_id}' tidak ditemukan.",
                ).model_dump(),
            )
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                code="DATABASE_UNAVAILABLE",
                message="Gagal memverifikasi data cabang atau bahan baku di database.",
            ).model_dump(),
        )

    active_settings = get_settings()
    mode: AgentRunMode = (
        "LIVE_GEMINI" if active_settings.gemini_api_key.strip() else "REPLAY_MODE"
    )
    run = create_agent_run(
        session_token=x_demo_session,
        request=payload,
        mode=mode,
    )
    return AgentRunStartResponse(
        run_id=run.run_id,
        stream_url=f"/api/agent/runs/{run.run_id}/stream",
        mode=run.mode,
        checkpoint_step=run.checkpoint_step,
    )


@app.get(
    "/api/agent/runs/{run_id}/stream",
    tags=["AI Agent & SSE"],
    response_model=None,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
    summary="Aliran real-time Server-Sent Events (SSE) untuk Agent Thought Trace (5 Tool Calling)",
)
def get_agent_run_stream(
    run_id: str,
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> StreamingResponse | JSONResponse:
    """Stream deterministic 5-tool AgentTraceEvents (or replay buffered events safely)."""
    run = get_agent_run(run_id)
    if run is None:
        return JSONResponse(
            status_code=404,
            content=ErrorResponse(
                code="AGENT_RUN_NOT_FOUND",
                message=f"Sesi eksekusi agen '{run_id}' tidak ditemukan.",
            ).model_dump(),
        )
    if run.status == "RUNNING":
        return JSONResponse(
            status_code=409,
            content=ErrorResponse(
                code="AGENT_RUN_IN_PROGRESS",
                message="Eksekusi agen untuk run_id ini sedang berjalan di koneksi lain.",
            ).model_dump(),
        )

    return StreamingResponse(
        stream_agent_run(run, session_factory=session_factory),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
