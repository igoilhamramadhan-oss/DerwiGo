"""Pydantic request & response schemas for DerwiGo FastAPI backend."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    field_validator,
    model_validator,
)

# Gunakan Decimal di Python untuk presisi rupiah/gramasi, namun serialisasikan ke JSON number
# agar kontrak OpenAPI & TypeScript Frontend langsung menerima tipe `number`.
DecimalNumber = Annotated[
    Decimal,
    PlainSerializer(lambda value: float(value), return_type=float, when_used="json"),
]

StockHealthBadge = Literal["SAFE", "EXPIRING_SOON", "CRITICAL"]
SupplierTier = Literal["PRIMARY", "BACKUP", "EMERGENCY"]
WhatIfScenarioCode = Literal[
    "DEMAND_SPIKE_DELAY",
    "EXPIRY_SURPLUS_RESCUE",
    "MOQ_WASTE_TRAP",
    "CUSTOM",
]
AgentRunMode = Literal["LIVE_GEMINI", "REPLAY_MODE"]
ReplayReason = Literal[
    "SESSION_LIMIT_REACHED",
    "DAILY_LIMIT_REACHED",
    "API_KEY_UNAVAILABLE",
]
AgentRunStatus = Literal["PENDING", "RUNNING", "FAILED", "INTERRUPTED_HITL"]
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
HitlStatus = Literal[
    "PENDING_APPROVAL",
    "APPROVED",
    "MANUAL_OVERRIDE",
    "REJECTED",
    "STALE_REPLAN_REQUIRED",
]


def _empty_str_to_none(value: Any) -> Any:
    """Normalize empty/whitespace query strings (e.g. ?status=) to None."""
    if isinstance(value, str) and not value.strip():
        return None
    return value


OptionalHitlStatus = Annotated[HitlStatus | None, BeforeValidator(_empty_str_to_none)]
TransferTicketStatus = Literal["IN_TRANSIT", "RECEIVED"]
OptionalTransferStatus = Annotated[
    TransferTicketStatus | None, BeforeValidator(_empty_str_to_none)
]
AuditActorRole = Literal["MANAGER", "KITCHEN_HEAD", "AI_AGENT", "SYSTEM"]
OptionalAuditActorRole = Annotated[
    AuditActorRole | None, BeforeValidator(_empty_str_to_none)
]


class HealthResponse(BaseModel):
    status: str
    database: str


class ErrorResponse(BaseModel):
    code: str
    message: str
    detail: dict[str, Any] | None = None


class MessageResponse(BaseModel):
    message: str


# ---------------------------------------------------------------------------
# Demo Session & Quota Status (E1-S2 — FR-01, RULE-02)
# ---------------------------------------------------------------------------


class DemoStatusResponse(BaseModel):
    session_active: bool
    session_runs_used: int
    session_runs_limit: int
    daily_runs_used: int
    daily_runs_limit: int
    cooldown_remaining_seconds: int
    replay_mode: bool
    replay_reason: ReplayReason | None = None


class DemoActivateResponse(BaseModel):
    session_token: str
    role_default: str
    demo_credentials_note: str
    status: DemoStatusResponse


# ---------------------------------------------------------------------------
# Master Data: Branches, Ingredients, Suppliers (FR-14, FR-15, RULE-11)
# ---------------------------------------------------------------------------


class BranchCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    code: str = Field(min_length=1, max_length=32, examples=["CBG-D"])
    name: str = Field(min_length=1, max_length=120, examples=["Cabang Bintaro"])
    location: str = Field(min_length=1, max_length=160, examples=["Tangerang Selatan"])
    transfer_cost_base_idr: Decimal = Field(
        default=Decimal("25000.00"),
        ge=Decimal(0),
        le=Decimal("9999999999.99"),
        decimal_places=2,
        examples=[25000],
    )


class BranchSummary(BaseModel):
    id: str
    code: str
    name: str
    location: str
    transfer_cost_base_idr: DecimalNumber
    health_status: StockHealthBadge
    expiring_batch_count: int
    critical_ingredient_count: int
    created_at: datetime | None = None


class IngredientCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    sku: str = Field(min_length=1, max_length=32, examples=["BHM-07"])
    name: str = Field(min_length=1, max_length=120, examples=["Udang Kupas Segar"])
    unit: str = Field(min_length=1, max_length=24, examples=["kg"])
    default_shelf_life_hours: int = Field(ge=12, le=240, examples=[48])
    safety_stock_qty: Decimal = Field(
        ge=Decimal(0),
        le=Decimal("99999999.99"),
        decimal_places=2,
        examples=[5],
    )
    unit_cost_idr: Decimal = Field(
        ge=Decimal(0),
        le=Decimal("9999999999.99"),
        decimal_places=2,
        examples=[185000],
    )


class IngredientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    sku: str
    name: str
    unit: str
    default_shelf_life_hours: int
    safety_stock_qty: DecimalNumber
    unit_cost_idr: DecimalNumber
    created_at: datetime


class SupplierCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120, examples=["CV Segar Nusantara"])
    tier: SupplierTier
    ingredient_id: str | None = Field(default=None, max_length=64)
    unit_price_idr: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal(0),
        le=Decimal("9999999999.99"),
        decimal_places=2,
    )
    price_multiplier: Decimal = Field(
        default=Decimal("1.00"),
        ge=Decimal("0.01"),
        le=Decimal("999.99"),
        decimal_places=2,
    )
    moq_qty: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal(0),
        le=Decimal("99999999.99"),
        decimal_places=2,
    )
    lead_time_hours: int = Field(ge=1, examples=[12])

    @field_validator("ingredient_id", mode="before")
    @classmethod
    def _empty_ingredient_id_to_none(cls, value: Any) -> Any:
        if isinstance(value, str) and not value.strip():
            return None
        return value


class SupplierResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    tier: SupplierTier
    ingredient_id: str | None
    unit_price_idr: DecimalNumber
    price_multiplier: DecimalNumber
    moq_qty: DecimalNumber
    lead_time_hours: int
    is_mock_api: bool
    created_at: datetime


class SupplierCatalogItem(SupplierResponse):
    target_ingredient_id: str | None = None
    target_ingredient_name: str | None = None
    effective_unit_price_idr: DecimalNumber | None = None


# ---------------------------------------------------------------------------
# Inventory FEFO Batches & Manual POS Sales Logs (FR-03, FR-04, FR-14)
# ---------------------------------------------------------------------------


class InventoryBatchResponse(BaseModel):
    batch_id: str
    branch_id: str
    branch_name: str
    ingredient_id: str
    ingredient_name: str
    remaining_qty: DecimalNumber
    unit: str
    received_at: datetime
    expires_at: datetime
    hours_to_expiry: float
    status_badge: StockHealthBadge


class SalesLogCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    branch_id: str = Field(min_length=1, max_length=64)
    ingredient_id: str = Field(min_length=1, max_length=64)
    qty_used: Decimal = Field(
        ge=Decimal("0.01"),
        le=Decimal("99999999.99"),
        decimal_places=2,
    )
    note: str | None = None
    trigger_agent: bool = False


class SalesLogItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    branch_id: str
    ingredient_id: str
    qty_used: DecimalNumber
    note: str | None
    recorded_at: datetime


class SalesLogResponse(BaseModel):
    sale: SalesLogItem
    agent_run_id: uuid.UUID | None = None


# ---------------------------------------------------------------------------
# AI Agent 5-Tool Orchestration & SSE Thought Trace (E1-S3 — FR-05, FR-06)
# ---------------------------------------------------------------------------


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
    replay_reason: ReplayReason | None = None
    quota_status: DemoStatusResponse | None = None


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


class AgentRunStatusResponse(BaseModel):
    run_id: uuid.UUID
    scenario_code: str
    mode: AgentRunMode
    status: AgentRunStatus
    checkpoint_step: int = Field(ge=0, le=5)
    draft_id: uuid.UUID | None = None
    error_message: str | None = None
    events: list[AgentTraceEvent]
    created_at: datetime
    updated_at: datetime


# ---------------------------------------------------------------------------
# HITL Queue, Basic Approve, & Full Demo Reset (E1-S4a — FR-03, FR-07, RULE-06, RULE-12)
# ---------------------------------------------------------------------------


class HitlDraftResponse(BaseModel):
    draft_id: uuid.UUID
    run_id: uuid.UUID
    status: HitlStatus
    snapshot_timestamp: datetime
    target_branch_id: str
    target_branch_name: str
    source_branch_id: str | None = None
    source_branch_name: str | None = None
    locked_batch_id: str | None = None
    ingredient_id: str
    ingredient_name: str
    ingredient_unit: str
    net_deficit_qty: DecimalNumber
    proposed_transfer_qty: DecimalNumber
    estimated_transfer_cost_idr: DecimalNumber
    saved_waste_value_idr: DecimalNumber
    proposed_supplier_id: str | None = None
    proposed_supplier_name: str | None = None
    proposed_po_qty: DecimalNumber
    estimated_po_cost_idr: DecimalNumber
    waste_risk_warning: bool
    reject_count: int
    badges: list[str]
    reasoning_summary: str
    created_at: datetime


class HitlApproveResponse(BaseModel):
    draft: HitlDraftResponse
    audit_log_id: uuid.UUID
    message: str
    transfer_ticket_id: uuid.UUID | None = None
    purchase_order_id: uuid.UUID | None = None
    idempotency_key: uuid.UUID | None = None
    duplicate_prevented: bool = False


class HitlEditApproveRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    proposed_transfer_qty: Decimal = Field(
        ge=Decimal("0.00"),
        le=Decimal("99999999.99"),
        decimal_places=2,
    )
    proposed_po_qty: Decimal = Field(
        ge=Decimal("0.00"),
        le=Decimal("99999999.99"),
        decimal_places=2,
    )
    proposed_supplier_id: str | None = Field(default=None, max_length=64)
    confirm_override: bool = False

    @field_validator("proposed_supplier_id", mode="before")
    @classmethod
    def _normalize_supplier_id(cls, value: Any) -> Any:
        return _empty_str_to_none(value)

    @model_validator(mode="after")
    def _validate_non_empty_plan(self) -> HitlEditApproveRequest:
        if self.proposed_transfer_qty + self.proposed_po_qty <= Decimal("0.00"):
            raise ValueError(
                "Minimal salah satu dari proposed_transfer_qty atau proposed_po_qty "
                "harus lebih dari 0."
            )
        if self.proposed_po_qty > Decimal("0.00") and not self.proposed_supplier_id:
            raise ValueError(
                "proposed_supplier_id wajib diisi ketika proposed_po_qty lebih dari 0."
            )
        return self


class HitlRejectRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    reject_reason: str = Field(min_length=3, max_length=500)
    close_permanently: bool = False
    avoid_supplier_id: str | None = Field(default=None, max_length=64)
    avoid_source_branch_id: str | None = Field(default=None, max_length=64)
    prefer_fastest_lead_time: bool = False

    @field_validator("avoid_supplier_id", "avoid_source_branch_id", mode="before")
    @classmethod
    def _normalize_optional_ids(cls, value: Any) -> Any:
        return _empty_str_to_none(value)


class HitlRejectResponse(BaseModel):
    draft: HitlDraftResponse
    audit_log_id: uuid.UUID
    reject_count: int
    manual_adjustment_required: bool
    replan_run_id: uuid.UUID | None = None
    stream_url: str | None = None
    mode: AgentRunMode | None = None
    replay_reason: ReplayReason | None = None
    quota_status: DemoStatusResponse | None = None
    message: str


# ---------------------------------------------------------------------------
# Downstream Mock Supplier PO Webhook (E2-S2 — FR-09, RULE-10)
# ---------------------------------------------------------------------------


class MockSupplierPoRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    idempotency_key: uuid.UUID
    supplier_id: str = Field(min_length=1, max_length=64)
    target_branch_id: str = Field(min_length=1, max_length=64)
    ingredient_id: str = Field(min_length=1, max_length=64)
    qty: Decimal = Field(
        ge=Decimal("0.01"),
        le=Decimal("99999999.99"),
        decimal_places=2,
    )
    total_cost_idr: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        le=Decimal("9999999999.99"),
        decimal_places=2,
    )


class PurchaseOrderResponse(BaseModel):
    po_id: uuid.UUID
    supplier_id: str
    target_branch_id: str
    ingredient_id: str
    qty: DecimalNumber
    total_cost_idr: DecimalNumber
    idempotency_key: uuid.UUID
    duplicate_prevented: bool
    status: str
    created_at: datetime


# ---------------------------------------------------------------------------
# Logistics Transfers, Purchase Order List, & Audit Logs (E2-S4a)
# ---------------------------------------------------------------------------


class TransferTicketResponse(BaseModel):
    ticket_id: uuid.UUID
    source_branch_id: str
    source_branch_name: str
    target_branch_id: str
    target_branch_name: str
    locked_batch_id: str
    ingredient_id: str
    ingredient_name: str
    ingredient_unit: str
    qty: DecimalNumber
    status: TransferTicketStatus
    expires_at: datetime | None = None
    hours_to_expiry: float | None = None
    expiry_badge: StockHealthBadge | None = None
    created_at: datetime
    received_at: datetime | None = None


class TransferConfirmRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    branch_id: str | None = Field(default=None, max_length=64)

    @field_validator("branch_id", mode="before")
    @classmethod
    def _normalize_branch_id(cls, value: Any) -> Any:
        return _empty_str_to_none(value)


class TransferConfirmResponse(BaseModel):
    ticket: TransferTicketResponse
    created_batch: InventoryBatchResponse
    audit_log_id: uuid.UUID
    message: str


class PurchaseOrderListItem(BaseModel):
    po_id: uuid.UUID
    supplier_id: str
    supplier_name: str
    target_branch_id: str
    target_branch_name: str
    ingredient_id: str
    ingredient_name: str
    ingredient_unit: str
    qty: DecimalNumber
    total_cost_idr: DecimalNumber
    idempotency_key: uuid.UUID
    duplicate_prevented: bool
    status: str
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: uuid.UUID
    event_type: str
    actor_role: AuditActorRole
    summary: str
    snapshot_timestamp: datetime | None = None
    idempotency_key: uuid.UUID | None = None
    manual_override: bool
    reject_reason: str | None = None
    metadata_json: dict[str, Any] | None = None
    created_at: datetime


class ResetCounts(BaseModel):
    branches: int
    ingredients: int
    suppliers: int
    batches: int
    sales_logs: int
    hitl_queue: int
    transfer_tickets: int
    purchase_orders: int
    audit_logs: int


class DemoResetResponse(BaseModel):
    message: str
    reset_at: datetime
    counts: ResetCounts
