"""TDD invariant tests for Issue #26 / E3-S1a (Persistent Q1 Quota, Cooldown 10s, & Auto-Replay).

Covers:
- FR-13, RULE-03: Persistent PostgreSQL tables `demo_sessions` & `daily_quota_usage`,
  5 runs/session limit -> SESSION_LIMIT_REACHED, 40 runs/day WIB (UTC+7) -> DAILY_LIMIT_REACHED,
  midnight WIB calendar rollover, API_KEY_UNAVAILABLE priority (0 DB inserts in Replay),
  and uniform 10-second cooldown (`429 COOLDOWN_ACTIVE`, ceil rounding).
- Zero error-burn (401/404/409/422 & 3rd reject manual mode) and free Retry recovery.
- RULE-12: `POST /api/demo/reset` preserves `demo_sessions` & `daily_quota_usage` intact;
  atomic rollback prevents ghost quota burn when `create_agent_run` fails.
- RULE-02 & OWASP: Public `GET /api/demo/status` reads real WIB daily usage, sanitized 503
  on DB outage, and OpenAPI schema sync (`replay_reason`, `quota_status`, 429, 503).
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Generator
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from backend.app import agent, models
from backend.app.config import Settings
from backend.app.database import get_db, get_session_factory
from backend.app.main import app
from backend.app.models import AgentRun, AuditLog, Batch, HitlQueue

OPENAPI_PATH = Path(__file__).resolve().parents[2] / "docs" / "api" / "openapi.json"


class _MutableClock:
    """Deterministic UTC clock for instant cooldown and WIB midnight rollover tests."""

    def __init__(self, initial: datetime) -> None:
        self.current = initial

    def now(self) -> datetime:
        return self.current

    def advance(self, seconds: float) -> datetime:
        self.current = self.current + timedelta(seconds=seconds)
        return self.current


class _FailingRollbackSessionStub:
    """DB session stub raising OperationalError with fake credentials & tracking rollback."""

    def __init__(self) -> None:
        self.rolled_back = False

    def _fail(self) -> None:
        raise OperationalError(
            statement="SELECT 1",
            params={},
            orig=RuntimeError(
                "password authentication failed for secret_password_123@ep-demo.neon.tech"
            ),
        )

    def execute(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def scalars(self, statement: Any, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def get(self, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def add(self, *args: Any, **kwargs: Any) -> None:
        self._fail()

    def commit(self) -> None:
        self._fail()

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        return None


def _override_db_dependencies(seeded_session_factory: Any) -> None:
    def _override_get_db() -> Generator[Any, None, None]:
        with seeded_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_session_factory] = lambda: seeded_session_factory


def _patch_quota_env(
    monkeypatch: pytest.MonkeyPatch,
    *,
    clock: _MutableClock,
    gemini_api_key: str = "fake-live-gemini-key",
    session_limit: int = 5,
    daily_limit: int = 40,
    cooldown_seconds: int = 10,
) -> None:
    custom_settings = Settings(
        gemini_api_key=gemini_api_key,
        demo_session_runs_limit=session_limit,
        demo_daily_runs_limit=daily_limit,
        demo_cooldown_seconds=cooldown_seconds,
    )
    monkeypatch.setattr("backend.app.demo_session.get_settings", lambda: custom_settings)
    monkeypatch.setattr("backend.app.demo_session._utc_now", clock.now)
    monkeypatch.setattr("backend.app.agent.get_settings", lambda: custom_settings)


def _parse_sse_events(raw_text: str) -> list[dict[str, Any]]:
    return [
        json.loads(line[len("data: ") :])
        for line in raw_text.splitlines()
        if line.startswith("data: ")
    ]


def _require_quota_models() -> tuple[Any, Any]:
    demo_session_model = getattr(models, "DemoSession", None)
    daily_quota_model = getattr(models, "DailyQuotaUsage", None)
    assert demo_session_model is not None, "Model ORM DemoSession belum dibuat di backend/app/models.py"
    assert daily_quota_model is not None, "Model ORM DailyQuotaUsage belum dibuat di backend/app/models.py"
    return demo_session_model, daily_quota_model


@pytest.fixture(autouse=True)
def _cleanup_overrides() -> Generator[None, None, None]:
    agent.clear_agent_runs()
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        agent.clear_agent_runs()


def test_demo_session_persists_in_db_and_public_status_reads_wib_daily_usage(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    DemoSession, DailyQuotaUsage = _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 5, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock)

    with seeded_session_factory() as db:
        db.add(
            DailyQuotaUsage(
                quota_date_wib=date(2026, 12, 30),
                live_runs_used=12,
                updated_at=clock.now(),
            )
        )
        db.commit()

    client = TestClient(app)

    # Public read-only status (without X-Demo-Session) must still report real WIB daily usage
    public_res = client.get("/api/demo/status")
    assert public_res.status_code == 200
    public_body = public_res.json()
    assert public_body["session_active"] is False
    assert public_body["daily_runs_used"] == 12
    assert public_body["daily_runs_limit"] == 40
    assert public_body["replay_mode"] is False
    assert public_body["replay_reason"] is None

    # Activation writes a real persistent row in demo_sessions
    act_res = client.post("/api/demo/activate")
    assert act_res.status_code == 200
    token = act_res.json()["session_token"]
    assert act_res.json()["status"]["daily_runs_used"] == 12

    with seeded_session_factory() as db:
        row = db.get(DemoSession, token)
        assert row is not None
        assert row.runs_used == 0
        assert row.last_triggered_at is None

    # Whitespace-padded header is normalized consistently
    padded_status = client.get("/api/demo/status", headers={"X-Demo-Session": f"  {token}  "})
    assert padded_status.status_code == 200
    assert padded_status.json()["session_active"] is True
    assert padded_status.json()["daily_runs_used"] == 12


def test_session_limit_5_runs_auto_switches_to_replay_mode_on_6th_run(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    DemoSession, DailyQuotaUsage = _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 6, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock)

    client = TestClient(app)
    token = client.post("/api/demo/activate").json()["session_token"]
    headers = {"X-Demo-Session": token}

    for run_num in range(1, 6):
        res = client.post(
            "/api/agent/what-if",
            headers=headers,
            json={"scenario_code": "DEMAND_SPIKE_DELAY"},
        )
        assert res.status_code == 202, res.text
        body = res.json()
        assert body["mode"] == "LIVE_GEMINI"
        assert body["replay_reason"] is None
        assert body["quota_status"]["session_runs_used"] == run_num
        assert body["quota_status"]["daily_runs_used"] == run_num
        assert body["quota_status"]["cooldown_remaining_seconds"] == 10
        if run_num < 5:
            assert body["quota_status"]["replay_mode"] is False
            assert body["quota_status"]["replay_reason"] is None
        else:
            assert body["quota_status"]["replay_mode"] is True
            assert body["quota_status"]["replay_reason"] == "SESSION_LIMIT_REACHED"
        clock.advance(11)

    # 6th run in same session auto-switches to REPLAY_MODE with 0 live counter increment
    sixth = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "EXPIRY_SURPLUS_RESCUE"},
    )
    assert sixth.status_code == 202, sixth.text
    sixth_body = sixth.json()
    assert sixth_body["mode"] == "REPLAY_MODE"
    assert sixth_body["replay_reason"] == "SESSION_LIMIT_REACHED"
    assert sixth_body["quota_status"]["session_runs_used"] == 5
    assert sixth_body["quota_status"]["daily_runs_used"] == 5
    assert sixth_body["quota_status"]["replay_mode"] is True

    # Streaming the 6th run completes deterministically without calling Gemini
    def _forbid_gemini(_api_key: str) -> Any:
        raise AssertionError("Gemini API tidak boleh dipanggil pada Mode Cadangan Replay")

    monkeypatch.setattr("backend.app.agent.build_gemini_client", _forbid_gemini)
    stream_res = client.get(sixth_body["stream_url"])
    assert stream_res.status_code == 200
    events = _parse_sse_events(stream_res.text)
    assert events[-1]["status"] == "INTERRUPTED_HITL"
    assert events[-1]["replay_mode"] is True

    with seeded_session_factory() as db:
        session_row = db.get(DemoSession, token)
        daily_row = db.get(DailyQuotaUsage, date(2026, 12, 30))
        assert session_row is not None and session_row.runs_used == 5
        assert daily_row is not None and daily_row.live_runs_used == 5


def test_daily_limit_40_runs_wib_auto_switches_fresh_session_and_public_status_to_replay(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    DemoSession, DailyQuotaUsage = _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 7, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock)

    with seeded_session_factory() as db:
        db.add(
            DailyQuotaUsage(
                quota_date_wib=date(2026, 12, 30),
                live_runs_used=39,
                updated_at=clock.now(),
            )
        )
        db.commit()

    client = TestClient(app)
    token_a = client.post("/api/demo/activate").json()["session_token"]
    run_40 = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token_a},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert run_40.status_code == 202, run_40.text
    assert run_40.json()["mode"] == "LIVE_GEMINI"
    assert run_40.json()["quota_status"]["daily_runs_used"] == 40
    assert run_40.json()["quota_status"]["replay_mode"] is True
    assert run_40.json()["quota_status"]["replay_reason"] == "DAILY_LIMIT_REACHED"

    # Fresh session B (0/5 used) must auto-switch to REPLAY_MODE due to global 40/40 limit
    token_b = client.post("/api/demo/activate").json()["session_token"]
    run_41 = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token_b},
        json={"scenario_code": "MOQ_WASTE_TRAP"},
    )
    assert run_41.status_code == 202, run_41.text
    body_41 = run_41.json()
    assert body_41["mode"] == "REPLAY_MODE"
    assert body_41["replay_reason"] == "DAILY_LIMIT_REACHED"
    assert body_41["quota_status"]["session_runs_used"] == 0
    assert body_41["quota_status"]["daily_runs_used"] == 40

    public_status = client.get("/api/demo/status").json()
    assert public_status["daily_runs_used"] == 40
    assert public_status["replay_mode"] is True
    assert public_status["replay_reason"] == "DAILY_LIMIT_REACHED"

    with seeded_session_factory() as db:
        row_b = db.get(DemoSession, token_b)
        daily_row = db.get(DailyQuotaUsage, date(2026, 12, 30))
        assert row_b is not None and row_b.runs_used == 0
        assert daily_row is not None and daily_row.live_runs_used == 40


def test_daily_quota_resets_automatically_at_midnight_wib_utc_plus_7(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, DailyQuotaUsage = _require_quota_models()
    # 2026-12-30 23:59:55 WIB == 2026-12-30 16:59:55 UTC
    clock = _MutableClock(datetime(2026, 12, 30, 16, 59, 55, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock)

    with seeded_session_factory() as db:
        db.add(
            DailyQuotaUsage(
                quota_date_wib=date(2026, 12, 30),
                live_runs_used=40,
                updated_at=clock.now(),
            )
        )
        db.commit()

    client = TestClient(app)
    before_midnight = client.get("/api/demo/status").json()
    assert before_midnight["daily_runs_used"] == 40
    assert before_midnight["replay_mode"] is True
    assert before_midnight["replay_reason"] == "DAILY_LIMIT_REACHED"

    # Cross 00:00 WIB -> 2026-12-31 00:00:05 WIB == 2026-12-30 17:00:05 UTC
    clock.advance(10)
    after_midnight = client.get("/api/demo/status").json()
    assert after_midnight["daily_runs_used"] == 0
    assert after_midnight["replay_mode"] is False
    assert after_midnight["replay_reason"] is None

    token = client.post("/api/demo/activate").json()["session_token"]
    res = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert res.status_code == 202, res.text
    assert res.json()["mode"] == "LIVE_GEMINI"
    assert res.json()["quota_status"]["daily_runs_used"] == 1

    with seeded_session_factory() as db:
        new_day_row = db.get(DailyQuotaUsage, date(2026, 12, 31))
        assert new_day_row is not None and new_day_row.live_runs_used == 1


def test_missing_gemini_api_key_runs_replay_without_inserting_daily_quota_row(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    DemoSession, DailyQuotaUsage = _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 8, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="")

    client = TestClient(app)
    status_before = client.get("/api/demo/status").json()
    assert status_before["replay_mode"] is True
    assert status_before["replay_reason"] == "API_KEY_UNAVAILABLE"

    token = client.post("/api/demo/activate").json()["session_token"]
    res = client.post(
        "/api/agent/what-if",
        headers={"X-Demo-Session": token},
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert res.status_code == 202, res.text
    body = res.json()
    assert body["mode"] == "REPLAY_MODE"
    assert body["replay_reason"] == "API_KEY_UNAVAILABLE"
    assert body["quota_status"]["session_runs_used"] == 0
    assert body["quota_status"]["daily_runs_used"] == 0
    assert body["quota_status"]["cooldown_remaining_seconds"] == 10

    with seeded_session_factory() as db:
        daily_count = int(db.scalar(select(func.count()).select_from(DailyQuotaUsage)) or 0)
        session_row = db.get(DemoSession, token)
        assert daily_count == 0
        assert session_row is not None
        assert session_row.runs_used == 0
        assert session_row.last_triggered_at is not None


def test_uniform_10s_cooldown_blocks_429_with_ceil_rounding_on_what_if_replan_and_reject(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 9, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock)

    client = TestClient(app)
    token = client.post("/api/demo/activate").json()["session_token"]
    headers = {"X-Demo-Session": token}

    # 1) First what-if sets cooldown at T+0.0s
    first = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert first.status_code == 202, first.text

    # 2) At T+3.2s -> 6.8s remaining -> ceil = 7s -> 429 COOLDOWN_ACTIVE
    clock.advance(3.2)
    blocked_mid = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "EXPIRY_SURPLUS_RESCUE"},
    )
    assert blocked_mid.status_code == 429, blocked_mid.text
    mid_body = blocked_mid.json()
    assert mid_body["code"] == "COOLDOWN_ACTIVE"
    assert mid_body["detail"]["retry_after_seconds"] == 7
    assert mid_body["detail"]["cooldown_seconds"] == 10

    # 3) At T+9.6s -> 0.4s remaining -> ceil = 1s (never 0!) -> 429 COOLDOWN_ACTIVE
    clock.advance(6.4)
    blocked_edge = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "EXPIRY_SURPLUS_RESCUE"},
    )
    assert blocked_edge.status_code == 429
    assert blocked_edge.json()["detail"]["retry_after_seconds"] == 1

    # Confirm 429 did not consume quota or create extra AgentRun
    with seeded_session_factory() as db:
        assert int(db.scalar(select(func.count()).select_from(AgentRun)) or 0) == 1
    status_edge = client.get("/api/demo/status", headers=headers).json()
    assert status_edge["session_runs_used"] == 1
    assert status_edge["cooldown_remaining_seconds"] == 1

    # 4) At T+10.0s -> cooldown expired -> allowed; also verify cooldown applies in REPLAY_MODE
    clock.advance(0.4)
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="")
    replay_run = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert replay_run.status_code == 202, replay_run.text
    assert replay_run.json()["mode"] == "REPLAY_MODE"
    stream_events = _parse_sse_events(client.get(replay_run.json()["stream_url"]).text)
    draft_id = uuid.UUID(str(stream_events[-1]["draft_id"]))

    # 5) Immediate POST /reject (attempt 1) inside 10s cooldown -> 429 & draft stays PENDING_APPROVAL
    clock.advance(2.0)
    reject_blocked = client.post(
        f"/api/hitl/{draft_id}/reject",
        headers=headers,
        json={"reject_reason": "Cari alternatif pemasok lebih cepat"},
    )
    assert reject_blocked.status_code == 429, reject_blocked.text
    assert reject_blocked.json()["code"] == "COOLDOWN_ACTIVE"
    assert reject_blocked.json()["detail"]["retry_after_seconds"] == 8

    with seeded_session_factory() as db:
        draft_after = db.get(HitlQueue, draft_id)
        assert draft_after is not None and draft_after.status == "PENDING_APPROVAL"
        assert int(db.scalar(select(func.count()).select_from(AuditLog)) or 0) == 0

    # Once cooldown passes, LIVE /reject (attempt 1) increments session & daily quota
    clock.advance(8.5)
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="fake-live-gemini-key")
    reject_ok = client.post(
        f"/api/hitl/{draft_id}/reject",
        headers=headers,
        json={"reject_reason": "Cari alternatif pemasok lebih cepat"},
    )
    assert reject_ok.status_code == 200, reject_ok.text
    reject_ok_body = reject_ok.json()
    assert reject_ok_body["mode"] == "LIVE_GEMINI"
    assert reject_ok_body["replay_reason"] is None
    assert reject_ok_body["quota_status"]["session_runs_used"] == 2
    assert reject_ok_body["quota_status"]["daily_runs_used"] == 2
    assert reject_ok_body["quota_status"]["cooldown_remaining_seconds"] == 10

    # Stage a fresh draft from replay run to verify LIVE /replan increments quota & respects 429
    clock.advance(11.0)
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="")
    stale_seed_run = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert stale_seed_run.status_code == 202
    stale_events = _parse_sse_events(client.get(stale_seed_run.json()["stream_url"]).text)
    stale_draft_id = uuid.UUID(str(stale_events[-1]["draft_id"]))

    # 6) Stale draft /replan inside cooldown returns 429 COOLDOWN_ACTIVE
    with seeded_session_factory() as db:
        donor = db.get(Batch, "BATCH-B-SLM-01")
        assert donor is not None
        donor.expires_at = datetime.now(timezone.utc) + timedelta(hours=6)  # noqa: UP017
        db.commit()

    stale_approve = client.post(f"/api/hitl/{stale_draft_id}/approve", headers=headers)
    assert stale_approve.status_code == 409
    clock.advance(2.0)
    replan_blocked = client.post(f"/api/hitl/{stale_draft_id}/replan", headers=headers)
    assert replan_blocked.status_code == 429, replan_blocked.text
    assert replan_blocked.json()["code"] == "COOLDOWN_ACTIVE"

    # Once cooldown passes, LIVE /replan succeeds and increments session & daily quota to 3
    clock.advance(8.5)
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="fake-live-gemini-key")
    replan_ok = client.post(f"/api/hitl/{stale_draft_id}/replan", headers=headers)
    assert replan_ok.status_code == 202, replan_ok.text
    replan_ok_body = replan_ok.json()
    assert replan_ok_body["mode"] == "LIVE_GEMINI"
    assert replan_ok_body["replay_reason"] is None
    assert replan_ok_body["quota_status"]["session_runs_used"] == 3
    assert replan_ok_body["quota_status"]["daily_runs_used"] == 3
    assert replan_ok_body["quota_status"]["cooldown_remaining_seconds"] == 10


def test_validation_errors_and_third_reject_never_burn_quota_or_trigger_cooldown(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 10, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="")

    client = TestClient(app)
    token = client.post("/api/demo/activate").json()["session_token"]
    headers = {"X-Demo-Session": token}

    # 401, 404, 422 must not set cooldown or burn quota
    assert client.post("/api/agent/what-if", json={"scenario_code": "DEMAND_SPIKE_DELAY"}).status_code == 401
    assert (
        client.post(
            "/api/agent/what-if",
            headers=headers,
            json={
                "scenario_code": "CUSTOM",
                "target_branch_id": "CBG-TIDAK-ADA",
                "target_ingredient_id": "BHM-SALMON",
                "demand_multiplier": 2.0,
            },
        ).status_code
        == 404
    )
    assert client.post("/api/agent/what-if", headers=headers, json={"scenario_code": "CUSTOM"}).status_code == 422

    # Switch to live key and verify immediate valid run succeeds with 0 prior cooldown/usage
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="fake-live-key")
    valid_run = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert valid_run.status_code == 202, valid_run.text
    assert valid_run.json()["quota_status"]["session_runs_used"] == 1

    # Stream in replay to stage a draft, then test 409 non-stale /replan & 3rd reject during cooldown
    _patch_quota_env(monkeypatch, clock=clock, gemini_api_key="")
    clock.advance(11)
    run_for_draft = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert run_for_draft.status_code == 202
    events = _parse_sse_events(client.get(run_for_draft.json()["stream_url"]).text)
    draft_id = uuid.UUID(str(events[-1]["draft_id"]))

    # 409 on /replan of PENDING_APPROVAL must occur before 429 cooldown
    clock.advance(1.0)
    non_stale_replan = client.post(f"/api/hitl/{draft_id}/replan", headers=headers)
    assert non_stale_replan.status_code == 409
    assert non_stale_replan.json()["code"] == "HITL_DRAFT_NOT_STALE"

    # Set reject_count = 2 so next reject is 3rd attempt (manual mode, no agent replan)
    with seeded_session_factory() as db:
        draft = db.get(HitlQueue, draft_id)
        assert draft is not None
        draft.reject_count = 2
        db.commit()

    # Still inside 10s cooldown (T+1s), 3rd reject MUST succeed 200 without burning quota or spawning run
    third_reject = client.post(
        f"/api/hitl/{draft_id}/reject",
        headers=headers,
        json={"reject_reason": "Buka penyesuaian manual di penolakan ketiga"},
    )
    assert third_reject.status_code == 200, third_reject.text
    third_body = third_reject.json()
    assert third_body["reject_count"] == 3
    assert third_body["manual_adjustment_required"] is True
    assert third_body["replan_run_id"] is None

    status_after = client.get("/api/demo/status", headers=headers).json()
    assert status_after["session_runs_used"] == 1


def test_retry_failed_run_is_free_and_bypasses_cooldown_and_exhausted_quota(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    DemoSession, DailyQuotaUsage = _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 11, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock)

    client = TestClient(app)
    token = client.post("/api/demo/activate").json()["session_token"]
    headers = {"X-Demo-Session": token}

    start_res = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert start_res.status_code == 202
    run_id = uuid.UUID(str(start_res.json()["run_id"]))

    # Mark run FAILED and exhaust both session (5/5) and daily (40/40) while inside 10s cooldown
    with seeded_session_factory() as db:
        run_row = db.get(AgentRun, run_id)
        assert run_row is not None
        run_row.status = "FAILED"
        run_row.checkpoint_step = 2
        session_row = db.get(DemoSession, token)
        assert session_row is not None
        session_row.runs_used = 5
        session_row.last_triggered_at = clock.now()
        daily_row = db.get(DailyQuotaUsage, date(2026, 12, 30))
        assert daily_row is not None
        daily_row.live_runs_used = 40
        db.commit()

    agent.clear_agent_runs()
    clock.advance(1.0)

    retry_res = client.post(f"/api/agent/runs/{run_id}/retry", headers=headers)
    assert retry_res.status_code == 202, retry_res.text
    assert retry_res.json()["checkpoint_step"] == 2

    with seeded_session_factory() as db:
        session_row = db.get(DemoSession, token)
        daily_row = db.get(DailyQuotaUsage, date(2026, 12, 30))
        assert session_row is not None and session_row.runs_used == 5
        assert daily_row is not None and daily_row.live_runs_used == 40


def test_demo_reset_preserves_quota_tables_and_db_error_rolls_back_quota_atomically(
    seeded_session_factory: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    DemoSession, DailyQuotaUsage = _require_quota_models()
    clock = _MutableClock(datetime(2026, 12, 30, 12, 0, 0, tzinfo=timezone.utc))  # noqa: UP017
    _override_db_dependencies(seeded_session_factory)
    _patch_quota_env(monkeypatch, clock=clock)

    client = TestClient(app)
    token = client.post("/api/demo/activate").json()["session_token"]
    headers = {"X-Demo-Session": token}

    # Execute 2 live runs -> session=2, daily=2; leave 10s cooldown active on 2nd run
    first_res = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert first_res.status_code == 202
    clock.advance(11)
    second_res = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert second_res.status_code == 202

    # Part A: POST /api/demo/reset at T+2s must preserve runs_used, daily, AND active last_triggered_at
    clock.advance(2)
    reset_res = client.post("/api/demo/reset", headers=headers)
    assert reset_res.status_code == 200, reset_res.text

    status_after_reset = client.get("/api/demo/status", headers=headers).json()
    assert status_after_reset["session_active"] is True
    assert status_after_reset["session_runs_used"] == 2
    assert status_after_reset["daily_runs_used"] == 2
    assert status_after_reset["cooldown_remaining_seconds"] == 8

    # Part B: Simulate DB failure inside create_agent_run after cooldown -> 503 & atomic rollback
    clock.advance(9)
    def _boom_create_agent_run(*_args: Any, **_kwargs: Any) -> Any:
        raise OperationalError(
            statement="INSERT INTO agent_runs",
            params={},
            orig=RuntimeError("simulated neon failure secret_password_123"),
        )

    monkeypatch.setattr("backend.app.main.create_agent_run", _boom_create_agent_run)
    failed_start = client.post(
        "/api/agent/what-if",
        headers=headers,
        json={"scenario_code": "DEMAND_SPIKE_DELAY"},
    )
    assert failed_start.status_code == 503, failed_start.text
    assert failed_start.json()["code"] == "DATABASE_UNAVAILABLE"
    assert "secret_password_123" not in failed_start.text

    with seeded_session_factory() as db:
        session_row = db.get(DemoSession, token)
        daily_row = db.get(DailyQuotaUsage, date(2026, 12, 30))
        assert session_row is not None and session_row.runs_used == 2
        assert daily_row is not None and daily_row.live_runs_used == 2


def test_sanitized_503_on_demo_endpoints_and_openapi_contract_sync() -> None:
    _require_quota_models()
    client = TestClient(app)

    failing_cases = [
        ("POST", "/api/demo/activate", None),
        ("GET", "/api/demo/status", None),
        ("POST", "/api/demo/reset", {"X-Demo-Session": "demo-any-token"}),
    ]

    for method, path, headers in failing_cases:
        stub = _FailingRollbackSessionStub()

        def _make_override(target_stub: _FailingRollbackSessionStub) -> Any:
            def _override() -> Generator[_FailingRollbackSessionStub, None, None]:
                yield target_stub

            return _override

        app.dependency_overrides[get_db] = _make_override(stub)
        try:
            res = client.request(method, path, headers=headers)
        finally:
            app.dependency_overrides.clear()

        assert res.status_code == 503, f"{method} {path} -> {res.status_code}: {res.text}"
        assert res.json()["code"] == "DATABASE_UNAVAILABLE"
        assert "secret_password_123" not in res.text
        assert "neon.tech" not in res.text
        assert "Traceback" not in res.text
        assert stub.rolled_back is True, f"{method} {path} harus memanggil db.rollback()"

    spec = json.loads(OPENAPI_PATH.read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]
    paths = spec["paths"]

    assert "replay_reason" in schemas["DemoStatusResponse"]["properties"]
    assert "replay_reason" in schemas["AgentRunStartResponse"]["properties"]
    assert "quota_status" in schemas["AgentRunStartResponse"]["properties"]
    assert "replay_reason" in schemas["HitlRejectResponse"]["properties"]
    assert "quota_status" in schemas["HitlRejectResponse"]["properties"]

    assert "503" in paths["/api/demo/activate"]["post"]["responses"]
    assert "503" in paths["/api/demo/status"]["get"]["responses"]
    assert "429" in paths["/api/agent/what-if"]["post"]["responses"]
    assert "429" in paths["/api/hitl/{draft_id}/replan"]["post"]["responses"]
    assert "429" in paths["/api/hitl/{draft_id}/reject"]["post"]["responses"]

    with pytest.raises(ValidationError):
        Settings(demo_session_runs_limit=-1)
    with pytest.raises(ValidationError):
        Settings(demo_daily_runs_limit=-5)
    with pytest.raises(ValidationError):
        Settings(demo_cooldown_seconds=-1)
