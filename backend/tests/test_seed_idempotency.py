"""Integration & schema invariant tests for idempotent synthetic seeder (Issue #1)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.models import (
    AuditLog,
    Batch,
    Branch,
    Ingredient,
    SalesLog,
    Supplier,
)
from backend.app.seed import seed_baseline


def _count_rows(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def test_seed_baseline_creates_expected_counts_and_is_idempotent(
    db_session: Session,
) -> None:
    seed_baseline(db_session)
    first_counts = {
        "branches": _count_rows(db_session, Branch),
        "ingredients": _count_rows(db_session, Ingredient),
        "suppliers": _count_rows(db_session, Supplier),
        "batches": _count_rows(db_session, Batch),
        "sales_logs": _count_rows(db_session, SalesLog),
    }

    assert first_counts["branches"] == 3
    assert first_counts["ingredients"] == 6
    assert first_counts["suppliers"] == 3
    assert first_counts["batches"] >= 6
    assert first_counts["sales_logs"] >= 3

    # Second execution must produce zero duplicate rows (RULE-11 / FR-03)
    seed_baseline(db_session)
    second_counts = {
        "branches": _count_rows(db_session, Branch),
        "ingredients": _count_rows(db_session, Ingredient),
        "suppliers": _count_rows(db_session, Supplier),
        "batches": _count_rows(db_session, Batch),
        "sales_logs": _count_rows(db_session, SalesLog),
    }

    assert second_counts == first_counts


def test_seed_batches_have_valid_fefo_timestamps(db_session: Session) -> None:
    seed_baseline(db_session)
    batches = list(db_session.scalars(select(Batch)).all())

    assert len(batches) > 0
    for batch in batches:
        assert batch.expires_at > batch.received_at
        assert batch.remaining_qty >= 0

    # At least one ingredient exists across multiple branches to demo FEFO transfer
    branches_per_ingredient: dict[str, set[str]] = {}
    for batch in batches:
        branches_per_ingredient.setdefault(batch.ingredient_id, set()).add(
            batch.branch_id
        )
    assert any(len(branches) >= 2 for branches in branches_per_ingredient.values())


def test_seed_suppliers_cover_primary_backup_and_emergency_tiers(
    db_session: Session,
) -> None:
    seed_baseline(db_session)
    suppliers = list(db_session.scalars(select(Supplier)).all())
    tiers = {supplier.tier for supplier in suppliers}

    assert tiers == {"PRIMARY", "BACKUP", "EMERGENCY"}
    emergency = next(s for s in suppliers if s.tier == "EMERGENCY")
    assert emergency.moq_qty == 0


def test_delete_branch_with_active_batches_is_restricted(
    db_session: Session,
) -> None:
    seed_baseline(db_session)
    branch = db_session.scalar(
        select(Branch).join(Batch, Batch.branch_id == Branch.id).limit(1)
    )
    assert branch is not None

    db_session.delete(branch)
    try:
        db_session.flush()
    except IntegrityError:
        db_session.rollback()
        return

    raise AssertionError(
        "Branch yang masih memiliki batch aktif seharusnya ditolak oleh ON DELETE RESTRICT."
    )


def test_audit_log_model_supports_metadata_json_without_clash() -> None:
    assert hasattr(AuditLog, "metadata_json")
    assert "metadata_json" in AuditLog.__table__.columns
