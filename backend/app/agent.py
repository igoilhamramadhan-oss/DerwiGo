"""Gemini Tool Calling orchestrator, DB-backed AgentRun checkpoints, & SSE stream.

Architecture decisions locked in /design-review #8 & #20:
- 1A: Manual multi-turn Gemini Tool Calling (automatic_function_calling disabled)
  in a flat 5-step loop (<= 5 Gemini HTTP round-trips) with server-side RunContext.
- 2A: Lazy synchronous SSE generator with short-lived SQLAlchemy sessions per step.
- Isu 4 Opsi 1 (#20): DB-first write-through persistence to `agent_runs` with optional
  `_AGENT_RUNS` mirror (preserving existing tests) and grounded checkpoint resume
  strictly from `TOOL_SEQUENCE[checkpoint_step:]`.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.dependencies import ApiError
from backend.app.models import AgentRun
from backend.app.schemas import (
    AgentRunMode,
    AgentRunStartResponse,
    AgentRunStatus,
    AgentRunStatusResponse,
    AgentToolName,
    AgentTraceEvent,
    AgentTraceStatus,
    WhatIfRequest,
)
from backend.app.tools import (
    DEFAULT_SHELF_LIFE_HOURS,
    TOOL_SEQUENCE,
    ZERO,
    RunContext,
    audit_inventory_and_pos,
    calculate_shelf_life_procurement,
    compare_supplier_catalog,
    evaluate_internal_transfer,
    resolve_what_if_params,
    stage_operational_drafts,
)

MAX_CHECKPOINT_STEP = len(TOOL_SEQUENCE)

SANITIZED_GEMINI_ERROR_MESSAGE = (
    "Panggilan ke layanan Gemini gagal atau melebihi batas waktu. "
    "Checkpoint langkah sebelumnya tersimpan aman untuk pemulihan Retry."
)
SANITIZED_DB_ERROR_MESSAGE = (
    "Gagal mengakses atau memvalidasi data di database saat menjalankan evaluasi agen. "
    "Checkpoint langkah sebelumnya tersimpan aman untuk pemulihan Retry."
)

SYSTEM_INSTRUCTION = (
    "Anda adalah Agen AI Mitigasi Risiko Stok & Pengadaan DerwiGo untuk bisnis kuliner "
    "multi-cabang. Jalankan tepat 5 tool secara berurutan: "
    "1) audit_inventory_and_pos, "
    "2) evaluate_internal_transfer, "
    "3) compare_supplier_catalog, "
    "4) calculate_shelf_life_procurement, "
    "5) stage_operational_drafts. "
    "Panggil tepat SATU tool per giliran. Seluruh angka dihitung secara deterministik oleh "
    "server; pada langkah ke-5 tulis reasoning_summary berbahasa Indonesia yang ringkas, "
    "akurat, dan merujuk hasil nyata 4 langkah sebelumnya sebelum berhenti di PENDING_APPROVAL."
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017 — Python 3.10 compatibility


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)  # noqa: UP017
    return dt.astimezone(timezone.utc)  # noqa: UP017


def _parse_iso_utc(raw: str | None) -> datetime | None:
    """Parse ISO-8601 UTC string safely on Python 3.10 (handles trailing 'Z')."""
    if not raw:
        return None
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))  # noqa: FURB162
    return _ensure_utc(parsed)


def _parse_uuid_or_none(raw: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None


def _to_decimal(raw: Any, default: Decimal = ZERO) -> Decimal:
    if raw is None:
        return default
    return Decimal(str(raw))


@dataclass
class RunRecord:
    """Execution state & checkpoint record synced with the `agent_runs` DB table."""

    run_id: uuid.UUID
    session_token: str
    request: WhatIfRequest
    mode: AgentRunMode
    context: RunContext
    status: AgentRunStatus = "PENDING"
    checkpoint_step: int = 0
    events: list[AgentTraceEvent] = field(default_factory=list)
    draft_id: uuid.UUID | None = None
    error_message: str | None = None
    created_at: datetime = field(default_factory=_utc_now)
    updated_at: datetime = field(default_factory=_utc_now)


_AGENT_RUNS: dict[str, RunRecord] = {}


def serialize_run_context(ctx: RunContext) -> dict[str, Any]:
    """Serialize RunContext with full Decimal precision as strings for JSONB storage."""
    return {
        "scenario_code": ctx.scenario_code,
        "target_branch_id": ctx.target_branch_id,
        "target_ingredient_id": ctx.target_ingredient_id,
        "demand_multiplier": str(ctx.demand_multiplier),
        "replay_mode": bool(ctx.replay_mode),
        "reject_feedback": ctx.reject_feedback,
        "initial_reject_count": int(ctx.initial_reject_count),
        "avoid_supplier_id": ctx.avoid_supplier_id,
        "avoid_source_branch_id": ctx.avoid_source_branch_id,
        "prefer_fastest_lead_time": bool(ctx.prefer_fastest_lead_time),
        "snapshot_timestamp": (
            _ensure_utc(ctx.snapshot_timestamp).isoformat()
            if ctx.snapshot_timestamp is not None
            else None
        ),
        "ingredient_name": ctx.ingredient_name,
        "ingredient_unit": ctx.ingredient_unit,
        "unit_cost_idr": str(ctx.unit_cost_idr),
        "safety_stock_qty": str(ctx.safety_stock_qty),
        "default_shelf_life_hours": int(ctx.default_shelf_life_hours),
        "burn_rate_source": ctx.burn_rate_source,
        "base_burn_rate_per_hour": str(ctx.base_burn_rate_per_hour),
        "effective_burn_rate_per_hour": str(ctx.effective_burn_rate_per_hour),
        "projected_demand_24h": str(ctx.projected_demand_24h),
        "current_valid_stock_qty": str(ctx.current_valid_stock_qty),
        "net_deficit_qty": str(ctx.net_deficit_qty),
        "target_earliest_hours_to_expiry": (
            str(ctx.target_earliest_hours_to_expiry)
            if ctx.target_earliest_hours_to_expiry is not None
            else None
        ),
        "source_branch_id": ctx.source_branch_id,
        "locked_batch_id": ctx.locked_batch_id,
        "locked_batch_hours_to_expiry": (
            str(ctx.locked_batch_hours_to_expiry)
            if ctx.locked_batch_hours_to_expiry is not None
            else None
        ),
        "proposed_transfer_qty": str(ctx.proposed_transfer_qty),
        "estimated_transfer_cost_idr": str(ctx.estimated_transfer_cost_idr),
        "saved_waste_value_idr": str(ctx.saved_waste_value_idr),
        "supplier_offers": list(ctx.supplier_offers),
        "proposed_supplier_id": ctx.proposed_supplier_id,
        "proposed_po_qty": str(ctx.proposed_po_qty),
        "estimated_po_cost_idr": str(ctx.estimated_po_cost_idr),
        "waste_risk_warning": bool(ctx.waste_risk_warning),
        "shelf_life_capped": bool(ctx.shelf_life_capped),
        "draft_id": str(ctx.draft_id) if ctx.draft_id is not None else None,
        "reasoning_summary": ctx.reasoning_summary,
    }


def deserialize_run_context(
    data: dict[str, Any],
    *,
    run_id: uuid.UUID,
    request: WhatIfRequest,
    mode: AgentRunMode,
) -> RunContext:
    """Rehydrate a full RunContext from persisted `agent_runs.context_json`."""
    branch_id, ingredient_id, multiplier, overlay = resolve_what_if_params(request)
    raw_draft_id = data.get("draft_id")
    parsed_draft_id = _parse_uuid_or_none(raw_draft_id) if raw_draft_id else None
    raw_target_expiry = data.get("target_earliest_hours_to_expiry")
    raw_locked_expiry = data.get("locked_batch_hours_to_expiry")

    return RunContext(
        run_id=run_id,
        scenario_code=str(data.get("scenario_code") or request.scenario_code),
        target_branch_id=str(data.get("target_branch_id") or branch_id),
        target_ingredient_id=str(data.get("target_ingredient_id") or ingredient_id),
        demand_multiplier=_to_decimal(data.get("demand_multiplier"), multiplier),
        overlay=overlay,
        replay_mode=bool(data.get("replay_mode", mode == "REPLAY_MODE")),
        reject_feedback=data.get("reject_feedback", request.reject_feedback),
        initial_reject_count=int(data.get("initial_reject_count", 0)),
        avoid_supplier_id=data.get("avoid_supplier_id"),
        avoid_source_branch_id=data.get("avoid_source_branch_id"),
        prefer_fastest_lead_time=bool(data.get("prefer_fastest_lead_time", False)),
        snapshot_timestamp=_parse_iso_utc(data.get("snapshot_timestamp")),
        ingredient_name=str(data.get("ingredient_name", "")),
        ingredient_unit=str(data.get("ingredient_unit", "")),
        unit_cost_idr=_to_decimal(data.get("unit_cost_idr")),
        safety_stock_qty=_to_decimal(data.get("safety_stock_qty")),
        default_shelf_life_hours=int(
            data.get("default_shelf_life_hours", DEFAULT_SHELF_LIFE_HOURS)
        ),
        burn_rate_source=str(data.get("burn_rate_source", "")),
        base_burn_rate_per_hour=_to_decimal(data.get("base_burn_rate_per_hour")),
        effective_burn_rate_per_hour=_to_decimal(
            data.get("effective_burn_rate_per_hour")
        ),
        projected_demand_24h=_to_decimal(data.get("projected_demand_24h")),
        current_valid_stock_qty=_to_decimal(data.get("current_valid_stock_qty")),
        net_deficit_qty=_to_decimal(data.get("net_deficit_qty")),
        target_earliest_hours_to_expiry=(
            Decimal(str(raw_target_expiry)) if raw_target_expiry is not None else None
        ),
        source_branch_id=data.get("source_branch_id"),
        locked_batch_id=data.get("locked_batch_id"),
        locked_batch_hours_to_expiry=(
            Decimal(str(raw_locked_expiry)) if raw_locked_expiry is not None else None
        ),
        proposed_transfer_qty=_to_decimal(data.get("proposed_transfer_qty")),
        estimated_transfer_cost_idr=_to_decimal(data.get("estimated_transfer_cost_idr")),
        saved_waste_value_idr=_to_decimal(data.get("saved_waste_value_idr")),
        supplier_offers=list(data.get("supplier_offers") or []),
        proposed_supplier_id=data.get("proposed_supplier_id"),
        proposed_po_qty=_to_decimal(data.get("proposed_po_qty")),
        estimated_po_cost_idr=_to_decimal(data.get("estimated_po_cost_idr")),
        waste_risk_warning=bool(data.get("waste_risk_warning", False)),
        shelf_life_capped=bool(data.get("shelf_life_capped", False)),
        draft_id=parsed_draft_id,
        reasoning_summary=str(data.get("reasoning_summary", "")),
    )


def _serialize_events(events: list[AgentTraceEvent]) -> list[dict[str, Any]]:
    return [event.model_dump(mode="json") for event in events]


def _deserialize_events(raw_events: list[dict[str, Any]] | None) -> list[AgentTraceEvent]:
    return [AgentTraceEvent.model_validate(item) for item in (raw_events or [])]


def _persist_run_record(
    db: Session,
    record: RunRecord,
    *,
    commit: bool = True,
) -> None:
    """Upsert one RunRecord into `agent_runs`."""
    record.updated_at = _utc_now()
    existing = db.get(AgentRun, record.run_id)
    serialized_req = record.request.model_dump(mode="json")
    serialized_ctx = serialize_run_context(record.context)
    serialized_events = _serialize_events(record.events)

    if existing is None:
        row = AgentRun(
            run_id=record.run_id,
            session_token=record.session_token,
            scenario_code=record.context.scenario_code,
            request_json=serialized_req,
            mode=record.mode,
            status=record.status,
            checkpoint_step=record.checkpoint_step,
            context_json=serialized_ctx,
            events_json=serialized_events,
            draft_id=record.draft_id,
            error_message=record.error_message,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )
        db.add(row)
    else:
        existing.status = record.status
        existing.checkpoint_step = record.checkpoint_step
        existing.context_json = serialized_ctx
        existing.events_json = serialized_events
        existing.draft_id = record.draft_id
        existing.error_message = record.error_message
        existing.updated_at = record.updated_at

    if commit:
        db.commit()
    else:
        db.flush()


def _load_run_record_from_db(db: Session, run_id: str) -> RunRecord | None:
    """Load one RunRecord from `agent_runs` safely (non-UUID strings return None)."""
    parsed_id = _parse_uuid_or_none(run_id)
    if parsed_id is None:
        return None
    row = db.get(AgentRun, parsed_id)
    if row is None:
        return None

    request = WhatIfRequest.model_validate(row.request_json)
    mode: AgentRunMode = row.mode  # type: ignore[assignment]
    context = deserialize_run_context(
        dict(row.context_json or {}),
        run_id=row.run_id,
        request=request,
        mode=mode,
    )
    return RunRecord(
        run_id=row.run_id,
        session_token=row.session_token,
        request=request,
        mode=mode,
        context=context,
        status=row.status,  # type: ignore[arg-type]
        checkpoint_step=int(row.checkpoint_step),
        events=_deserialize_events(row.events_json),
        draft_id=row.draft_id,
        error_message=row.error_message,
        created_at=_ensure_utc(row.created_at),
        updated_at=_ensure_utc(row.updated_at),
    )


def _persist_checkpoint(
    session_factory: Callable[[], Session],
    run: RunRecord,
) -> None:
    """Persist run progress using a short-lived DB session and update the RAM mirror."""
    with session_factory() as db:
        _persist_run_record(db, run, commit=True)
    _AGENT_RUNS[str(run.run_id)] = run


def _format_sse(event: AgentTraceEvent) -> str:
    """Format an AgentTraceEvent into standard EventSource-compatible SSE wire text."""
    return f"data: {event.model_dump_json()}\n\n"


def create_agent_run(
    *,
    session_token: str,
    request: WhatIfRequest,
    mode: AgentRunMode,
    db: Session | None = None,
    commit: bool = True,
    initial_reject_count: int = 0,
    avoid_supplier_id: str | None = None,
    avoid_source_branch_id: str | None = None,
    prefer_fastest_lead_time: bool = False,
) -> RunRecord:
    """Create and persist a new PENDING RunRecord with server-generated UUID."""
    run_id = uuid.uuid4()
    branch_id, ingredient_id, multiplier, overlay = resolve_what_if_params(request)
    context = RunContext(
        run_id=run_id,
        scenario_code=request.scenario_code,
        target_branch_id=branch_id,
        target_ingredient_id=ingredient_id,
        demand_multiplier=multiplier,
        overlay=overlay,
        replay_mode=(mode == "REPLAY_MODE"),
        reject_feedback=request.reject_feedback,
        initial_reject_count=initial_reject_count,
        avoid_supplier_id=avoid_supplier_id,
        avoid_source_branch_id=avoid_source_branch_id,
        prefer_fastest_lead_time=prefer_fastest_lead_time,
    )
    now = _utc_now()
    record = RunRecord(
        run_id=run_id,
        session_token=session_token,
        request=request,
        mode=mode,
        context=context,
        created_at=now,
        updated_at=now,
    )
    if db is not None:
        _persist_run_record(db, record, commit=commit)
    _AGENT_RUNS[str(run_id)] = record
    return record


def get_agent_run(run_id: str, db: Session | None = None) -> RunRecord | None:
    """Fetch a RunRecord (preserving active in-process RUNNING status, else DB-first)."""
    cached = _AGENT_RUNS.get(str(run_id))
    if cached is not None and cached.status == "RUNNING":
        return cached
    if db is not None:
        loaded = _load_run_record_from_db(db, run_id)
        if loaded is not None:
            _AGENT_RUNS[str(loaded.run_id)] = loaded
            return loaded
    return cached


def clear_agent_runs() -> None:
    """Clear all in-memory mirror runs (used by reset post-commit and pytest isolation)."""
    _AGENT_RUNS.clear()


def has_active_agent_run(db: Session | None = None) -> bool:
    """Return True if any agent SSE run is RUNNING in memory or persisted in `agent_runs`."""
    if any(run.status == "RUNNING" for run in _AGENT_RUNS.values()):
        return True
    if db is not None:
        running_id = db.scalars(
            select(AgentRun.run_id).where(AgentRun.status == "RUNNING").limit(1)
        ).first()
        return running_id is not None
    return False


def get_agent_run_status(run_id: str, db: Session) -> AgentRunStatusResponse:
    """Return persisted agent run checkpoint & event trace (public read-only preview)."""
    try:
        record = get_agent_run(run_id, db=db)
    except SQLAlchemyError as exc:
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Status eksekusi agen sementara tidak dapat dimuat dari database.",
        ) from exc

    if record is None:
        raise ApiError(
            status_code=404,
            code="AGENT_RUN_NOT_FOUND",
            message=f"Sesi eksekusi agen '{run_id}' tidak ditemukan.",
        )

    return AgentRunStatusResponse(
        run_id=record.run_id,
        scenario_code=record.context.scenario_code,
        mode=record.mode,
        status=record.status,
        checkpoint_step=record.checkpoint_step,
        draft_id=record.draft_id,
        error_message=record.error_message,
        events=list(record.events),
        created_at=_ensure_utc(record.created_at),
        updated_at=_ensure_utc(record.updated_at),
    )


def retry_agent_run(run_id: str, db: Session) -> AgentRunStartResponse:
    """Re-arm a FAILED agent run from its DB checkpoint so SSE resumes at step k+1."""
    try:
        record = get_agent_run(run_id, db=db)
        if record is None:
            raise ApiError(
                status_code=404,
                code="AGENT_RUN_NOT_FOUND",
                message=f"Sesi eksekusi agen '{run_id}' tidak ditemukan.",
            )
        if record.status != "FAILED":
            raise ApiError(
                status_code=409,
                code="AGENT_RUN_NOT_RETRYABLE",
                message=(
                    f"Eksekusi agen '{run_id}' berstatus '{record.status}' "
                    "(hanya eksekusi berstatus FAILED yang dapat diulang via Retry)."
                ),
                detail={
                    "run_id": str(record.run_id),
                    "current_status": record.status,
                },
            )

        record.status = "PENDING"
        record.error_message = None
        record.events = [
            evt
            for evt in record.events
            if evt.step_index <= record.checkpoint_step and evt.status != "FAILED"
        ]
        _persist_run_record(db, record, commit=True)
        _AGENT_RUNS[str(record.run_id)] = record
    except ApiError:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal menyiapkan pemulihan Retry dari checkpoint database.",
        ) from exc

    return AgentRunStartResponse(
        run_id=record.run_id,
        stream_url=f"/api/agent/runs/{record.run_id}/stream",
        mode=record.mode,
        checkpoint_step=record.checkpoint_step,
    )


def build_gemini_client(api_key: str) -> Any:
    """Instantiate the official google-genai client with bounded HTTP timeout."""
    from google import genai
    from google.genai import types

    timeout_ms = int(get_settings().gemini_timeout_seconds * 1000)
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=timeout_ms),
    )


def _build_gemini_config() -> Any:
    """Build GenerateContentConfig with 5 control-only declarations & disabled auto-calling."""
    from google.genai import types

    note_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "step_note": types.Schema(
                type=types.Type.STRING,
                description="Catatan singkat alasan memanggil langkah evaluasi ini.",
            )
        },
    )
    stage_schema = types.Schema(
        type=types.Type.OBJECT,
        properties={
            "reasoning_summary": types.Schema(
                type=types.Type.STRING,
                description=(
                    "Ringkasan keputusan bahasa Indonesia untuk Kartu Keputusan HITL "
                    "berdasarkan angka hasil 4 langkah sebelumnya."
                ),
            )
        },
        required=["reasoning_summary"],
    )

    declarations = [
        types.FunctionDeclaration(
            name="audit_inventory_and_pos",
            description="Langkah 1: Audit burn rate 24 jam, batch FEFO, dan defisit bersih.",
            parameters=note_schema,
        ),
        types.FunctionDeclaration(
            name="evaluate_internal_transfer",
            description="Langkah 2: Evaluasi transfer FEFO anti-waste antar cabang (RULE-04).",
            parameters=note_schema,
        ),
        types.FunctionDeclaration(
            name="compare_supplier_catalog",
            description="Langkah 3: Bandingkan harga efektif, MOQ, dan lead time 3 pemasok.",
            parameters=note_schema,
        ),
        types.FunctionDeclaration(
            name="calculate_shelf_life_procurement",
            description="Langkah 4: Hitung volume PO aman vs umur simpan & MOQ (RULE-05).",
            parameters=note_schema,
        ),
        types.FunctionDeclaration(
            name="stage_operational_drafts",
            description="Langkah 5: Simpan 1 draf PENDING_APPROVAL ke hitl_queue (RULE-06).",
            parameters=stage_schema,
        ),
    ]

    return types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=[types.Tool(function_declarations=declarations)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        temperature=0.1,
    )


def _execute_deterministic_tool(
    tool_name: AgentToolName,
    session_factory: Callable[[], Session],
    ctx: RunContext,
    reasoning_summary: str = "",
) -> dict[str, Any]:
    """Run one deterministic tool inside a short-lived SQLAlchemy session."""
    with session_factory() as db:
        if tool_name == "audit_inventory_and_pos":
            return audit_inventory_and_pos(db, ctx)
        if tool_name == "evaluate_internal_transfer":
            return evaluate_internal_transfer(db, ctx)
        if tool_name == "compare_supplier_catalog":
            return compare_supplier_catalog(db, ctx)
        if tool_name == "calculate_shelf_life_procurement":
            return calculate_shelf_life_procurement(db, ctx)
        return stage_operational_drafts(db, ctx, reasoning_summary=reasoning_summary)


def _summarize_tool_step(
    tool_name: AgentToolName,
    output: dict[str, Any],
    *,
    replay: bool,
) -> str:
    prefix = "[Mode Cadangan Deterministik] " if replay else ""
    if tool_name == "audit_inventory_and_pos":
        return (
            f"{prefix}Audit {output.get('target_branch_id')} selesai: "
            f"defisit bersih {output.get('net_deficit_qty')} {output.get('unit', '')}."
        )
    if tool_name == "evaluate_internal_transfer":
        if output.get("transfer_feasible"):
            return (
                f"{prefix}Transfer FEFO layak: {output.get('proposed_transfer_qty')} "
                f"dari {output.get('source_branch_id')} ({output.get('locked_batch_id')})."
            )
        return f"{prefix}Tidak ada transfer internal layak: {output.get('reason', '')}"
    if tool_name == "compare_supplier_catalog":
        offers = output.get("offers", [])
        available_count = sum(1 for item in offers if item.get("status") == "available")
        return (
            f"{prefix}Katalog pemasok dibandingkan: {available_count} dari "
            f"{len(offers)} pemasok berstatus available."
        )
    if tool_name == "calculate_shelf_life_procurement":
        warning_note = " (WASTE_RISK_WARNING aktif)" if output.get("waste_risk_warning") else ""
        return (
            f"{prefix}Kalkulasi PO selesai: {output.get('proposed_po_qty')} via "
            f"{output.get('proposed_supplier_id') or 'tanpa PO'}{warning_note}."
        )
    return f"{prefix}Draf keputusan HITL disimpan dengan status PENDING_APPROVAL."


def _extract_reasoning_summary(response: Any) -> str:
    """Extract optional Indonesian reasoning text from Gemini's step-5 function call."""
    function_calls = getattr(response, "function_calls", None) or []
    for call in function_calls:
        args = getattr(call, "args", None)
        if isinstance(args, dict):
            summary = args.get("reasoning_summary")
            if isinstance(summary, str) and summary.strip():
                return summary.strip()

    text_val = getattr(response, "text", None)
    if isinstance(text_val, str) and text_val.strip():
        return text_val.strip()
    return ""


