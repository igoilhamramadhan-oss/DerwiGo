"""Lightweight in-memory demo session store for Issue #5 (E1-S2).

Persistent Q1 daily quota tracking in PostgreSQL is scheduled for E3-S1;
here we issue UUID session tokens cleanly while keeping the API contract
identical to docs/api/openapi.json.
"""

from __future__ import annotations

import uuid

from backend.app.schemas import DemoActivateResponse, DemoStatusResponse

DEFAULT_SESSION_RUNS_LIMIT = 5
DEFAULT_DAILY_RUNS_LIMIT = 40
DEFAULT_DEMO_ROLE = "MANAGER"
DEMO_CREDENTIALS_NOTE = (
    "Akun demo: demo-manager@derwigo.id | Peran: Manajer Operasional | "
    "Aktivasi 1-Klik tanpa login pemblokir"
)

_ACTIVE_SESSIONS: dict[str, int] = {}


def activate_demo_session() -> DemoActivateResponse:
    """Issue a new demo session token and return the baseline Q1 quota status."""
    token = f"demo-{uuid.uuid4()}"
    _ACTIVE_SESSIONS[token] = 0
    return DemoActivateResponse(
        session_token=token,
        role_default=DEFAULT_DEMO_ROLE,
        demo_credentials_note=DEMO_CREDENTIALS_NOTE,
        status=get_demo_status(token),
    )


def get_demo_status(session_token: str | None) -> DemoStatusResponse:
    """Return current session status for X-Demo-Session header (read-only if absent/unknown)."""
    if not session_token or session_token not in _ACTIVE_SESSIONS:
        return DemoStatusResponse(
            session_active=False,
            session_runs_used=0,
            session_runs_limit=DEFAULT_SESSION_RUNS_LIMIT,
            daily_runs_used=0,
            daily_runs_limit=DEFAULT_DAILY_RUNS_LIMIT,
            cooldown_remaining_seconds=0,
            replay_mode=False,
        )

    runs_used = _ACTIVE_SESSIONS[session_token]
    return DemoStatusResponse(
        session_active=True,
        session_runs_used=runs_used,
        session_runs_limit=DEFAULT_SESSION_RUNS_LIMIT,
        daily_runs_used=runs_used,
        daily_runs_limit=DEFAULT_DAILY_RUNS_LIMIT,
        cooldown_remaining_seconds=0,
        replay_mode=False,
    )


def clear_demo_sessions() -> None:
    """Clear all in-memory demo sessions (used by automated tests for isolation)."""
    _ACTIVE_SESSIONS.clear()
