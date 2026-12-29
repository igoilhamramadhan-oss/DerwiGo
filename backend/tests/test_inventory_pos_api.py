"""Integration & business-invariant tests for FEFO Batches, Manual POS, & Mock Supplier Catalog (Issue #6).

Covers:
- AC-1: Public GET /api/batches (FEFO expires_at ASC, hours_to_expiry, status_badge),
        GET /api/sales-logs (latest first), & GET /api/mock-suppliers/catalog (effective_unit_price_idr)
- AC-3: Atomic multi-batch FEFO deduction on POST /api/sales-logs (1A) + agent_run_id=None
- AC-4: Insufficient stock rejection (409 INSUFFICIENT_STOCK) with full rollback (1A)
- AC-6: X-Demo-Session guard (401), invalid qty (422), missing branch/ingredient (404)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.models import Batch, Branch, Ingredient, SalesLog, Supplier


def _seed_isolated_branch_and_ingredient(
    session: Session,
    branch_id: str,
    ingredient_id: str,
) -> tuple[Branch, Ingredient]:
    branch = Branch(
        id=branch_id,
        code=branch_id,
        name=f"Cabang Uji {branch_id}",
        location="Jakarta",
        transfer_cost_base_idr=Decimal("25000.00"),
    )
    ingredient = Ingredient(
        id=ingredient_id,
        sku=ingredient_id,
        name=f"Bahan Uji {ingredient_id}",
        unit="kg",
        default_shelf_life_hours=72,
        safety_stock_qty=Decimal("5.00"),
        unit_cost_idr=Decimal("100000.00"),
    )
    session.add_all([branch, ingredient])
    session.flush()
    return branch, ingredient


# ---------------------------------------------------------------------------
# AC-1: GET /api/batches (FEFO Ordering, Filter, & Status Badge)
# ---------------------------------------------------------------------------


def test_get_batches_public_fefo_order_filters_and_badges(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017
    _seed_isolated_branch_and_ingredient(isolated_db_session, "CBG-FEFO", "BHM-FEFO")

    # Sisipkan secara sengaja tidak berurutan untuk membuktikan ORDER BY expires_at ASC
    isolated_db_session.add_all(
        [
            Batch(
                batch_id="BATCH-FEFO-SAFE",
                branch_id="CBG-FEFO",
                ingredient_id="BHM-FEFO",
                remaining_qty=Decimal("6.00"),
                received_at=now - timedelta(hours=6),
                expires_at=now + timedelta(hours=40),
            ),
            Batch(
                batch_id="BATCH-FEFO-CRIT",
                branch_id="CBG-FEFO",
                ingredient_id="BHM-FEFO",
                remaining_qty=Decimal("2.00"),
                received_at=now - timedelta(hours=36),
                expires_at=now + timedelta(hours=6),
            ),
            Batch(
                batch_id="BATCH-FEFO-SOON",
                branch_id="CBG-FEFO",
                ingredient_id="BHM-FEFO",
                remaining_qty=Decimal("4.00"),
                received_at=now - timedelta(hours=24),
                expires_at=now + timedelta(hours=18),
            ),
            Batch(
                batch_id="BATCH-FEFO-EMPTY",
                branch_id="CBG-FEFO",
                ingredient_id="BHM-FEFO",
                remaining_qty=Decimal("0.00"),
                received_at=now - timedelta(hours=40),
                expires_at=now + timedelta(hours=50),
            ),
        ]
    )
    isolated_db_session.commit()

    # Tanpa X-Demo-Session tetap 200 (public preview)
    res = api_client.get("/api/batches?branch_id=CBG-FEFO&ingredient_id=BHM-FEFO")
    assert res.status_code == 200
    items = res.json()

    assert [b["batch_id"] for b in items] == [
        "BATCH-FEFO-CRIT",
        "BATCH-FEFO-SOON",
        "BATCH-FEFO-SAFE",
        "BATCH-FEFO-EMPTY",
    ]
    assert items[0]["status_badge"] == "CRITICAL"
    assert items[1]["status_badge"] == "EXPIRING_SOON"
    assert items[2]["status_badge"] == "SAFE"
    assert items[0]["hours_to_expiry"] < items[1]["hours_to_expiry"] < items[2]["hours_to_expiry"]
    assert items[0]["branch_name"] == "Cabang Uji CBG-FEFO"
    assert items[0]["ingredient_name"] == "Bahan Uji BHM-FEFO"
    assert items[0]["unit"] == "kg"

    # Filter only_available=true menyembunyikan batch habis 0.00
    avail_res = api_client.get(
        "/api/batches?branch_id=CBG-FEFO&ingredient_id=BHM-FEFO&only_available=true"
    )
    assert avail_res.status_code == 200
    assert [b["batch_id"] for b in avail_res.json()] == [
        "BATCH-FEFO-CRIT",
        "BATCH-FEFO-SOON",
        "BATCH-FEFO-SAFE",
    ]


def test_get_sales_logs_public_ordered_latest_first_and_filterable(
    api_client: TestClient,
) -> None:
    all_res = api_client.get("/api/sales-logs")
    assert all_res.status_code == 200
    all_logs = all_res.json()
    assert len(all_logs) >= 5

    timestamps = [datetime.fromisoformat(item["recorded_at"]) for item in all_logs]
    assert timestamps == sorted(timestamps, reverse=True)

    filtered_res = api_client.get("/api/sales-logs?branch_id=CBG-A")
    assert filtered_res.status_code == 200
    filtered_logs = filtered_res.json()
    assert len(filtered_logs) >= 2
    assert all(item["branch_id"] == "CBG-A" for item in filtered_logs)


# ---------------------------------------------------------------------------
# AC-6: Guard & Validasi POST /api/sales-logs
# ---------------------------------------------------------------------------


def test_post_sales_log_requires_demo_session_and_validates_payload(
    api_client: TestClient,
    demo_headers: dict[str, str],
) -> None:
    payload = {
        "branch_id": "CBG-A",
        "ingredient_id": "BHM-SALMON",
        "qty_used": 1.0,
    }
    assert api_client.post("/api/sales-logs", json=payload).status_code == 401
    assert (
        api_client.post(
            "/api/sales-logs",
            headers={"X-Demo-Session": "  "},
            json=payload,
        ).status_code
        == 401
    )

    # qty_used <= 0 atau di bawah presisi minimum 0.01 (mis. 0.004) -> 422
    for invalid_qty in (0, -1.5, 0.004):
        res_invalid = api_client.post(
            "/api/sales-logs",
            headers=demo_headers,
            json={
                "branch_id": "CBG-A",
                "ingredient_id": "BHM-SALMON",
                "qty_used": invalid_qty,
            },
        )
        assert res_invalid.status_code == 422

    # Cabang atau bahan tidak ditemukan -> 404
    res_missing_branch = api_client.post(
        "/api/sales-logs",
        headers=demo_headers,
        json={"branch_id": "CBG-404", "ingredient_id": "BHM-SALMON", "qty_used": 1.0},
    )
    assert res_missing_branch.status_code == 404

    res_missing_ing = api_client.post(
        "/api/sales-logs",
        headers=demo_headers,
        json={"branch_id": "CBG-A", "ingredient_id": "BHM-404", "qty_used": 1.0},
    )
    assert res_missing_ing.status_code == 404


# ---------------------------------------------------------------------------
# AC-3: Pemotongan FEFO Multi-Batch Atomik (1A)
# ---------------------------------------------------------------------------


def test_post_sales_log_deducts_multi_batch_in_fefo_order_atomically(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017
    _seed_isolated_branch_and_ingredient(isolated_db_session, "CBG-POS1", "BHM-POS1")

    isolated_db_session.add_all(
        [
            Batch(
                batch_id="BATCH-POS1-EARLY",
                branch_id="CBG-POS1",
                ingredient_id="BHM-POS1",
                remaining_qty=Decimal("2.00"),
                received_at=now - timedelta(hours=20),
                expires_at=now + timedelta(hours=16),
            ),
            Batch(
                batch_id="BATCH-POS1-LATE",
                branch_id="CBG-POS1",
                ingredient_id="BHM-POS1",
                remaining_qty=Decimal("5.00"),
                received_at=now - timedelta(hours=6),
                expires_at=now + timedelta(hours=48),
            ),
        ]
    )
    isolated_db_session.commit()

    res = api_client.post(
        "/api/sales-logs",
        headers=demo_headers,
        json={
            "branch_id": "CBG-POS1",
            "ingredient_id": "BHM-POS1",
            "qty_used": 3.5,
            "note": "Simulasi lonjakan makan siang",
            "trigger_agent": True,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["agent_run_id"] is None
    assert body["sale"]["branch_id"] == "CBG-POS1"
    assert body["sale"]["ingredient_id"] == "BHM-POS1"
    assert body["sale"]["qty_used"] == 3.5

    # Verifikasi pemotongan FEFO: Batch 1 -> 0.00, Batch 2 -> 3.50
    batches_res = api_client.get("/api/batches?branch_id=CBG-POS1&ingredient_id=BHM-POS1")
    assert batches_res.status_code == 200
    by_batch = {b["batch_id"]: b["remaining_qty"] for b in batches_res.json()}
    assert by_batch["BATCH-POS1-EARLY"] == 0.0
    assert by_batch["BATCH-POS1-LATE"] == 3.5


# ---------------------------------------------------------------------------
# AC-4: Tolak Stok Tidak Cukup + Full Rollback (1A)
# ---------------------------------------------------------------------------


def test_post_sales_log_insufficient_stock_returns_409_and_rolls_back(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017
    _seed_isolated_branch_and_ingredient(isolated_db_session, "CBG-POS2", "BHM-POS2")

    isolated_db_session.add_all(
        [
            Batch(
                batch_id="BATCH-POS2-A",
                branch_id="CBG-POS2",
                ingredient_id="BHM-POS2",
                remaining_qty=Decimal("1.00"),
                received_at=now - timedelta(hours=20),
                expires_at=now + timedelta(hours=16),
            ),
            Batch(
                batch_id="BATCH-POS2-B",
                branch_id="CBG-POS2",
                ingredient_id="BHM-POS2",
                remaining_qty=Decimal("2.00"),
                received_at=now - timedelta(hours=6),
                expires_at=now + timedelta(hours=48),
            ),
        ]
    )
    isolated_db_session.commit()

    before_log_count = int(
        isolated_db_session.scalar(
            select(func.count())
            .select_from(SalesLog)
            .where(SalesLog.branch_id == "CBG-POS2")
        )
        or 0
    )

    res = api_client.post(
        "/api/sales-logs",
        headers=demo_headers,
        json={
            "branch_id": "CBG-POS2",
            "ingredient_id": "BHM-POS2",
            "qty_used": 5.0,
        },
    )
    assert res.status_code == 409
    err = res.json()
    assert err["code"] == "INSUFFICIENT_STOCK"
    assert "message" in err

    # Pastikan rollback penuh: nol SalesLog baru dan kedua batch tetap utuh (1.00 & 2.00)
    isolated_db_session.expire_all()
    after_log_count = int(
        isolated_db_session.scalar(
            select(func.count())
            .select_from(SalesLog)
            .where(SalesLog.branch_id == "CBG-POS2")
        )
        or 0
    )
    assert after_log_count == before_log_count

    batch_a = isolated_db_session.get(Batch, "BATCH-POS2-A")
    batch_b = isolated_db_session.get(Batch, "BATCH-POS2-B")
    assert batch_a is not None and batch_a.remaining_qty == Decimal("1.00")
    assert batch_b is not None and batch_b.remaining_qty == Decimal("2.00")


# ---------------------------------------------------------------------------
# AC-1: GET /api/mock-suppliers/catalog (effective_unit_price_idr via Decimal)
# ---------------------------------------------------------------------------


def test_mock_supplier_catalog_computes_effective_unit_price_idr(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    # Tanpa header X-Demo-Session -> 200 OK
    res = api_client.get("/api/mock-suppliers/catalog?ingredient_id=BHM-SALMON")
    assert res.status_code == 200
    catalog = res.json()
    assert len(catalog) == 3

    by_id = {item["id"]: item for item in catalog}
    # BHM-SALMON unit_cost_idr = 185000.00
    assert by_id["SUP-PRIMARY"]["effective_unit_price_idr"] == 185000.0
    assert by_id["SUP-BACKUP"]["effective_unit_price_idr"] == 218300.0
    assert by_id["SUP-EMERGENCY"]["effective_unit_price_idr"] == 249750.0
    assert [item["id"] for item in catalog] == [
        "SUP-PRIMARY",
        "SUP-BACKUP",
        "SUP-EMERGENCY",
    ]

    # Tambah pemasok khusus Salmon dengan unit_price_idr eksplisit -> harus dipakai langsung
    isolated_db_session.add(
        Supplier(
            id="SUP-SALMON-DIRECT",
            name="PT Nelayan Salmon Direct",
            tier="BACKUP",
            ingredient_id="BHM-SALMON",
            unit_price_idr=Decimal("175000.00"),
            price_multiplier=Decimal("1.50"),
            moq_qty=Decimal("2.00"),
            lead_time_hours=8,
            is_mock_api=True,
        )
    )
    isolated_db_session.commit()

    res_with_custom = api_client.get("/api/mock-suppliers/catalog?ingredient_id=BHM-SALMON")
    assert res_with_custom.status_code == 200
    items_with_custom = res_with_custom.json()
    assert items_with_custom[0]["id"] == "SUP-SALMON-DIRECT"
    assert items_with_custom[0]["effective_unit_price_idr"] == 175000.0

    # Panggilan tanpa ingredient_id tidak boleh crash (None untuk generic unit_price_idr == 0)
    res_all = api_client.get("/api/mock-suppliers/catalog")
    assert res_all.status_code == 200
    all_by_id = {item["id"]: item for item in res_all.json()}
    assert all_by_id["SUP-PRIMARY"]["effective_unit_price_idr"] is None
    assert all_by_id["SUP-SALMON-DIRECT"]["effective_unit_price_idr"] == 175000.0

    # ingredient_id tidak ditemukan -> 404
    res_missing = api_client.get("/api/mock-suppliers/catalog?ingredient_id=BHM-TIDAK-ADA")
    assert res_missing.status_code == 404