def _append_tool_response_turn(
    contents: list[Any],
    response: Any,
    tool_name: AgentToolName,
    tool_output: dict[str, Any],
) -> None:
    """Append a protocol-valid next turn to Gemini conversation history."""
    from google.genai import types

    function_calls = getattr(response, "function_calls", None) or []
    exact_match = (
        len(function_calls) == 1
        and getattr(function_calls[0], "name", None) == tool_name
    )

    if exact_match:
        candidates = getattr(response, "candidates", None) or []
        if candidates and getattr(candidates[0], "content", None) is not None:
            contents.append(candidates[0].content)
        fn_response_part = types.Part.from_function_response(
            name=tool_name,
            response={"result": tool_output},
        )
        contents.append(types.Content(role="user", parts=[fn_response_part]))
        return

    serialized_output = json.dumps(tool_output, ensure_ascii=False)
    fallback_part = types.Part.from_text(
        text=(
            f"Server telah menjalankan langkah deterministik '{tool_name}' "
            f"dengan hasil terverifikasi: {serialized_output}. "
            "Lanjutkan dengan memanggil tool langkah berikutnya."
        )
    )
    contents.append(types.Content(role="user", parts=[fallback_part]))


def _format_constraint_notes(ctx: RunContext) -> str:
    notes: list[str] = []
    if ctx.reject_feedback:
        notes.append(f"Catatan koreksi Manajer: {ctx.reject_feedback}")
    if ctx.avoid_supplier_id:
        notes.append(f"Pemasok dikecualikan: {ctx.avoid_supplier_id}")
    if ctx.avoid_source_branch_id:
        notes.append(f"Cabang donor dikecualikan: {ctx.avoid_source_branch_id}")
    if ctx.prefer_fastest_lead_time:
        notes.append("Prioritas koreksi: utamakan pemasok dengan lead time tercepat.")
    return ("\n" + "\n".join(notes)) if notes else ""


