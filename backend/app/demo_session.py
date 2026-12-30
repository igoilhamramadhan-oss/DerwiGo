"""PostgreSQL-backed demo session store and Q1 Gemini quota guard (FR-13, RULE-03)."""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from backend.app.config import Settings, get_settings
from backend.app.dependencies import ApiError
from backend.app.models import DailyQuotaUsage, DemoSession
from backend.app.schemas import (
    AgentRunMode,
    DemoActivateResponse,
    DemoStatusResponse,
    ReplayReason,
)

DEFAULT_DEMO_ROLE = "MANAGER"
DEMO_CREDENTIALS_NOTE = (
    "Akun demo: demo-manager@derwigo.id | Peran: Manajer Operasional | "
    "Aktivasi 1-Klik tanpa login pemblokir"
)
WIB_TZ = timezone(timedelta(hours=7))  # Fixed UTC+7 avoids tzdata dependency on Windows


@dataclass(frozen=True)
class QuotaDecision:
    """Outcome of Q1 quota check for a single new agent run trigger."""

    mode: AgentRunMode
    replay_reason: ReplayReason | None
    quota_status: DemoStatusResponse


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)  # noqa: UP017


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)  # noqa: UP017
    return dt.astimezone(timezone.utc)  # noqa: UP017


def normalize_session_token(raw: str | None) -> str:
    """Trim surrounding whitespace from an incoming X-Demo-Session header."""
    return raw.strip() if raw else ""


def get_today_wib(now: datetime | None = None) -> date:
    """Resolve current calendar date in WIB (UTC+7) for daily global quota rollover."""
    current = _ensure_utc(now or _utc_now())
    return current.astimezone(WIB_TZ).date()


def compute_cooldown_remaining_seconds(
    last_triggered_at: datetime | None,
    now: datetime,
    cooldown_seconds: int,
) -> int:
    """Return ceiling remaining cooldown seconds (1..N while active, 0 when ready)."""
    if cooldown_seconds <= 0 or last_triggered_at is None:
        return 0
    elapsed = max(0.0, (_ensure_utc(now) - _ensure_utc(last_triggered_at)).total_seconds())
    remaining = cooldown_seconds - elapsed
    if remaining <= 0:
        return 0
    return max(1, math.ceil(remaining))


def resolve_run_mode(
    *,
    session_runs_used: int,
    daily_runs_used: int,
    settings: Settings,
) -> tuple[AgentRunMode, ReplayReason | None]:
    """Choose LIVE_GEMINI vs REPLAY_MODE in deterministic priority order (RULE-03)."""
    if not settings.gemini_api_key.strip():
        return "REPLAY_MODE", "API_KEY_UNAVAILABLE"
    if daily_runs_used >= settings.demo_daily_runs_limit:
        return "REPLAY_MODE", "DAILY_LIMIT_REACHED"
    if session_runs_used >= settings.demo_session_runs_limit:
        return "REPLAY_MODE", "SESSION_LIMIT_REACHED"
    return "LIVE_GEMINI", None


def build_demo_status(
    *,
    session_active: bool,
    session_runs_used: int,
    daily_runs_used: int,
    cooldown_remaining_seconds: int,
    settings: Settings,
) -> DemoStatusResponse:
    """Build a uniform DemoStatusResponse for /api/demo/status and agent trigger responses."""
    mode, replay_reason = resolve_run_mode(
        session_runs_used=session_runs_used if session_active else 0,
        daily_runs_used=daily_runs_used,
        settings=settings,
    )
    return DemoStatusResponse(
        session_active=session_active,
        session_runs_used=session_runs_used if session_active else 0,
        session_runs_limit=settings.demo_session_runs_limit,
        daily_runs_used=daily_runs_used,
        daily_runs_limit=settings.demo_daily_runs_limit,
        cooldown_remaining_seconds=cooldown_remaining_seconds if session_active else 0,
        replay_mode=(mode == "REPLAY_MODE"),
        replay_reason=replay_reason,
    )


def _read_daily_runs_used(db: Session, quota_date_wib: date) -> int:
    daily_row = db.get(DailyQuotaUsage, quota_date_wib)
    return daily_row.live_runs_used if daily_row is not None else 0


def _create_daily_quota(
    db: Session,
    quota_date_wib: date,
    now: datetime,
) -> DailyQuotaUsage:
    try:
        with db.begin_nested():
            created = DailyQuotaUsage(
                quota_date_wib=quota_date_wib,
                live_runs_used=0,
                updated_at=now,
            )
            db.add(created)
            db.flush()
            return created
    except IntegrityError:
        fetched = db.get(DailyQuotaUsage, quota_date_wib)
        if fetched is None:
            raise
        return fetched


def is_demo_session_active(db: Session, session_token: str | None) -> bool:
    """Verify whether a normalized token exists in PostgreSQL `demo_sessions`."""
    token = normalize_session_token(session_token)
    if not token:
        return False
    try:
        return db.get(DemoSession, token) is not None
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal memverifikasi sesi demo di database. Silakan coba lagi.",
        ) from exc


