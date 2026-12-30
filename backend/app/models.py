"""SQLAlchemy 2.0 ORM models for DerwiGo's 12 PostgreSQL tables (9 core + agent_runs + Q1 quota).

Primary key convention (locked in /design-review #1):
- Readable String(64) slugs for master entities and FEFO batch_id
- Native PostgreSQL UUID for transactional/audit records
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.app.database import Base


class Branch(Base):
    __tablename__ = "branches"
    __table_args__ = (
        CheckConstraint(
            "transfer_cost_base_idr >= 0",
            name="ck_branches_transfer_cost_non_negative",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    location: Mapped[str] = mapped_column(String(160), nullable=False)
    transfer_cost_base_idr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("25000.00")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Ingredient(Base):
    __tablename__ = "ingredients"
    __table_args__ = (
        CheckConstraint(
            "default_shelf_life_hours BETWEEN 12 AND 240",
            name="ck_ingredients_shelf_life_range",
        ),
        CheckConstraint(
            "safety_stock_qty >= 0",
            name="ck_ingredients_safety_stock_non_negative",
        ),
        CheckConstraint(
            "unit_cost_idr >= 0",
            name="ck_ingredients_unit_cost_non_negative",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sku: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    unit: Mapped[str] = mapped_column(String(24), nullable=False)
    default_shelf_life_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    safety_stock_qty: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    unit_cost_idr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        CheckConstraint(
            "tier IN ('PRIMARY', 'BACKUP', 'EMERGENCY')",
            name="ck_suppliers_valid_tier",
        ),
        CheckConstraint(
            "unit_price_idr >= 0",
            name="ck_suppliers_unit_price_non_negative",
        ),
        CheckConstraint(
            "price_multiplier > 0",
            name="ck_suppliers_price_multiplier_positive",
        ),
        CheckConstraint(
            "moq_qty >= 0",
            name="ck_suppliers_moq_non_negative",
        ),
        CheckConstraint(
            "lead_time_hours >= 1",
            name="ck_suppliers_lead_time_positive",
        ),
    )

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    tier: Mapped[str] = mapped_column(String(24), nullable=False)
    ingredient_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("ingredients.id", ondelete="RESTRICT"),
        nullable=True,
    )
    unit_price_idr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0.00")
    )
    price_multiplier: Mapped[Decimal] = mapped_column(
        Numeric(5, 2), nullable=False, server_default=text("1.00")
    )
    moq_qty: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, server_default=text("0.00")
    )
    lead_time_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    is_mock_api: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("true")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class Batch(Base):
    __tablename__ = "batches"
    __table_args__ = (
        CheckConstraint("remaining_qty >= 0", name="ck_batches_qty_non_negative"),
        CheckConstraint("expires_at > received_at", name="ck_batches_expiry_after_received"),
        Index("ix_batches_fefo", "branch_id", "ingredient_id", "expires_at"),
    )

    batch_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    branch_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("ingredients.id", ondelete="RESTRICT"),
        nullable=False,
    )
    remaining_qty: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SalesLog(Base):
    __tablename__ = "sales_logs"
    __table_args__ = (
        CheckConstraint("qty_used > 0", name="ck_sales_logs_qty_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    branch_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("ingredients.id", ondelete="RESTRICT"),
        nullable=False,
    )
    qty_used: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class HitlQueue(Base):
    __tablename__ = "hitl_queue"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'MANUAL_OVERRIDE', 'REJECTED', 'STALE_REPLAN_REQUIRED')",
            name="ck_hitl_queue_valid_status",
        ),
        CheckConstraint("net_deficit_qty >= 0", name="ck_hitl_queue_deficit_non_negative"),
        CheckConstraint(
            "proposed_transfer_qty >= 0",
            name="ck_hitl_queue_transfer_qty_non_negative",
        ),
        CheckConstraint(
            "estimated_transfer_cost_idr >= 0",
            name="ck_hitl_queue_transfer_cost_non_negative",
        ),
        CheckConstraint(
            "saved_waste_value_idr >= 0",
            name="ck_hitl_queue_saved_waste_non_negative",
        ),
        CheckConstraint(
            "proposed_po_qty >= 0",
            name="ck_hitl_queue_po_qty_non_negative",
        ),
        CheckConstraint(
            "estimated_po_cost_idr >= 0",
            name="ck_hitl_queue_po_cost_non_negative",
        ),
        CheckConstraint(
            "reject_count BETWEEN 0 AND 3",
            name="ck_hitl_queue_reject_count_range",
        ),
    )

    draft_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    run_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    snapshot_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    target_branch_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    source_branch_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=True,
    )
    locked_batch_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("batches.batch_id", ondelete="RESTRICT"),
        nullable=True,
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("ingredients.id", ondelete="RESTRICT"),
        nullable=False,
    )
    net_deficit_qty: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    proposed_transfer_qty: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, server_default=text("0.00")
    )
    estimated_transfer_cost_idr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0.00")
    )
    saved_waste_value_idr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0.00")
    )
    proposed_supplier_id: Mapped[str | None] = mapped_column(
        String(64),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=True,
    )
    proposed_po_qty: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), nullable=False, server_default=text("0.00")
    )
    estimated_po_cost_idr: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, server_default=text("0.00")
    )
    waste_risk_warning: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    reject_count: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    badges: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    reasoning_summary: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("''")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TransferTicket(Base):
    __tablename__ = "transfer_tickets"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_transfer_tickets_qty_positive"),
        CheckConstraint(
            "status IN ('IN_TRANSIT', 'RECEIVED')",
            name="ck_transfer_tickets_valid_status",
        ),
    )

    ticket_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_branch_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    target_branch_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    locked_batch_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("batches.batch_id", ondelete="RESTRICT"),
        nullable=False,
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("ingredients.id", ondelete="RESTRICT"),
        nullable=False,
    )
    qty: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        CheckConstraint("qty > 0", name="ck_purchase_orders_qty_positive"),
        CheckConstraint("total_cost_idr >= 0", name="ck_purchase_orders_cost_non_negative"),
    )

    po_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    supplier_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("suppliers.id", ondelete="RESTRICT"),
        nullable=False,
    )
    target_branch_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("branches.id", ondelete="RESTRICT"),
        nullable=False,
    )
    ingredient_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("ingredients.id", ondelete="RESTRICT"),
        nullable=False,
    )
    qty: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    total_cost_idr: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    idempotency_key: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), unique=True, nullable=False
    )
    duplicate_prevented: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, server_default=text("'SENT_TO_MOCK_WEBHOOK'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        CheckConstraint(
            "actor_role IN ('MANAGER', 'KITCHEN_HEAD', 'AI_AGENT', 'SYSTEM')",
            name="ck_audit_logs_valid_actor_role",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(24), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    snapshot_timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    idempotency_key: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    manual_override: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    reject_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Named metadata_json to avoid colliding with SQLAlchemy DeclarativeBase.metadata
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class AgentRun(Base):
    __tablename__ = "agent_runs"
    __table_args__ = (
        CheckConstraint(
            "mode IN ('LIVE_GEMINI', 'REPLAY_MODE')",
            name="ck_agent_runs_valid_mode",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'RUNNING', 'FAILED', 'INTERRUPTED_HITL')",
            name="ck_agent_runs_valid_status",
        ),
        CheckConstraint(
            "checkpoint_step BETWEEN 0 AND 5",
            name="ck_agent_runs_checkpoint_range",
        ),
        Index("ix_agent_runs_status", "status"),
    )

    run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_token: Mapped[str] = mapped_column(String(128), nullable=False)
    scenario_code: Mapped[str] = mapped_column(String(64), nullable=False)
    request_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    mode: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    checkpoint_step: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    context_json: Mapped[dict[str, Any]] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    events_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    draft_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("hitl_queue.draft_id", ondelete="SET NULL"),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DemoSession(Base):
    __tablename__ = "demo_sessions"
    __table_args__ = (
        CheckConstraint(
            "runs_used >= 0",
            name="ck_demo_sessions_runs_used_non_negative",
        ),
    )

    session_token: Mapped[str] = mapped_column(String(128), primary_key=True)
    runs_used: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    last_triggered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class DailyQuotaUsage(Base):
    __tablename__ = "daily_quota_usage"
    __table_args__ = (
        CheckConstraint(
            "live_runs_used >= 0",
            name="ck_daily_quota_usage_live_runs_non_negative",
        ),
    )

    quota_date_wib: Mapped[date] = mapped_column(Date, primary_key=True)
    live_runs_used: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