def _build_initial_prompt(run: RunRecord) -> str:
    ctx = run.context
    return (
        f"Skenario What-If: {ctx.scenario_code}\n"
        f"Deskripsi: {ctx.overlay.description}\n"
        f"Cabang Target: {ctx.target_branch_id}\n"
        f"Bahan Baku Target: {ctx.target_ingredient_id}\n"
        f"Pengali Permintaan: {ctx.demand_multiplier}x"
        f"{_format_constraint_notes(ctx)}\n"
        "Mulai langkah 1 dengan memanggil audit_inventory_and_pos."
    )


def _build_checkpoint_resume_prompt(run: RunRecord) -> str:
    """Build one grounded prompt summarizing steps 1..checkpoint_step for Retry resume."""
    ctx = run.context
    next_step_idx = min(run.checkpoint_step + 1, MAX_CHECKPOINT_STEP)
    next_tool = TOOL_SEQUENCE[next_step_idx - 1]
    completed_summaries: list[str] = []
    for evt in run.events:
        if evt.step_index <= run.checkpoint_step and evt.status in ("COMPLETED", "REPLAYED"):
            payload_text = (
                json.dumps(evt.tool_output, ensure_ascii=False)
                if evt.tool_output is not None
                else "{}"
            )
            completed_summaries.append(
                f"- Langkah {evt.step_index} ({evt.tool_name}): {evt.summary} | data={payload_text}"
            )

    history_block = "\n".join(completed_summaries) or "(Checkpoint konteks dimuat dari DB)"
    return (
        f"Lanjutkan evaluasi dari checkpoint DB (langkah 1..{run.checkpoint_step} sudah selesai).\n"
        f"Skenario: {ctx.scenario_code} | Cabang: {ctx.target_branch_id} | "
        f"Bahan: {ctx.target_ingredient_id} | Pengali: {ctx.demand_multiplier}x"
        f"{_format_constraint_notes(ctx)}\n"
        f"Hasil terverifikasi langkah sebelumnya:\n{history_block}\n"
        f"JANGAN mengulang langkah yang sudah selesai. Langsung panggil langkah "
        f"{next_step_idx}: {next_tool}."
    )


