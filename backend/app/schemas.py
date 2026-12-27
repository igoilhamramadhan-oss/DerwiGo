"""Pydantic response & request schemas for DerwiGo FastAPI backend."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

StockHealthBadge = Literal["SAFE", "EXPIRING_SOON", "CRITICAL"]


class HealthResponse(BaseModel):
    status: str
    database: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    detail: dict[str, Any] | None = None


class BranchSummary(BaseModel):
    id: str
    code: str
    name: str
    location: str
    transfer_cost_base_idr: float
    health_status: StockHealthBadge
    expiring_batch_count: int
    critical_ingredient_count: int


class DemoStatusResponse(BaseModel):
    session_active: bool
    session_runs_used: int
    session_runs_limit: int
    daily_runs_used: int
    daily_runs_limit: int
    cooldown_remaining_seconds: int
    replay_mode: bool


class DemoActivateResponse(BaseModel):
    session_token: str
    role_default: str
    demo_credentials_note: str
    status: DemoStatusResponse
