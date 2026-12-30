"""Add persistent demo_sessions & daily_quota_usage tables for Q1 quota guard (Issue #26 / E3-S1a).

Revision ID: 0003_add_demo_quota_tables
Revises: 0002_add_agent_runs
Create Date: 2026-12-30
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_add_demo_quota_tables"
down_revision: str | None = "0002_add_agent_runs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "demo_sessions",
        sa.Column("session_token", sa.String(length=128), primary_key=True),
        sa.Column(
            "runs_used",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("last_triggered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "runs_used >= 0",
            name="ck_demo_sessions_runs_used_non_negative",
        ),
    )

    op.create_table(
        "daily_quota_usage",
        sa.Column("quota_date_wib", sa.Date(), primary_key=True),
        sa.Column(
            "live_runs_used",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "live_runs_used >= 0",
            name="ck_daily_quota_usage_live_runs_non_negative",
        ),
    )


def downgrade() -> None:
    op.drop_table("daily_quota_usage")
    op.drop_table("demo_sessions")
