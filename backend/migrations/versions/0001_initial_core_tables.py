"""Create 9 initial core tables for DerwiGo.

Revision ID: 0001_initial_core_tables
Revises:
Create Date: 2026-12-24
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_core_tables"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "branches",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("code", sa.String(length=32), nullable=False, unique=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("location", sa.String(length=160), nullable=False),
        sa.Column(
            "transfer_cost_base_idr",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("25000.00"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "transfer_cost_base_idr >= 0",
            name="ck_branches_transfer_cost_non_negative",
        ),
    )

    op.create_table(
        "ingredients",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("sku", sa.String(length=32), nullable=False, unique=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("unit", sa.String(length=24), nullable=False),
        sa.Column("default_shelf_life_hours", sa.Integer(), nullable=False),
        sa.Column("safety_stock_qty", sa.Numeric(10, 2), nullable=False),
        sa.Column("unit_cost_idr", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "default_shelf_life_hours BETWEEN 12 AND 240",
            name="ck_ingredients_shelf_life_range",
        ),
        sa.CheckConstraint(
            "safety_stock_qty >= 0",
            name="ck_ingredients_safety_stock_non_negative",
        ),
        sa.CheckConstraint(
            "unit_cost_idr >= 0",
            name="ck_ingredients_unit_cost_non_negative",
        ),
    )

    op.create_table(
        "suppliers",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("name", sa.String(length=120), nullable=False, unique=True),
        sa.Column("tier", sa.String(length=24), nullable=False),
        sa.Column(
            "ingredient_id",
            sa.String(length=64),
            sa.ForeignKey("ingredients.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "unit_price_idr",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "price_multiplier",
            sa.Numeric(5, 2),
            nullable=False,
            server_default=sa.text("1.00"),
        ),
        sa.Column(
            "moq_qty",
            sa.Numeric(10, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column("lead_time_hours", sa.Integer(), nullable=False),
        sa.Column(
            "is_mock_api",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "tier IN ('PRIMARY', 'BACKUP', 'EMERGENCY')",
            name="ck_suppliers_valid_tier",
        ),
        sa.CheckConstraint(
            "unit_price_idr >= 0",
            name="ck_suppliers_unit_price_non_negative",
        ),
        sa.CheckConstraint(
            "price_multiplier > 0",
            name="ck_suppliers_price_multiplier_positive",
        ),
        sa.CheckConstraint("moq_qty >= 0", name="ck_suppliers_moq_non_negative"),
        sa.CheckConstraint(
            "lead_time_hours >= 1",
            name="ck_suppliers_lead_time_positive",
        ),
    )

    op.create_table(
        "batches",
        sa.Column("batch_id", sa.String(length=64), primary_key=True),
        sa.Column(
            "branch_id",
            sa.String(length=64),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ingredient_id",
            sa.String(length=64),
            sa.ForeignKey("ingredients.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("remaining_qty", sa.Numeric(10, 2), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("remaining_qty >= 0", name="ck_batches_qty_non_negative"),
        sa.CheckConstraint(
            "expires_at > received_at",
            name="ck_batches_expiry_after_received",
        ),
    )
    op.create_index(
        "ix_batches_fefo",
        "batches",
        ["branch_id", "ingredient_id", "expires_at"],
    )

    op.create_table(
        "sales_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "branch_id",
            sa.String(length=64),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ingredient_id",
            sa.String(length=64),
            sa.ForeignKey("ingredients.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("qty_used", sa.Numeric(10, 2), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("qty_used > 0", name="ck_sales_logs_qty_positive"),
    )

    op.create_table(
        "hitl_queue",
        sa.Column("draft_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("run_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("snapshot_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "target_branch_id",
            sa.String(length=64),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "source_branch_id",
            sa.String(length=64),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "locked_batch_id",
            sa.String(length=64),
            sa.ForeignKey("batches.batch_id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "ingredient_id",
            sa.String(length=64),
            sa.ForeignKey("ingredients.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("net_deficit_qty", sa.Numeric(10, 2), nullable=False),
        sa.Column(
            "proposed_transfer_qty",
            sa.Numeric(10, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "estimated_transfer_cost_idr",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "saved_waste_value_idr",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "proposed_supplier_id",
            sa.String(length=64),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column(
            "proposed_po_qty",
            sa.Numeric(10, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "estimated_po_cost_idr",
            sa.Numeric(12, 2),
            nullable=False,
            server_default=sa.text("0.00"),
        ),
        sa.Column(
            "waste_risk_warning",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "reject_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "badges",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
        sa.Column(
            "reasoning_summary",
            sa.Text(),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING_APPROVAL', 'APPROVED', 'MANUAL_OVERRIDE', 'REJECTED', 'STALE_REPLAN_REQUIRED')",
            name="ck_hitl_queue_valid_status",
        ),
        sa.CheckConstraint(
            "net_deficit_qty >= 0", name="ck_hitl_queue_deficit_non_negative"
        ),
        sa.CheckConstraint(
            "proposed_transfer_qty >= 0",
            name="ck_hitl_queue_transfer_qty_non_negative",
        ),
        sa.CheckConstraint(
            "estimated_transfer_cost_idr >= 0",
            name="ck_hitl_queue_transfer_cost_non_negative",
        ),
        sa.CheckConstraint(
            "saved_waste_value_idr >= 0",
            name="ck_hitl_queue_saved_waste_non_negative",
        ),
        sa.CheckConstraint(
            "proposed_po_qty >= 0", name="ck_hitl_queue_po_qty_non_negative"
        ),
        sa.CheckConstraint(
            "estimated_po_cost_idr >= 0", name="ck_hitl_queue_po_cost_non_negative"
        ),
        sa.CheckConstraint(
            "reject_count BETWEEN 0 AND 3", name="ck_hitl_queue_reject_count_range"
        ),
    )

    op.create_table(
        "transfer_tickets",
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "source_branch_id",
            sa.String(length=64),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "target_branch_id",
            sa.String(length=64),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "locked_batch_id",
            sa.String(length=64),
            sa.ForeignKey("batches.batch_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ingredient_id",
            sa.String(length=64),
            sa.ForeignKey("ingredients.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("qty", sa.Numeric(10, 2), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("qty > 0", name="ck_transfer_tickets_qty_positive"),
        sa.CheckConstraint(
            "status IN ('IN_TRANSIT', 'RECEIVED')",
            name="ck_transfer_tickets_valid_status",
        ),
    )

    op.create_table(
        "purchase_orders",
        sa.Column("po_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "supplier_id",
            sa.String(length=64),
            sa.ForeignKey("suppliers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "target_branch_id",
            sa.String(length=64),
            sa.ForeignKey("branches.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "ingredient_id",
            sa.String(length=64),
            sa.ForeignKey("ingredients.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("qty", sa.Numeric(10, 2), nullable=False),
        sa.Column("total_cost_idr", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "idempotency_key",
            postgresql.UUID(as_uuid=True),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "duplicate_prevented",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "status",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'SENT_TO_MOCK_WEBHOOK'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("qty > 0", name="ck_purchase_orders_qty_positive"),
        sa.CheckConstraint(
            "total_cost_idr >= 0", name="ck_purchase_orders_cost_non_negative"
        ),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("actor_role", sa.String(length=24), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("snapshot_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "manual_override",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("reject_reason", sa.Text(), nullable=True),
        sa.Column(
            "metadata_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "actor_role IN ('MANAGER', 'KITCHEN_HEAD', 'AI_AGENT', 'SYSTEM')",
            name="ck_audit_logs_valid_actor_role",
        ),
    )


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("purchase_orders")
    op.drop_table("transfer_tickets")
    op.drop_table("hitl_queue")
    op.drop_table("sales_logs")
    op.drop_index("ix_batches_fefo", table_name="batches")
    op.drop_table("batches")
    op.drop_table("suppliers")
    op.drop_table("ingredients")
    op.drop_table("branches")
