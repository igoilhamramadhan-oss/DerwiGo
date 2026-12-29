"""Integration & contract tests for Master Data CRUD & RULE-11 guards (Issue #6).

Covers:
- AC-1: Public read-only GET (/api/branches, /api/ingredients, /api/suppliers) + health_status
- AC-2: Full CRUD (POST/PUT/DELETE) with server-generated slugs, immutability, & self-update PUT
- AC-5: RULE-11 referential delete protection (active batch, PENDING_APPROVAL, IN_TRANSIT, history)
- AC-6: X-Demo-Session guard (401), Pydantic validation & DB max_length (422), duplicate (409), 404
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.models import (
    Batch,
    Branch,
    HitlQueue,
    Ingredient,
    PurchaseOrder,
    SalesLog,
    Supplier,
    TransferTicket,
)


def _create_branch(
    client: TestClient,
    headers: dict[str, str],
    code: str = "CBG-D",
    name: str = "Cabang Bintaro",
    location: str = "Tangerang Selatan",
) -> dict[str, Any]:
    res = client.post(
        "/api/branches",
        headers=headers,
        json={"code": code, "name": name, "location": location},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _create_ingredient(
    client: TestClient,
    headers: dict[str, str],
    sku: str = "BHM-99",
    name: str = "Udang Kupas Segar",
    unit: str = "kg",
) -> dict[str, Any]:
    res = client.post(
        "/api/ingredients",
        headers=headers,
        json={
            "sku": sku,
            "name": name,
            "unit": unit,
            "default_shelf_life_hours": 48,
            "safety_stock_qty": 4.0,
            "unit_cost_idr": 120000.0,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


def _create_supplier(
    client: TestClient,
    headers: dict[str, str],
    name: str = "CV Tani Segar Mandiri",
    tier: str = "BACKUP",
    ingredient_id: str | None = None,
) -> dict[str, Any]:
    res = client.post(
        "/api/suppliers",
        headers=headers,
        json={
            "name": name,
            "tier": tier,
            "ingredient_id": ingredient_id,
            "unit_price_idr": 0.0,
            "moq_qty": 5.0,
            "lead_time_hours": 12,
        },
    )
    assert res.status_code == 201, res.text
    return res.json()


# ---------------------------------------------------------------------------
# AC-1: Read-Only Preview Publik & Ringkasan Kesehatan Cabang
# ---------------------------------------------------------------------------


def test_public_get_master_data_without_demo_session_returns_200(
    api_client: TestClient,
) -> None:
    branches_res = api_client.get("/api/branches")
    ingredients_res = api_client.get("/api/ingredients")
    suppliers_res = api_client.get("/api/suppliers")

    assert branches_res.status_code == 200
    assert ingredients_res.status_code == 200
    assert suppliers_res.status_code == 200

    assert len(branches_res.json()) == 3
    assert len(ingredients_res.json()) == 6
    assert len(suppliers_res.json()) == 3


def test_branches_health_summary_matches_seed_and_keeps_stockout_zero_critical(
    api_client: TestClient,
    isolated_db_session: Session,
) -> None:
    res = api_client.get("/api/branches")
    assert res.status_code == 200
    by_id = {row["id"]: row for row in res.json()}

    assert by_id["CBG-A"]["health_status"] == "CRITICAL"
    assert by_id["CBG-A"]["critical_ingredient_count"] >= 1
    assert by_id["CBG-B"]["health_status"] == "EXPIRING_SOON"
    assert by_id["CBG-B"]["expiring_batch_count"] >= 1
    assert by_id["CBG-C"]["health_status"] == "SAFE"

    # Jebakan stockout = 0: jika batch Salmon CBG-A habis sampai 0.00, CBG-A wajib tetap CRITICAL
    salmon_batch = isolated_db_session.get(Batch, "BATCH-A-SLM-01")
    assert salmon_batch is not None
    salmon_batch.remaining_qty = Decimal("0.00")
    isolated_db_session.commit()

    after_res = api_client.get("/api/branches")
    assert after_res.status_code == 200
    by_id_after = {row["id"]: row for row in after_res.json()}
    assert by_id_after["CBG-A"]["health_status"] == "CRITICAL"
    assert by_id_after["CBG-A"]["critical_ingredient_count"] >= 1


# ---------------------------------------------------------------------------
# AC-6: Guard X-Demo-Session (401) pada Seluruh Mutasi Master Data
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("POST", "/api/branches", {"code": "CBG-X", "name": "Test", "location": "JKT"}),
        ("PUT", "/api/branches/CBG-A", {"code": "CBG-A", "name": "Test", "location": "JKT"}),
        ("DELETE", "/api/branches/CBG-A", None),
        (
            "POST",
            "/api/ingredients",
            {
                "sku": "BHM-X",
                "name": "Test",
                "unit": "kg",
                "default_shelf_life_hours": 48,
                "safety_stock_qty": 2,
                "unit_cost_idr": 10000,
            },
        ),
        (
            "PUT",
            "/api/ingredients/BHM-SALMON",
            {
                "sku": "BHM-01",
                "name": "Test",
                "unit": "kg",
                "default_shelf_life_hours": 48,
                "safety_stock_qty": 2,
                "unit_cost_idr": 10000,
            },
        ),
        ("DELETE", "/api/ingredients/BHM-SALMON", None),
        (
            "POST",
            "/api/suppliers",
            {
                "name": "CV Test",
                "tier": "PRIMARY",
                "unit_price_idr": 0,
                "moq_qty": 0,
                "lead_time_hours": 12,
            },
        ),
        (
            "PUT",
            "/api/suppliers/SUP-PRIMARY",
            {
                "name": "CV Segar Nusantara",
                "tier": "PRIMARY",
                "unit_price_idr": 0,
                "moq_qty": 10,
                "lead_time_hours": 24,
            },
        ),
        ("DELETE", "/api/suppliers/SUP-PRIMARY", None),
    ],
)
def test_master_data_mutations_reject_missing_or_blank_demo_session(
    api_client: TestClient,
    method: str,
    path: str,
    payload: dict[str, Any] | None,
) -> None:
    for headers in ({}, {"X-Demo-Session": "   "}):
        res = api_client.request(method, path, headers=headers, json=payload)
        assert res.status_code == 401
        body = res.json()
        assert "code" in body and "message" in body


# ---------------------------------------------------------------------------
# AC-2: CRUD Master Data Sukses (Anti-Spoofing Slug, Self-Update PUT, Immutability)
# ---------------------------------------------------------------------------


def test_branch_crud_lifecycle_and_self_update(
    api_client: TestClient,
    demo_headers: dict[str, str],
) -> None:
    create_res = api_client.post(
        "/api/branches",
        headers=demo_headers,
        json={
            "id": "SPOOFED-ID",
            "code": "CBG-D",
            "name": "Cabang Bintaro",
            "location": "Tangerang Selatan",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["id"].startswith("CBG-")
    assert created["id"] != "SPOOFED-ID"
    assert created["transfer_cost_base_idr"] == 25000.0
    assert created["health_status"] == "SAFE"

    branch_id = created["id"]
    # Self-update dengan code sama tidak boleh ditolak 409
    update_res = api_client.put(
        f"/api/branches/{branch_id}",
        headers=demo_headers,
        json={
            "code": "CBG-D",
            "name": "Cabang Bintaro Jaya",
            "location": "Tangerang Selatan Sektor 9",
            "transfer_cost_base_idr": 32000.0,
        },
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["id"] == branch_id
    assert updated["name"] == "Cabang Bintaro Jaya"
    assert updated["transfer_cost_base_idr"] == 32000.0

    delete_res = api_client.delete(f"/api/branches/{branch_id}", headers=demo_headers)
    assert delete_res.status_code == 200
    assert "message" in delete_res.json()

    # Hapus ulang harus 404
    missing_res = api_client.delete(f"/api/branches/{branch_id}", headers=demo_headers)
    assert missing_res.status_code == 404


def test_ingredient_crud_lifecycle_and_self_update(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    created = _create_ingredient(api_client, demo_headers)
    ing_id = created["id"]
    assert ing_id.startswith("BHM-")

    orm_before = isolated_db_session.get(Ingredient, ing_id)
    assert orm_before is not None
    original_created_at = orm_before.created_at

    update_res = api_client.put(
        f"/api/ingredients/{ing_id}",
        headers=demo_headers,
        json={
            "sku": "BHM-99",
            "name": "Udang Kupas Jumbo",
            "unit": "kg",
            "default_shelf_life_hours": 36,
            "safety_stock_qty": 6.0,
            "unit_cost_idr": 135000.0,
        },
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["id"] == ing_id
    assert updated["name"] == "Udang Kupas Jumbo"

    isolated_db_session.expire_all()
    orm_after = isolated_db_session.get(Ingredient, ing_id)
    assert orm_after is not None
    assert orm_after.created_at == original_created_at

    delete_res = api_client.delete(f"/api/ingredients/{ing_id}", headers=demo_headers)
    assert delete_res.status_code == 200


def test_supplier_crud_lifecycle_and_self_update(
    api_client: TestClient,
    demo_headers: dict[str, str],
) -> None:
    created = _create_supplier(api_client, demo_headers)
    sup_id = created["id"]
    assert sup_id.startswith("SUP-")
    assert created["is_mock_api"] is True
    assert created["price_multiplier"] == 1.0

    update_res = api_client.put(
        f"/api/suppliers/{sup_id}",
        headers=demo_headers,
        json={
            "name": "CV Tani Segar Mandiri",
            "tier": "EMERGENCY",
            "ingredient_id": None,
            "unit_price_idr": 0.0,
            "price_multiplier": 1.25,
            "moq_qty": 0.0,
            "lead_time_hours": 6,
        },
    )
    assert update_res.status_code == 200
    updated = update_res.json()
    assert updated["id"] == sup_id
    assert updated["tier"] == "EMERGENCY"
    assert updated["price_multiplier"] == 1.25

    delete_res = api_client.delete(f"/api/suppliers/{sup_id}", headers=demo_headers)
    assert delete_res.status_code == 200


# ---------------------------------------------------------------------------
# AC-6: Validasi Input (422), Duplikat Unik (409), & Referensi Hilang (404)
# ---------------------------------------------------------------------------


def test_master_data_validation_rejects_invalid_payloads_with_422(
    api_client: TestClient,
    demo_headers: dict[str, str],
) -> None:
    invalid_cases = [
        # Branch: blank code, negative transfer cost, code > 32 chars
        ("/api/branches", {"code": "   ", "name": "Test", "location": "JKT"}),
        (
            "/api/branches",
            {"code": "CBG-NEG", "name": "Test", "location": "JKT", "transfer_cost_base_idr": -1},
        ),
        ("/api/branches", {"code": "C" * 33, "name": "Test", "location": "JKT"}),
        # Ingredient: shelf life outside 12..240, negative safety stock, unit > 24 chars
        (
            "/api/ingredients",
            {
                "sku": "BHM-11",
                "name": "Terlalu Cepat Basi",
                "unit": "kg",
                "default_shelf_life_hours": 11,
                "safety_stock_qty": 1,
                "unit_cost_idr": 10000,
            },
        ),
        (
            "/api/ingredients",
            {
                "sku": "BHM-241",
                "name": "Terlalu Lama",
                "unit": "kg",
                "default_shelf_life_hours": 241,
                "safety_stock_qty": 1,
                "unit_cost_idr": 10000,
            },
        ),
        (
            "/api/ingredients",
            {
                "sku": "BHM-UNIT",
                "name": "Unit Kepanjangan",
                "unit": "U" * 25,
                "default_shelf_life_hours": 48,
                "safety_stock_qty": 1,
                "unit_cost_idr": 10000,
            },
        ),
        # Supplier: invalid tier, lead_time_hours < 1, price_multiplier <= 0
        (
            "/api/suppliers",
            {
                "name": "CV Tier Aneh",
                "tier": "VIP",
                "unit_price_idr": 0,
                "moq_qty": 0,
                "lead_time_hours": 12,
            },
        ),
        (
            "/api/suppliers",
            {
                "name": "CV Lead Nol",
                "tier": "PRIMARY",
                "unit_price_idr": 0,
                "moq_qty": 0,
                "lead_time_hours": 0,
            },
        ),
        (
            "/api/suppliers",
            {
                "name": "CV Multiplier Nol",
                "tier": "PRIMARY",
                "unit_price_idr": 0,
                "price_multiplier": 0,
                "moq_qty": 0,
                "lead_time_hours": 6,
            },
        ),
        (
            "/api/suppliers",
            {
                "name": "CV Multiplier Overflow",
                "tier": "PRIMARY",
                "unit_price_idr": 0,
                "price_multiplier": 1000,
                "moq_qty": 0,
                "lead_time_hours": 6,
            },
        ),
        (
            "/api/suppliers",
            {
                "name": "CV Multiplier Terlalu Kecil",
                "tier": "PRIMARY",
                "unit_price_idr": 0,
                "price_multiplier": 0.001,
                "moq_qty": 0,
                "lead_time_hours": 6,
            },
        ),
    ]

    for path, payload in invalid_cases:
        res = api_client.post(path, headers=demo_headers, json=payload)
        assert res.status_code == 422, f"{path} with {payload} returned {res.status_code}"


def test_master_data_duplicate_unique_fields_return_409_without_raw_sql(
    api_client: TestClient,
    demo_headers: dict[str, str],
) -> None:
    dup_branch = api_client.post(
        "/api/branches",
        headers=demo_headers,
        json={"code": "CBG-A", "name": "Duplikat", "location": "Jakarta"},
    )
    dup_ing = api_client.post(
        "/api/ingredients",
        headers=demo_headers,
        json={
            "sku": "BHM-01",
            "name": "Duplikat Salmon",
            "unit": "kg",
            "default_shelf_life_hours": 48,
            "safety_stock_qty": 2,
            "unit_cost_idr": 10000,
        },
    )
    dup_sup = api_client.post(
        "/api/suppliers",
        headers=demo_headers,
        json={
            "name": "CV Segar Nusantara",
            "tier": "PRIMARY",
            "unit_price_idr": 0,
            "moq_qty": 5,
            "lead_time_hours": 12,
        },
    )

    for res in (dup_branch, dup_ing, dup_sup):
        assert res.status_code == 409
        body = res.json()
        assert "code" in body and "message" in body
        assert "Traceback" not in res.text
        assert "psycopg" not in res.text
        assert "INSERT INTO" not in res.text


def test_supplier_with_unknown_ingredient_id_returns_404(
    api_client: TestClient,
    demo_headers: dict[str, str],
) -> None:
    res = api_client.post(
        "/api/suppliers",
        headers=demo_headers,
        json={
            "name": "CV Bahan Tidak Ada",
            "tier": "BACKUP",
            "ingredient_id": "BHM-TIDAK-ADA",
            "unit_price_idr": 50000,
            "moq_qty": 2,
            "lead_time_hours": 8,
        },
    )
    assert res.status_code == 404
    assert "code" in res.json() and "message" in res.json()


# ---------------------------------------------------------------------------
# AC-5: Proteksi Hapus RULE-11 (2A — Prioritas Status Aktif -> Riwayat)
# ---------------------------------------------------------------------------


def test_delete_branch_blocked_by_active_batch_hitl_transfer_and_history(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017

    # 1) Cabang dengan batch aktif (remaining_qty > 0)
    res_active = api_client.delete("/api/branches/CBG-A", headers=demo_headers)
    assert res_active.status_code == 409
    assert "batch" in res_active.json()["message"].lower()

    # 2) Cabang terikat PENDING_APPROVAL di hitl_queue
    b_hitl = _create_branch(api_client, demo_headers, code="CBG-HITL", name="Cabang HITL")
    isolated_db_session.add(
        HitlQueue(
            draft_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            status="PENDING_APPROVAL",
            snapshot_timestamp=now,
            target_branch_id=b_hitl["id"],
            ingredient_id="BHM-SALMON",
            net_deficit_qty=Decimal("5.00"),
        )
    )
    isolated_db_session.commit()

    res_hitl = api_client.delete(f"/api/branches/{b_hitl['id']}", headers=demo_headers)
    assert res_hitl.status_code == 409
    assert "PENDING_APPROVAL" in res_hitl.json()["message"]

    # 3) Cabang terikat tiket IN_TRANSIT (batch pengunci habis 0.00 agar prioritas IN_TRANSIT teruji)
    b_transit = _create_branch(api_client, demo_headers, code="CBG-TR", name="Cabang Transit")
    empty_batch = Batch(
        batch_id="BATCH-TR-ZERO-01",
        branch_id=b_transit["id"],
        ingredient_id="BHM-SALMON",
        remaining_qty=Decimal("0.00"),
        received_at=now - timedelta(hours=10),
        expires_at=now + timedelta(hours=38),
    )
    isolated_db_session.add(empty_batch)
    isolated_db_session.flush()
    isolated_db_session.add(
        TransferTicket(
            ticket_id=uuid.uuid4(),
            source_branch_id=b_transit["id"],
            target_branch_id="CBG-A",
            locked_batch_id=empty_batch.batch_id,
            ingredient_id="BHM-SALMON",
            qty=Decimal("2.00"),
            status="IN_TRANSIT",
        )
    )
    isolated_db_session.commit()

    res_transit = api_client.delete(f"/api/branches/{b_transit['id']}", headers=demo_headers)
    assert res_transit.status_code == 409
    assert "IN_TRANSIT" in res_transit.json()["message"]

    # 4) Cabang hanya memiliki riwayat SalesLog lama -> tetap 409 (bukan 500)
    b_hist = _create_branch(api_client, demo_headers, code="CBG-HIST", name="Cabang Hist")
    isolated_db_session.add(
        SalesLog(
            id=uuid.uuid4(),
            branch_id=b_hist["id"],
            ingredient_id="BHM-SALMON",
            qty_used=Decimal("1.00"),
            note="Riwayat lama",
        )
    )
    isolated_db_session.commit()

    res_hist = api_client.delete(f"/api/branches/{b_hist['id']}", headers=demo_headers)
    assert res_hist.status_code == 409
    assert "Traceback" not in res_hist.text


def test_delete_ingredient_blocked_by_active_batch_hitl_transfer_supplier_and_history(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017

    # 1) Bahan dengan batch aktif
    res_active = api_client.delete("/api/ingredients/BHM-SALMON", headers=demo_headers)
    assert res_active.status_code == 409
    assert "batch" in res_active.json()["message"].lower()

    # 2) Bahan terikat PENDING_APPROVAL
    ing_hitl = _create_ingredient(api_client, demo_headers, sku="BHM-HTL", name="Bahan HITL")
    isolated_db_session.add(
        HitlQueue(
            draft_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            status="PENDING_APPROVAL",
            snapshot_timestamp=now,
            target_branch_id="CBG-A",
            ingredient_id=ing_hitl["id"],
            net_deficit_qty=Decimal("3.00"),
        )
    )
    isolated_db_session.commit()
    res_hitl = api_client.delete(f"/api/ingredients/{ing_hitl['id']}", headers=demo_headers)
    assert res_hitl.status_code == 409
    assert "PENDING_APPROVAL" in res_hitl.json()["message"]

    # 3) Bahan terikat IN_TRANSIT
    ing_tr = _create_ingredient(api_client, demo_headers, sku="BHM-TRN", name="Bahan Transit")
    zero_batch = Batch(
        batch_id="BATCH-ING-TR-01",
        branch_id="CBG-B",
        ingredient_id=ing_tr["id"],
        remaining_qty=Decimal("0.00"),
        received_at=now - timedelta(hours=4),
        expires_at=now + timedelta(hours=44),
    )
    isolated_db_session.add(zero_batch)
    isolated_db_session.flush()
    isolated_db_session.add(
        TransferTicket(
            ticket_id=uuid.uuid4(),
            source_branch_id="CBG-B",
            target_branch_id="CBG-A",
            locked_batch_id=zero_batch.batch_id,
            ingredient_id=ing_tr["id"],
            qty=Decimal("1.50"),
            status="IN_TRANSIT",
        )
    )
    isolated_db_session.commit()
    res_tr = api_client.delete(f"/api/ingredients/{ing_tr['id']}", headers=demo_headers)
    assert res_tr.status_code == 409
    assert "IN_TRANSIT" in res_tr.json()["message"]

    # 4) Bahan direferensikan oleh Supplier
    ing_sup = _create_ingredient(api_client, demo_headers, sku="BHM-SUP", name="Bahan Pemasok")
    _create_supplier(
        api_client,
        demo_headers,
        name="CV Khusus Bahan Pemasok",
        ingredient_id=ing_sup["id"],
    )
    res_sup = api_client.delete(f"/api/ingredients/{ing_sup['id']}", headers=demo_headers)
    assert res_sup.status_code == 409

    # 5) Bahan hanya punya riwayat SalesLog
    ing_hist = _create_ingredient(api_client, demo_headers, sku="BHM-HST", name="Bahan Hist")
    isolated_db_session.add(
        SalesLog(
            id=uuid.uuid4(),
            branch_id="CBG-A",
            ingredient_id=ing_hist["id"],
            qty_used=Decimal("1.00"),
        )
    )
    isolated_db_session.commit()
    res_hist = api_client.delete(f"/api/ingredients/{ing_hist['id']}", headers=demo_headers)
    assert res_hist.status_code == 409


def test_delete_supplier_blocked_by_hitl_pending_and_purchase_order(
    api_client: TestClient,
    demo_headers: dict[str, str],
    isolated_db_session: Session,
) -> None:
    now = datetime.now(timezone.utc)  # noqa: UP017

    # 1) Pemasok terikat PENDING_APPROVAL
    sup_hitl = _create_supplier(api_client, demo_headers, name="CV Pemasok HITL")
    isolated_db_session.add(
        HitlQueue(
            draft_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            status="PENDING_APPROVAL",
            snapshot_timestamp=now,
            target_branch_id="CBG-A",
            ingredient_id="BHM-SALMON",
            net_deficit_qty=Decimal("4.00"),
            proposed_supplier_id=sup_hitl["id"],
        )
    )
    isolated_db_session.commit()
    res_hitl = api_client.delete(f"/api/suppliers/{sup_hitl['id']}", headers=demo_headers)
    assert res_hitl.status_code == 409
    assert "PENDING_APPROVAL" in res_hitl.json()["message"]

    # 2) Pemasok terikat riwayat PurchaseOrder
    sup_po = _create_supplier(api_client, demo_headers, name="CV Pemasok PO")
    isolated_db_session.add(
        PurchaseOrder(
            po_id=uuid.uuid4(),
            supplier_id=sup_po["id"],
            target_branch_id="CBG-A",
            ingredient_id="BHM-SALMON",
            qty=Decimal("10.00"),
            total_cost_idr=Decimal("1850000.00"),
            idempotency_key=uuid.uuid4(),
        )
    )
    isolated_db_session.commit()
    res_po = api_client.delete(f"/api/suppliers/{sup_po['id']}", headers=demo_headers)
    assert res_po.status_code == 409
    assert "po" in res_po.json()["message"].lower() or "purchase order" in res_po.json()["message"].lower()

    # Pastikan data seeder inti tetap utuh di session
    assert isolated_db_session.scalar(select(Branch).where(Branch.id == "CBG-A")) is not None
    assert isolated_db_session.scalar(select(Supplier).where(Supplier.id == "SUP-PRIMARY")) is not None
