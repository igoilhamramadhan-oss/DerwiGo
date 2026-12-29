"""Pydantic request & response schemas for DerwiGo FastAPI backend."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

# Gunakan Decimal di Python untuk presisi rupiah/gramasi, namun serialisasikan ke JSON number
# agar kontrak OpenAPI & TypeScript Frontend langsung menerima tipe `number`.
DecimalNumber = Annotated[
    Decimal,
    PlainSerializer(lambda value: float(value), return_type=float, when_used="json"),
]

StockHealthBadge = Literal["SAFE", "EXPIRING_SOON", "CRITICAL"]
SupplierTier = Literal["PRIMARY", "BACKUP", "EMERGENCY"]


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