def _emit_event(
    run: RunRecord,
    step_index: int,
    tool_name: AgentToolName,
    status: AgentTraceStatus,
    summary: str,
    *,
    tool_output: dict[str, Any] | None = None,
    draft_id: uuid.UUID | None = None,
) -> str:
    """Append an AgentTraceEvent to run.events and format it as an SSE frame."""
    event = AgentTraceEvent(
        run_id=run.run_id,
        step_index=step_index,
        tool_name=tool_name,
        status=status,
        summary=summary,
        tool_output=tool_output,
        draft_id=draft_id,
        replay_mode=(run.mode == "REPLAY_MODE"),
        timestamp=_utc_now(),
    )
    run.events.append(event)
    return _format_sse(event)


def _fail_run(
    run: RunRecord,
    step_index: int,
    tool_name: AgentToolName,
    message: str,
    session_factory: Callable[[], Session] | None = None,
) -> str:
    """Record sanitized FAILED status + checkpoint_step, persist to DB, and return SSE frame."""
    run.status = "FAILED"
    run.checkpoint_step = max(0, step_index - 1)
    run.error_message = message
    frame = _emit_event(run, step_index, tool_name, "FAILED", message)
    if session_factory is not None:
        try:
            _persist_checkpoint(session_factory, run)
        except SQLAlchemyError:
            pass
    return frame


