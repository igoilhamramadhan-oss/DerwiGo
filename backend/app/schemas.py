"""Pydantic response & request schemas for DerwiGo FastAPI backend."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

StockHealthBadge = Literal["SAFE", "EXPIRING_SOON", "CRITICAL"]
SupplierTier = Literal["PRIMARY", "BACKUP", "EMERGENCY"]
WhatIfScenarioCode = Literal[
    "DEMAND_SPIKE_DELAY",
    "EXPIRY_SURPLUS_RESCUE",
    "MOQ_WASTE_TRAP",
    "CUSTOM",
]
AgentRunMode = Literal["LIVE_GEMINI", "REPLAY_MODE"]
AgentToolName = Literal[
    "audit_inventory_and_pos",
    "evaluate_internal_transfer",
    "compare_supplier_catalog",
    "calculate_shelf_life_procurement",
    "stage_operational_drafts",
]
AgentTraceStatus = Literal[
    "RUNNING",
    "COMPLETED",
    "FAILED",
    "INTERRUPTED_HITL",
    "REPLAYED",
]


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


class SupplierResponse(BaseModel):
    id: str
    name: str
    tier: SupplierTier
    ingredient_id: str | None = None
    unit_price_idr: float
    price_multiplier: float
    moq_qty: float
    lead_time_hours: int
    is_mock_api: bool = True


class WhatIfRequest(BaseModel):
    scenario_code: WhatIfScenarioCode
    target_branch_id: str | None = None
    target_ingredient_id: str | None = None
    demand_multiplier: float | None = Field(default=None, ge=1.0)
    reject_feedback: str | None = None

    @model_validator(mode="after")
    def validate_custom_targets(self) -> WhatIfRequest:
        """Require explicit branch & ingredient IDs when running a CUSTOM scenario."""
        if self.scenario_code == "CUSTOM":
            branch_ok = bool(self.target_branch_id and self.target_branch_id.strip())
            ingredient_ok = bool(
                self.target_ingredient_id and self.target_ingredient_id.strip()
            )
            if not branch_ok or not ingredient_ok:
                raise ValueError(
                    "Skenario CUSTOM wajib menyertakan target_branch_id dan target_ingredient_id."
                )
        return self


class AgentRunStartResponse(BaseModel):
    run_id: uuid.UUID
    stream_url: str
    mode: AgentRunMode
    checkpoint_step: int = Field(default=0, ge=0, le=5)


class AgentTraceEvent(BaseModel):
    run_id: uuid.UUID
    step_index: int = Field(ge=1, le=5)
    tool_name: AgentToolName
    status: AgentTraceStatus
    summary: str
    tool_output: dict[str, Any] | None = None
    draft_id: uuid.UUID | None = None
    replay_mode: bool = False
    timestamp: datetime