def activate_demo_session(
    db: Session,
    *,
    now: datetime | None = None,
) -> DemoActivateResponse:
    """Persist a new 1-click demo session token and return live WIB Q1 status."""
    current_now = _ensure_utc(now or _utc_now())
    settings = get_settings()
    token = f"demo-{uuid.uuid4()}"

    try:
        session_row = DemoSession(
            session_token=token,
            runs_used=0,
            last_triggered_at=None,
            created_at=current_now,
        )
        db.add(session_row)
        daily_used = _read_daily_runs_used(db, get_today_wib(current_now))
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal mengaktifkan sesi demo di database. Silakan coba lagi.",
        ) from exc

    status = build_demo_status(
        session_active=True,
        session_runs_used=0,
        daily_runs_used=daily_used,
        cooldown_remaining_seconds=0,
        settings=settings,
    )
    return DemoActivateResponse(
        session_token=token,
        role_default=DEFAULT_DEMO_ROLE,
        demo_credentials_note=DEMO_CREDENTIALS_NOTE,
        status=status,
    )


def get_demo_status(
    session_token: str | None,
    db: Session,
    *,
    now: datetime | None = None,
) -> DemoStatusResponse:
    """Return current session & global WIB Q1 status (public preview reads real daily usage)."""
    current_now = _ensure_utc(now or _utc_now())
    settings = get_settings()
    token = normalize_session_token(session_token)

    try:
        daily_used = _read_daily_runs_used(db, get_today_wib(current_now))
        session_row = db.get(DemoSession, token) if token else None
    except SQLAlchemyError as exc:
        db.rollback()
        raise ApiError(
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="Gagal memuat status sesi demo dari database. Silakan coba lagi.",
        ) from exc

    if session_row is None:
        return build_demo_status(
            session_active=False,
            session_runs_used=0,
            daily_runs_used=daily_used,
            cooldown_remaining_seconds=0,
            settings=settings,
        )

    cooldown_remaining = compute_cooldown_remaining_seconds(
        session_row.last_triggered_at,
        current_now,
        settings.demo_cooldown_seconds,
    )
    return build_demo_status(
        session_active=True,
        session_runs_used=session_row.runs_used,
        daily_runs_used=daily_used,
        cooldown_remaining_seconds=cooldown_remaining,
        settings=settings,
    )


def acquire_agent_run_quota(
    db: Session,
    session_token: str,
    *,
    now: datetime | None = None,
    commit: bool = False,
) -> QuotaDecision:
    """Enforce 10s cooldown & Q1 limits inside the caller's DB transaction (0 ghost quota burn)."""
    current_now = _ensure_utc(now or _utc_now())
    settings = get_settings()
    token = normalize_session_token(session_token)

    session_row = db.get(DemoSession, token) if token else None
    if session_row is None:
        raise ApiError(
            status_code=401,
            code="DEMO_SESSION_REQUIRED",
            message=(
                "Sesi Demo 1-Klik belum aktif atau token tidak valid. "
                "Aktifkan sesi demo terlebih dahulu melalui /api/demo/activate."
            ),
        )

    cooldown_remaining = compute_cooldown_remaining_seconds(
        session_row.last_triggered_at,
        current_now,
        settings.demo_cooldown_seconds,
    )
    if cooldown_remaining > 0:
        raise ApiError(
            status_code=429,
            code="COOLDOWN_ACTIVE",
            message=(
                f"Mohon tunggu {cooldown_remaining} detik lagi sebelum menjalankan "
                "evaluasi agen berikutnya."
            ),
            detail={
                "retry_after_seconds": cooldown_remaining,
                "cooldown_seconds": settings.demo_cooldown_seconds,
            },
        )

    today_wib = get_today_wib(current_now)
    daily_row = db.get(DailyQuotaUsage, today_wib)
    daily_used = daily_row.live_runs_used if daily_row is not None else 0

    mode, replay_reason = resolve_run_mode(
        session_runs_used=session_row.runs_used,
        daily_runs_used=daily_used,
        settings=settings,
    )

    session_row.last_triggered_at = current_now
    if mode == "LIVE_GEMINI":
        if daily_row is None:
            daily_row = _create_daily_quota(db, today_wib, current_now)
        session_row.runs_used += 1
        daily_row.live_runs_used += 1
        daily_row.updated_at = current_now
        daily_used = daily_row.live_runs_used

    db.flush()
    if commit:
        db.commit()

    post_cooldown = compute_cooldown_remaining_seconds(
        session_row.last_triggered_at,
        current_now,
        settings.demo_cooldown_seconds,
    )
    quota_status = build_demo_status(
        session_active=True,
        session_runs_used=session_row.runs_used,
        daily_runs_used=daily_used,
        cooldown_remaining_seconds=post_cooldown,
        settings=settings,
    )
    return QuotaDecision(
        mode=mode,
        replay_reason=replay_reason,
        quota_status=quota_status,
    )


def clear_demo_sessions(db: Session | None = None) -> None:
    """Test helper: wipe quota tables when a DB session is supplied (no-op if None)."""
    if db is None:
        return
    db.execute(delete(DemoSession))
    db.execute(delete(DailyQuotaUsage))
    db.commit()