def _complete_tool_step(
    run: RunRecord,
    session_factory: Callable[[], Session],
    *,
    step_idx: int,
    tool_name: AgentToolName,
    output: dict[str, Any],
    replay: bool,
) -> tuple[str, bool]:
    """Emit step completion SSE frame & persist checkpoint safely across DB blips."""
    prev_checkpoint = run.checkpoint_step
    prev_events_len = len(run.events)

    if tool_name == "stage_operational_drafts":
        run.checkpoint_step = step_idx
        run.draft_id = run.context.draft_id
        run.status = "INTERRUPTED_HITL"
        summary = (
            f"[Mode Cadangan Deterministik] {run.context.reasoning_summary}"
            if replay
            else run.context.reasoning_summary
        )
        frame = _emit_event(
            run,
            step_idx,
            tool_name,
            "INTERRUPTED_HITL",
            summary,
            tool_output=output,
            draft_id=run.draft_id,
        )
        # HitlQueue draft is already committed; retry persist once and never crash ASGI
        for _ in range(2):
            try:
                _persist_checkpoint(session_factory, run)
                break
            except SQLAlchemyError:
                continue
        return frame, True

    run.checkpoint_step = step_idx
    step_status: AgentTraceStatus = "REPLAYED" if replay else "COMPLETED"
    frame = _emit_event(
        run,
        step_idx,
        tool_name,
        step_status,
        _summarize_tool_step(tool_name, output, replay=replay),
        tool_output=output,
    )
    try:
        _persist_checkpoint(session_factory, run)
    except SQLAlchemyError:
        run.checkpoint_step = prev_checkpoint
        del run.events[prev_events_len:]
        return (
            _fail_run(
                run, step_idx, tool_name, SANITIZED_DB_ERROR_MESSAGE, session_factory
            ),
            False,
        )
    return frame, True


