"""Gemini Tool Calling orchestrator, in-memory RunRecord registry, & SSE stream (Issue #8).

Architecture decisions locked in /design-review #8:
- 1A: Manual multi-turn Gemini Tool Calling (automatic_function_calling disabled)
  in a flat 5-step loop (<= 5 Gemini HTTP round-trips) with server-side RunContext
  blocking any numeric LLM hallucination.
- 2A: Lazy synchronous SSE generator with short-lived SQLAlchemy sessions opened
  and closed per tool step (preventing Neon idle SSL drops).
- 4A: In-memory RunRecord registry with checkpoint_step (0..5) for E2-S1 Retry,
  transparent REPLAY_MODE fallback when GEMINI_API_KEY is empty, and sanitized
  OWASP-safe FAILED events on upstream errors.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Generator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.schemas import (
    AgentRunMode,
    AgentToolName,
    AgentTraceEvent,
    AgentTraceStatus,
    WhatIfRequest,
)
from backend.app.tools import (
    TOOL_SEQUENCE,
    RunContext,
    audit_inventory_and_pos,
    calculate_shelf_life_procurement,
    compare_supplier_catalog,
    evaluate_internal_transfer,
    resolve_what_if_params,
    stage_operational_drafts,
)

RunStatus = Literal["PENDING", "RUNNING", "FAILED", "INTERRUPTED_HITL"]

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


@dataclass
class RunRecord:
    """In-memory state & checkpoint record for one agent What-If execution."""

    run_id: uuid.UUID
    session_token: str
    request: WhatIfRequest
    mode: AgentRunMode
    context: RunContext
    status: RunStatus = "PENDING"
    checkpoint_step: int = 0
    events: list[AgentTraceEvent] = field(default_factory=list)
    draft_id: uuid.UUID | None = None
    error_message: str | None = None


_AGENT_RUNS: dict[str, RunRecord] = {}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017 — Python 3.10 compatibility


def _format_sse(event: AgentTraceEvent) -> str:
    """Format an AgentTraceEvent into standard EventSource-compatible SSE wire text."""
    return f"data: {event.model_dump_json()}\n\n"


def create_agent_run(
    *,
    session_token: str,
    request: WhatIfRequest,
    mode: AgentRunMode,
) -> RunRecord:
    """Create and register a new PENDING RunRecord with server-generated UUID."""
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
    )
    record = RunRecord(
        run_id=run_id,
        session_token=session_token,
        request=request,
        mode=mode,
        context=context,
    )
    _AGENT_RUNS[str(run_id)] = record
    return record


def get_agent_run(run_id: str) -> RunRecord | None:
    """Fetch a RunRecord by string run_id (returns None for invalid or unknown IDs)."""
    return _AGENT_RUNS.get(str(run_id))


def clear_agent_runs() -> None:
    """Clear all in-memory agent runs (used by pytest fixtures for isolation)."""
    _AGENT_RUNS.clear()


def has_active_agent_run() -> bool:
    """Return True if any in-memory agent SSE run is currently executing."""
    return any(run.status == "RUNNING" for run in _AGENT_RUNS.values())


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
    """Append a protocol-valid next turn to Gemini conversation history.

    Only emits a native function_response when Gemini emitted exactly one
    matching function_call for tool_name. If the model replied with plain text
    or called an off-order tool, appends a grounded user text turn so the next
    Gemini API call never fails with 400 INVALID_ARGUMENT.
    """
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


def _build_initial_prompt(run: RunRecord) -> str:
    ctx = run.context
    feedback_line = (
        f"\nCatatan koreksi Manajer sebelumnya: {ctx.reject_feedback}"
        if ctx.reject_feedback
        else ""
    )
    return (
        f"Skenario What-If: {ctx.scenario_code}\n"
        f"Deskripsi: {ctx.overlay.description}\n"
        f"Cabang Target: {ctx.target_branch_id}\n"
        f"Bahan Baku Target: {ctx.target_ingredient_id}\n"
        f"Pengali Permintaan: {ctx.demand_multiplier}x"
        f"{feedback_line}\n"
        "Mulai langkah 1 dengan memanggil audit_inventory_and_pos."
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
) -> str:
    """Record sanitized FAILED status + checkpoint_step and return the SSE frame."""
    run.status = "FAILED"
    run.checkpoint_step = step_index - 1
    run.error_message = message
    return _emit_event(run, step_index, tool_name, "FAILED", message)


def _stream_replay_mode(
    run: RunRecord,
    session_factory: Callable[[], Session],
) -> Generator[str, None, None]:
    """Run all 5 deterministic tools locally when GEMINI_API_KEY is empty."""
    for step_idx, tool_name in enumerate(TOOL_SEQUENCE, start=1):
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
            yield _fail_run(run, step_idx, tool_name, SANITIZED_DB_ERROR_MESSAGE)
            return

        run.checkpoint_step = step_idx
        if tool_name == "stage_operational_drafts":
            run.draft_id = run.context.draft_id
            run.status = "INTERRUPTED_HITL"
            yield _emit_event(
                run,
                step_idx,
                tool_name,
                "INTERRUPTED_HITL",
                f"[Mode Cadangan Deterministik] {run.context.reasoning_summary}",
                tool_output=output,
                draft_id=run.draft_id,
            )
        else:
            yield _emit_event(
                run,
                step_idx,
                tool_name,
                "REPLAYED",
                _summarize_tool_step(tool_name, output, replay=True),
                tool_output=output,
            )


def _stream_live_gemini(
    run: RunRecord,
    session_factory: Callable[[], Session],
    gemini_client: Any = None,
) -> Generator[str, None, None]:
    """Run flat 5-step manual Gemini Tool Calling (<= 5 round-trips) with RunContext."""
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
    try:
        client = gemini_client or build_gemini_client(settings.gemini_api_key)
        config = _build_gemini_config()
    except gemini_errors:
        yield _fail_run(run, 1, TOOL_SEQUENCE[0], SANITIZED_GEMINI_ERROR_MESSAGE)
        return

    contents: list[Any] = [_build_initial_prompt(run)]

    for step_idx, expected_tool in enumerate(TOOL_SEQUENCE, start=1):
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
            yield _fail_run(run, step_idx, expected_tool, SANITIZED_GEMINI_ERROR_MESSAGE)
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
            yield _fail_run(run, step_idx, expected_tool, SANITIZED_DB_ERROR_MESSAGE)
            return

        run.checkpoint_step = step_idx
        if expected_tool == "stage_operational_drafts":
            run.draft_id = run.context.draft_id
            run.status = "INTERRUPTED_HITL"
            yield _emit_event(
                run,
                step_idx,
                expected_tool,
                "INTERRUPTED_HITL",
                run.context.reasoning_summary,
                tool_output=output,
                draft_id=run.draft_id,
            )
        else:
            _append_tool_response_turn(contents, response, expected_tool, output)
            yield _emit_event(
                run,
                step_idx,
                expected_tool,
                "COMPLETED",
                _summarize_tool_step(expected_tool, output, replay=False),
                tool_output=output,
            )


def stream_agent_run(
    run: RunRecord,
    *,
    session_factory: Callable[[], Session],
    gemini_client: Any = None,
) -> Generator[str, None, None]:
    """Execute or replay a 5-tool agent run and yield EventSource SSE frames."""
    if run.status in ("INTERRUPTED_HITL", "FAILED") and run.events:
        for buffered_event in run.events:
            yield _format_sse(buffered_event)
        return

    run.status = "RUNNING"
    try:
        if run.mode == "REPLAY_MODE":
            yield from _stream_replay_mode(run, session_factory)
        else:
            yield from _stream_live_gemini(run, session_factory, gemini_client)
    finally:
        # Unlock run cleanly if client disconnects mid-stream (GeneratorExit)
        if run.status == "RUNNING":
            run.status = "FAILED"
            if not run.error_message:
                run.error_message = (
                    "Koneksi streaming terputus sebelum evaluasi selesai. "
                    "Checkpoint langkah terakhir tersimpan aman."
                )
