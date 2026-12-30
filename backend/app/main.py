"""DerwiGo FastAPI application entry point (backend.app.main:app)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from backend.app.agent import (
    create_agent_run,
    get_agent_run,
    get_agent_run_status,
    retry_agent_run,
    stream_agent_run,
)
from backend.app.config import get_settings
from backend.app.database import get_db, get_session_factory
from backend.app.demo_session import (
    acquire_agent_run_quota,
    activate_demo_session,
    get_demo_status,
    is_demo_session_active,
    normalize_session_token,
)
from backend.app.dependencies import ApiError, require_demo_session
from backend.app.models import Branch, Ingredient
from backend.app.routers import (
    audit_logs,
    hitl,
    inventory,
    logistics,
    master_data,
    mock_suppliers,
)
from backend.app.schemas import (
    AgentRunStartResponse,
    AgentRunStatusResponse,
    DemoActivateResponse,
    DemoResetResponse,
    DemoStatusResponse,
    ErrorResponse,
    HealthResponse,
    WhatIfRequest,
)
from backend.app.services import hitl_service
from backend.app.tools import resolve_what_if_params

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
    responses={503: {"model": ErrorResponse}},
    summary="Aktifkan Sesi Demo 1-Klik tanpa layar login pemblokir (FR-01, RULE-02)",
)
def post_demo_activate(
    db: Annotated[Session, Depends(get_db)],
) -> DemoActivateResponse:
    """Issue a new persistent 1-click demo session token and live WIB Q1 status."""
    return activate_demo_session(db=db)


@app.get(
    "/api/demo/status",
    tags=["Demo & Quota"],
    operation_id="getDemoStatus",
    response_model=DemoStatusResponse,
    responses={503: {"model": ErrorResponse}},
    summary="Ambil status sesi demo & kuota Q1 WIB aktual berdasarkan header X-Demo-Session",
)
def get_demo_session_status(
    db: Annotated[Session, Depends(get_db)],
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> DemoStatusResponse:
    """Check whether the provided X-Demo-Session token is active and report WIB daily quota."""
    return get_demo_status(x_demo_session, db=db)


@app.post(
    "/api/demo/reset",
    tags=["Demo & Quota"],
    operation_id="resetDemoSimulation",
    response_model=DemoResetResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Reset seluruh 10 tabel simulasi ke kondisi awal bersih + bersihkan agent runs (FR-03, RULE-12)",
)
def post_demo_reset(
    db: Annotated[Session, Depends(get_db)],
) -> DemoResetResponse:
    """Restore synthetic baseline atomically while keeping active demo session & quota intact."""
    return hitl_service.execute_demo_reset(db=db)


@app.post(
    "/api/agent/what-if",
    tags=["AI Agent & SSE"],
    operation_id="triggerWhatIfSimulation",
    status_code=202,
    response_model=AgentRunStartResponse,
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        429: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Picu skenario What-If Simulator untuk memulai 5 tool deterministik agen (FR-05, FR-06, FR-13)",
)
def post_agent_what_if(
    payload: WhatIfRequest,
    db: Annotated[Session, Depends(get_db)],
    x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None,
) -> AgentRunStartResponse | JSONResponse:
    """Validate demo session & targets, enforce Q1 quota/cooldown, then register SSE run."""
    token = normalize_session_token(x_demo_session)
    if not token or not is_demo_session_active(db, token):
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
        quota_decision = acquire_agent_run_quota(
            db=db,
            session_token=token,
            commit=False,
        )
        run = create_agent_run(
            session_token=token,
            request=payload,
            mode=quota_decision.mode,
            db=db,
            commit=True,
        )
    except ApiError:
        db.rollback()
        raise
    except SQLAlchemyError:
        db.rollback()
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                code="DATABASE_UNAVAILABLE",
                message="Gagal memverifikasi kuota atau menyimpan sesi eksekusi agen di database.",
            ).model_dump(),
        )
    return AgentRunStartResponse(
        run_id=run.run_id,
        stream_url=f"/api/agent/runs/{run.run_id}/stream",
        mode=run.mode,
        checkpoint_step=run.checkpoint_step,
        replay_reason=quota_decision.replay_reason,
        quota_status=quota_decision.quota_status,
    )


@app.get(
    "/api/agent/runs/{run_id}",
    tags=["AI Agent & SSE"],
    operation_id="getAgentRunStatus",
    response_model=AgentRunStatusResponse,
    responses={
        404: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Status & checkpoint DB satu sesi eksekusi agen (mode read-only preview)",
)
def get_agent_run_status_endpoint(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> AgentRunStatusResponse:
    return get_agent_run_status(run_id=run_id, db=db)


@app.post(
    "/api/agent/runs/{run_id}/retry",
    tags=["AI Agent & SSE"],
    operation_id="retryAgentRun",
    status_code=202,
    response_model=AgentRunStartResponse,
    dependencies=[Depends(require_demo_session)],
    responses={
        401: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Siapkan pemulihan Retry dari checkpoint DB terakhir untuk eksekusi agen FAILED (FR-10, RULE-10)",
)
def post_agent_run_retry(
    run_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> AgentRunStartResponse:
    return retry_agent_run(run_id=run_id, db=db)


@app.get(
    "/api/agent/runs/{run_id}/stream",
    tags=["AI Agent & SSE"],
    operation_id="streamAgentThoughtTrace",
    response_model=None,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Aliran real-time Server-Sent Events (SSE) untuk Agent Thought Trace (5 Tool Calling)",
)
def get_agent_run_stream(
    run_id: str,
    session_factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> StreamingResponse | JSONResponse:
    """Stream deterministic 5-tool AgentTraceEvents (or resume/replay from DB checkpoint)."""
    try:
        with session_factory() as db:
            run = get_agent_run(run_id, db=db)
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content=ErrorResponse(
                code="DATABASE_UNAVAILABLE",
                message="Gagal memuat sesi eksekusi agen dari database.",
            ).model_dump(),
        )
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


app.include_router(master_data.router)
app.include_router(inventory.router)
app.include_router(mock_suppliers.router)
app.include_router(hitl.router)
app.include_router(logistics.router)
app.include_router(audit_logs.router)