def _stream_replay_mode(
    run: RunRecord,
    session_factory: Callable[[], Session],
) -> Generator[str, None, None]:
    """Run remaining deterministic tools locally starting at checkpoint_step + 1."""
    start_step = run.checkpoint_step
    for step_idx, tool_name in enumerate(
        TOOL_SEQUENCE[start_step:], start=start_step + 1
    ):
        yield _emit_event(
            run,
            step_idx,
            tool_name,
            "RUNNING",
            f"[Mode Cadangan Deterministik] Menjalankan langkah {step_idx}: {tool_name}...",
        )
        try:
            output = _execute_deterministic_tool(
                tool_name, session_factory, run.context
            )
        except (SQLAlchemyError, ValueError):
            yield _fail_run(
                run, step_idx, tool_name, SANITIZED_DB_ERROR_MESSAGE, session_factory
            )
            return

        frame, persisted_ok = _complete_tool_step(
            run,
            session_factory,
            step_idx=step_idx,
            tool_name=tool_name,
            output=output,
            replay=True,
        )
        yield frame
        if not persisted_ok:
            return


def _stream_live_gemini(
    run: RunRecord,
    session_factory: Callable[[], Session],
    gemini_client: Any = None,
) -> Generator[str, None, None]:
    """Run remaining manual Gemini Tool Calling steps starting at checkpoint_step + 1."""
    import httpx
    from google.genai import errors as genai_errors

    gemini_errors = (
        genai_errors.APIError,
        httpx.HTTPError,
        RuntimeError,
        TimeoutError,
        OSError,
        ValueError,
    )
    settings = get_settings()
    start_step = run.checkpoint_step
    next_step_idx = min(start_step + 1, MAX_CHECKPOINT_STEP)

    try:
        client = gemini_client or build_gemini_client(settings.gemini_api_key)
        config = _build_gemini_config()
    except gemini_errors:
        yield _fail_run(
            run,
            next_step_idx,
            TOOL_SEQUENCE[next_step_idx - 1],
            SANITIZED_GEMINI_ERROR_MESSAGE,
            session_factory,
        )
        return

    contents: list[Any] = [
        _build_checkpoint_resume_prompt(run)
        if start_step > 0
        else _build_initial_prompt(run)
    ]

    for step_idx, expected_tool in enumerate(
        TOOL_SEQUENCE[start_step:], start=start_step + 1
    ):
        yield _emit_event(
            run,
            step_idx,
            expected_tool,
            "RUNNING",
            f"Menjalankan langkah {step_idx} via Gemini Tool Calling: {expected_tool}...",
        )
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=contents,
                config=config,
            )
        except gemini_errors:
            yield _fail_run(
                run,
                step_idx,
                expected_tool,
                SANITIZED_GEMINI_ERROR_MESSAGE,
                session_factory,
            )
            return

        reasoning_text = (
            _extract_reasoning_summary(response)
            if expected_tool == "stage_operational_drafts"
            else ""
        )
        try:
            output = _execute_deterministic_tool(
                expected_tool,
                session_factory,
                run.context,
                reasoning_summary=reasoning_text,
            )
        except (SQLAlchemyError, ValueError):
            yield _fail_run(
                run,
                step_idx,
                expected_tool,
                SANITIZED_DB_ERROR_MESSAGE,
                session_factory,
            )
            return

        if expected_tool != "stage_operational_drafts":
            _append_tool_response_turn(contents, response, expected_tool, output)

        frame, persisted_ok = _complete_tool_step(
            run,
            session_factory,
            step_idx=step_idx,
            tool_name=expected_tool,
            output=output,
            replay=False,
        )
        yield frame
        if not persisted_ok:
            return


def stream_agent_run(
    run: RunRecord,
    *,
    session_factory: Callable[[], Session],
    gemini_client: Any = None,
) -> Generator[str, None, None]:
    """Execute, resume from DB checkpoint, or replay a 5-tool agent run via SSE."""
    if run.status in ("INTERRUPTED_HITL", "FAILED"):
        for buffered_event in run.events:
            yield _format_sse(buffered_event)
        return

    run.status = "RUNNING"
    try:
        _persist_checkpoint(session_factory, run)
    except SQLAlchemyError:
        pass

    # Replay previously completed steps when resuming via Retry (checkpoint_step > 0)
    if run.checkpoint_step > 0 and run.events:
        for completed_event in run.events:
            if (
                completed_event.step_index <= run.checkpoint_step
                and completed_event.status != "FAILED"
            ):
                yield _format_sse(completed_event)

    try:
        if run.mode == "REPLAY_MODE":
            yield from _stream_replay_mode(run, session_factory)
        else:
            yield from _stream_live_gemini(run, session_factory, gemini_client)
    finally:
        if run.status == "RUNNING":
            run.status = "FAILED"
            if not run.error_message:
                run.error_message = (
                    "Koneksi streaming terputus sebelum evaluasi selesai. "
                    "Checkpoint langkah terakhir tersimpan aman."
                )
            try:
                _persist_checkpoint(session_factory, run)
            except SQLAlchemyError:
                pass
