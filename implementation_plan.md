# [TECH SPEC] [FEAT] Issue #21: Backend API Logistik Transfer FEFO (IN_TRANSIT -> RECEIVED), Daftar PO, & Jejak Audit (E2-S4a)
- **Target GitHub Issue:** #21
- **Branch Terkait:** `feature/issue-21-e2-s4a-logistics-audit-api`
- **Traceability (`PRD.md`):** `[Covers: FR-02, FR-11, FR-12, RULE-02, RULE-12]` *(berelasi dengan `UJ-3`)*
- **Arsip Permanen:** `docs/specs/issue-21-feat-e2-s4a-logistics-audit-api.md`
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 4 temuan CS50 Pedagogy Review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Menyediakan **4 endpoint REST API Backend** untuk halaman **Logistik Dapur (`/logistics`)** dan **Jejak Audit (`/audit-logs`)** (`E2-S4a`, Fase 1 dari `E2-S4`), sehingga mode *read-only preview*, filter cabang/peran, serta konfirmasi penerimaan transfer internal oleh Kepala Dapur (`IN_TRANSIT → RECEIVED`) berjalan atomik dan siap disambungkan oleh Frontend pada Fase 2 (`E2-S4b`):
1. **`GET /api/logistics/transfers`** *(publik `200`, filter opsional `?target_branch_id=&status=`)* — daftar tiket transfer FEFO terurut `IN_TRANSIT` teratas lalu terbaru, diperkaya nama cabang pengirim/penerima, nama/satuan bahan, dan `expires_at` + `hours_to_expiry` + `expiry_badge` dari *batch* donor.
2. **`POST /api/logistics/transfers/{ticket_id}/confirm`** *(wajib `X-Demo-Session`, body opsional `{"branch_id": "..."}`)* — transisi atomik `IN_TRANSIT → RECEIVED` + pembuatan 1 baris `Batch` baru di cabang penerima dengan `expires_at` identik donor + pencatatan 1 `AuditLog` (`actor_role="KITCHEN_HEAD"`).
3. **`GET /api/logistics/purchase-orders`** *(publik `200`, filter opsional `?target_branch_id=`)* — daftar Purchase Order terurut terbaru (`created_at DESC`) lengkap dengan nama pemasok, nama cabang tujuan, dan nama/satuan bahan.
4. **`GET /api/audit-logs`** *(publik `200`, filter opsional `?actor_role=&event_type=&limit=100`)* — riwayat kronologis permanen (*append-only*, `created_at DESC`).

- **Fakta Audit Fisik (🟢 Verified):**
  - **Live PostgreSQL Neon (via MCP `postgres`) & ORM ([`backend/app/models.py`](../../backend/app/models.py)):**
    - `batches.batch_id` bertipe **`varchar(64)` PK** dengan indeks `ix_batches_fefo(branch_id, ingredient_id, expires_at)` dan check constraint **`ck_batches_expiry_after_received (expires_at > received_at)`**.
    - `transfer_tickets` memiliki `ticket_id (UUID PK)`, `source_branch_id`, `target_branch_id`, `locked_batch_id`, `ingredient_id`, `qty (Numeric 10,2 > 0)`, `status ('IN_TRANSIT' | 'RECEIVED')`, `created_at`, `received_at (nullable)`.
    - `purchase_orders` dan `audit_logs` (`actor_role IN ('MANAGER', 'KITCHEN_HEAD', 'AI_AGENT', 'SYSTEM')`) identik 100% dengan ORM. **0 migrasi Alembic baru diperlukan.**
  - **Pola Modul Saudara & Utilitas Eksisting:**
    - [`backend/app/services/hitl_service.py`](../../backend/app/services/hitl_service.py) (L67–L158): pola *batch lookup* `_enrich_drafts()` (maks 3 kueri `IN (...)`, 0 N+1), Conditional Atomic `UPDATE`, dan urutan catch `ApiError` → `IntegrityError` → `SQLAlchemyError` (`503 DATABASE_UNAVAILABLE`).
    - [`backend/app/services/inventory_service.py`](../../backend/app/services/inventory_service.py) (L29–L54): helper siap pakai `TWO_DECIMAL_PLACES`, `ensure_utc()`, `compute_hours_to_expiry()`, dan `classify_expiry_badge()`.
    - [`backend/app/schemas.py`](../../backend/app/schemas.py) (L56–L62): pola `_empty_str_to_none` (`OptionalHitlStatus`) untuk normalisasi query filter kosong.
    - [`backend/app/dependencies.py`](../../backend/app/dependencies.py) (L19–L49): `ApiError` dan `require_demo_session` (`401 DEMO_SESSION_REQUIRED`).
    - [`backend/app/main.py`](../../backend/app/main.py) (L350–L357): saat ini mendaftarkan `master_data`, `inventory`, `mock_suppliers`, dan `hitl` (`docs/api/openapi.json` memiliki 24 paths, 31 schemas).
  - **Lingkungan Runtime:** Tetap gunakan `datetime.now(timezone.utc)  # noqa: UP017` agar kompatibel lintas Python 3.10–3.12.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/design-review #21`)
1. **Isu 1 — Format `batch_id` Turunan & Atomisitas Konfirmasi (`Opsi 1`):**
   - Format deterministik aman `varchar(64)`: **`TRF-{target_branch_id[:MAX_TRANSFER_BRANCH_PREFIX_LEN]}-{ticket_id.hex[:8].upper()}`** dengan konstanta `MAX_TRANSFER_BRANCH_PREFIX_LEN = 36` (panjang maksimal `4 + 36 + 1 + 8 = 49 <= 64` karakter; aman untuk transfer berantai dan ID cabang kustom).
   - Validasi awal `ticket_id` (`404 TRANSFER_TICKET_NOT_FOUND`), `status != "IN_TRANSIT"` (`409 TRANSFER_ALREADY_RECEIVED`), `branch_id` opsional bila tidak cocok `ticket.target_branch_id` (`409 TRANSFER_BRANCH_MISMATCH`), dan `ensure_utc(donor_batch.expires_at) <= now` (`409 BATCH_ALREADY_EXPIRED` sebelum menyentuh tabel `batches`).
   - Mutasi atomik lewat **Conditional Atomic `UPDATE`** (`WHERE ticket_id = :id AND status = 'IN_TRANSIT'`, `execution_options(synchronize_session=False)`), lalu insert 1 `Batch` baru (`expires_at = donor_expires_at`) + 1 `AuditLog` (`KITCHEN_HEAD`) dalam **1 `db.commit()` atomik**.
2. **Isu 2 — *Server-Enriched Read Model* (`Opsi 1`):**
   - Memakai pola **Batch Lookup Dictionary (`IN (...)` maks 3 kueri ringan, 0 N+1)** seragam dengan `hitl_service._enrich_drafts()`: `_enrich_transfer_tickets()` (`Branch` gabungan `source+target`, `Ingredient`, `Batch`) dan `_enrich_purchase_orders()` (`Supplier`, `Branch`, `Ingredient`).
   - Urutan deterministik: `/transfers` (`IN_TRANSIT` teratas via `case((status == "IN_TRANSIT", 0), else_=1)`, lalu `created_at DESC, ticket_id DESC`); `/purchase-orders` (`created_at DESC, po_id DESC`); `/audit-logs` (`created_at DESC, id DESC`).
3. **Isu 3 — Kontrak Filter, Array Datar, & Body Opsional (`Opsi 1`):**
   - Ketiga endpoint `GET` terbuka publik (`RULE-02`) dan mengembalikan array JSON datar `list[...]`; `GET /api/audit-logs` menyertakan `?limit=100` opsional (`ge=1, le=500`).
   - Query filter enum memakai `_empty_str_to_none` (`OptionalTransferStatus`, `OptionalAuditActorRole`) sehingga string kosong dianggap tanpa filter dan nilai asing ditolak `422 VALIDATION_ERROR`.
   - `POST /api/logistics/transfers/{ticket_id}/confirm` menerima `payload: Annotated[TransferConfirmRequest | None, Body()] = None` sehingga tanpa body, `{}`, maupun `{"branch_id": "..."}` semua valid.
4. **Isu 4 — Respons Konfirmasi Kaya & `AuditLog` 9 Kunci (`Opsi 1`):**
   - Respons `POST .../confirm` memakai `TransferConfirmResponse` (`ticket: TransferTicketResponse`, `created_batch: InventoryBatchResponse`, `audit_log_id: uuid.UUID`, `message: str`).
   - `AuditLog` mencatat `event_type="TRANSFER_RECEIVED"`, `actor_role="KITCHEN_HEAD"`, `manual_override=False`, dan `metadata_json` 9 kunci JSON-safe (`ticket_id`, `source_branch_id`, `target_branch_id`, `locked_batch_id`, `created_batch_id`, `ingredient_id`, `qty`, `expires_at`, `received_at`).

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* & Kompromi)
- **Zero Dependensi & 0 Migrasi DB Baru:** Tidak menambah library di `backend/requirements.txt` maupun migrasi Alembic.
- **4 *Round-Trip* Kueri Ringan vs 1 SQL Multi-JOIN:** Pola *Batch Lookup* menjaga kode bebas `aliased(Branch)` dan mudah dipakai ulang baik saat `GET` list maupun pasca-`confirm`, dengan harga 3 kueri `IN (...)` kecil berbasis primary key.
- **Batas `?limit=` Maks `500` pada `GET /api/audit-logs`:** Menjaga muatan respons cepat saat demo; apabila pasca-lomba audit tumbuh ribuan baris tanpa reset, dapat ditambah `offset` tanpa *breaking change*.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Baru yang Dibuat (4 Berkas)
- `backend/app/services/logistics_service.py` — fungsi linear konkret untuk list transfer, list PO, list audit log, helper `_enrich_*()`, `build_received_batch_id()`, dan `confirm_transfer_ticket()`.
- `backend/app/routers/logistics.py` — *thin router* `/api/logistics` (`GET /transfers`, `GET /purchase-orders`, `POST /transfers/{ticket_id}/confirm`).
- `backend/app/routers/audit_logs.py` — *thin router* `/api/audit-logs` (`GET ""`).
- `backend/tests/test_logistics_and_audit_api.py` — rangkaian tes `pytest` mencakup `AC-1` s.d. `AC-4`, `401`, `404`, `409` (`TRANSFER_ALREADY_RECEIVED`, `TRANSFER_BRANCH_MISMATCH`, `BATCH_ALREADY_EXPIRED`), `422`, dan `503 DATABASE_UNAVAILABLE`.

### Berkas Eksisting yang Dimodifikasi (3 Berkas)
- `backend/app/schemas.py` — tambahkan enum filter opsional (`TransferTicketStatus`, `OptionalTransferStatus`, `AuditActorRole`, `OptionalAuditActorRole`) dan DTO (`TransferTicketResponse`, `TransferConfirmRequest`, `TransferConfirmResponse`, `PurchaseOrderListItem`, `AuditLogResponse`).
- `backend/app/main.py` — daftarkan `logistics.router` dan `audit_logs.router`.
- `docs/api/openapi.json` — diekspor ulang via `backend/.venv/bin/python scripts/export_openapi.py`.

### Scope OUT (Dilarang Disentuh pada Issue #21)
- Seluruh berkas di `frontend/` (`E2-S4b`, `E2-S3b`, `E2-S5b`).
- `backend/app/models.py`, `backend/migrations/*`, `backend/app/database.py`, `backend/app/demo_session.py`, `backend/tests/conftest.py`.
- Fitur `E2-S1` (`hitl_service.py` / `agent.py`), `E2-S2` (`execution_service.py`), `E2-S3a/E2-S5a`, dan `E3-S1`.

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita siapkan **formulir kontrak logistik & audit** dulu (`schemas.py`), bangun **mesin layanan dapur & audit** (`logistics_service.py`), pasangkan **loket REST API** (`routers/logistics.py`, `routers/audit_logs.py`, `main.py`), sinkronkan **buku menu OpenAPI** (`openapi.json`), lalu kunci semua skenario dengan **`pytest`**.

### Langkah 1 — Lapisan Skema Kontrak (`backend/app/schemas.py`)
1. Tambahkan tipe & validator filter opsional (menggunakan `_empty_str_to_none` yang sudah ada):
   - `TransferTicketStatus = Literal["IN_TRANSIT", "RECEIVED"]`
   - `OptionalTransferStatus = Annotated[TransferTicketStatus | None, BeforeValidator(_empty_str_to_none)]`
   - `AuditActorRole = Literal["MANAGER", "KITCHEN_HEAD", "AI_AGENT", "SYSTEM"]`
   - `OptionalAuditActorRole = Annotated[AuditActorRole | None, BeforeValidator(_empty_str_to_none)]`
2. Tambahkan DTO Logistik & Audit Log:
   - `TransferTicketResponse`: `ticket_id: uuid.UUID`, `source_branch_id: str`, `source_branch_name: str`, `target_branch_id: str`, `target_branch_name: str`, `locked_batch_id: str`, `ingredient_id: str`, `ingredient_name: str`, `ingredient_unit: str`, `qty: DecimalNumber`, `status: TransferTicketStatus`, `expires_at: datetime | None = None`, `hours_to_expiry: float | None = None`, `expiry_badge: StockHealthBadge | None = None`, `created_at: datetime`, `received_at: datetime | None = None`.
   - `TransferConfirmRequest` (`ConfigDict(str_strip_whitespace=True)`): `branch_id: str | None = Field(default=None, max_length=64)` dengan `@field_validator("branch_id", mode="before")` memakai `_empty_str_to_none`.
   - `TransferConfirmResponse`: `ticket: TransferTicketResponse`, `created_batch: InventoryBatchResponse`, `audit_log_id: uuid.UUID`, `message: str`.
   - `PurchaseOrderListItem`: `po_id: uuid.UUID`, `supplier_id: str`, `supplier_name: str`, `target_branch_id: str`, `target_branch_name: str`, `ingredient_id: str`, `ingredient_name: str`, `ingredient_unit: str`, `qty: DecimalNumber`, `total_cost_idr: DecimalNumber`, `idempotency_key: uuid.UUID`, `duplicate_prevented: bool`, `status: str`, `created_at: datetime`.
   - `AuditLogResponse`: `id: uuid.UUID`, `event_type: str`, `actor_role: AuditActorRole`, `summary: str`, `snapshot_timestamp: datetime | None = None`, `idempotency_key: uuid.UUID | None = None`, `manual_override: bool`, `reject_reason: str | None = None`, `metadata_json: dict[str, Any] | None = None`, `created_at: datetime`.

### Langkah 2 — Lapisan Logika Bisnis Linear (`backend/app/services/logistics_service.py`)
Buat modul fungsi datar tanpa *Repository/Interface* berlapis, mengimpor konstanta/helper siap pakai dari `inventory_service.py` (`TWO_DECIMAL_PLACES`, `ensure_utc`, `compute_hours_to_expiry`, `classify_expiry_badge`) serta mengimpor langsung `TRANSFER_STATUS_IN_TRANSIT` dari `execution_service.py` (*Single Source of Truth*), disertai konstanta lokal bernama jelas (`TRANSFER_STATUS_RECEIVED = "RECEIVED"`, `TRANSFER_RECEIVED_EVENT_TYPE = "TRANSFER_RECEIVED"`, `KITCHEN_HEAD_ACTOR_ROLE = "KITCHEN_HEAD"`, `MAX_TRANSFER_BRANCH_PREFIX_LEN = 36`):
1. **Helper Normalisasi & ID Batch:**
   - `_clean_optional_filter(value: str | None) -> str | None`: kembalikan `value.strip()` bila non-kosong, selain itu `None`.
   - `_optional_utc(dt: datetime | None) -> datetime | None`: kembalikan `ensure_utc(dt) if dt is not None else None` (mencegah `AttributeError` pada kolom nullable `received_at`, `snapshot_timestamp`, dan `donor.expires_at`).
   - `build_received_batch_id(target_branch_id: str, ticket_id: uuid.UUID) -> str`: `f"TRF-{target_branch_id.strip()[:MAX_TRANSFER_BRANCH_PREFIX_LEN]}-{ticket_id.hex[:8].upper()}"`.
2. **Helper *Batch Lookup Enrichment* (0 N+1):**
   - `_enrich_transfer_tickets(db: Session, tickets: list[TransferTicket]) -> list[TransferTicketResponse]`:
     - Bila kosong → kembalikan `[]`.
     - Kumpulkan `branch_ids` (`source_branch_id` + `target_branch_id`), `ingredient_ids`, dan `batch_ids` (`locked_batch_id`), lalu muat dalam maksimal 3 kueri `IN (...)`.
     - Hitung `now = datetime.now(timezone.utc)  # noqa: UP017`, `expires_at = _optional_utc(donor.expires_at if donor is not None else None)`, `hours_to_expiry = compute_hours_to_expiry(expires_at, now)` (bila `expires_at is not None`), dan `expiry_badge = classify_expiry_badge(hours_to_expiry)` (bila `hours_to_expiry is not None`). Normalisasi `created_at` dengan `ensure_utc()` dan `received_at` dengan `_optional_utc()`.
   - `_enrich_purchase_orders(db: Session, orders: list[PurchaseOrder]) -> list[PurchaseOrderListItem]`:
     - Bila kosong → kembalikan `[]`.
     - Kumpulkan `supplier_ids`, `branch_ids`, dan `ingredient_ids` dalam maksimal 3 kueri `IN (...)`, lalu rakit `PurchaseOrderListItem` dengan `ensure_utc(po.created_at)`.
3. **3 Fungsi Baca Publik (*Read-Only Preview*):**
   - `list_transfer_tickets(db: Session, target_branch_id: str | None = None, status_filter: TransferTicketStatus | None = None) -> list[TransferTicketResponse]`:
     - Urutkan `case((TransferTicket.status == TRANSFER_STATUS_IN_TRANSIT, 0), else_=1), TransferTicket.created_at.desc(), TransferTicket.ticket_id.desc()`.
     - Terapkan filter `target_branch_id` (setelah `_clean_optional_filter`) dan `status_filter`. Bungkus `try ... except SQLAlchemyError` → `503 DATABASE_UNAVAILABLE`.
   - `list_purchase_orders(db: Session, target_branch_id: str | None = None) -> list[PurchaseOrderListItem]`:
     - Urutkan `PurchaseOrder.created_at.desc(), PurchaseOrder.po_id.desc()`, filter opsional `target_branch_id`, tangkap `SQLAlchemyError` → `503 DATABASE_UNAVAILABLE`.
   - `list_audit_logs(db: Session, actor_role: AuditActorRole | None = None, event_type: str | None = None, limit: int = 100) -> list[AuditLogResponse]`:
     - Urutkan `AuditLog.created_at.desc(), AuditLog.id.desc()`, filter opsional `actor_role` & `event_type` (`_clean_optional_filter`), batasi `.limit(limit)`, normalisasi `created_at` via `ensure_utc()` dan `snapshot_timestamp` via `_optional_utc()`, tangkap `SQLAlchemyError` → `503 DATABASE_UNAVAILABLE`.
4. **Fungsi Mutasi Atomik `confirm_transfer_ticket(db: Session, ticket_id: uuid.UUID, branch_id: str | None = None) -> TransferConfirmResponse`:**
   - Bungkus seluruh blok dalam `try ... except ApiError: db.rollback(); raise ... except IntegrityError: db.rollback(); raise ... except SQLAlchemyError as exc: db.rollback(); raise ApiError(503, "DATABASE_UNAVAILABLE", ...) from exc`:
     1. Ambil `ticket = db.get(TransferTicket, ticket_id)`; jika `None` → lempar `ApiError(404, "TRANSFER_TICKET_NOT_FOUND", ...)`.
     2. Tangkap `current_status = ticket.status` sebelum mutasi; jika `current_status != TRANSFER_STATUS_IN_TRANSIT` → lempar `ApiError(409, "TRANSFER_ALREADY_RECEIVED", ..., detail={"ticket_id": str(ticket_id), "current_status": current_status})`.
     3. Normalisasi `requested_branch = _clean_optional_filter(branch_id)`; jika `requested_branch is not None and requested_branch != ticket.target_branch_id` → lempar `ApiError(409, "TRANSFER_BRANCH_MISMATCH", ..., detail={"ticket_id": str(ticket_id), "expected_branch_id": ticket.target_branch_id, "requested_branch_id": requested_branch})`.
     4. Ambil `donor_batch = db.get(Batch, ticket.locked_batch_id)`; jika `donor_batch is None` → lempar `ApiError(409, "DONOR_BATCH_NOT_FOUND", ...)`.
     5. Ambil `now = datetime.now(timezone.utc)  # noqa: UP017` dan `donor_expires_at = ensure_utc(donor_batch.expires_at)`. Jika `donor_expires_at <= now` → lempar `ApiError(409, "BATCH_ALREADY_EXPIRED", ..., detail={"ticket_id": str(ticket_id), "locked_batch_id": ticket.locked_batch_id, "expires_at": donor_expires_at.isoformat()})`.
     6. Jalankan Conditional Atomic `UPDATE`:
        `update(TransferTicket).where(TransferTicket.ticket_id == ticket_id, TransferTicket.status == TRANSFER_STATUS_IN_TRANSIT).values(status=TRANSFER_STATUS_RECEIVED, received_at=now).execution_options(synchronize_session=False)`.
        Jika `(update_res.rowcount or 0) != 1` → lempar `ApiError(409, "TRANSFER_ALREADY_RECEIVED", ...)`.
     7. Panggil `db.refresh(ticket)`.
     8. Buat `new_batch_id = build_received_batch_id(ticket.target_branch_id, ticket.ticket_id)` dan `received_qty = ticket.qty.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)`; sisipkan `Batch(batch_id=new_batch_id, branch_id=ticket.target_branch_id, ingredient_id=ticket.ingredient_id, remaining_qty=received_qty, received_at=now, expires_at=donor_expires_at)` + `db.flush()`.
     9. Enrich `enriched_ticket = _enrich_transfer_tickets(db, [ticket])[0]`, susun `created_batch_dto = InventoryBatchResponse(...)` dengan `hours_to_expiry` & `status_badge` aktual.
     10. Sisipkan 1 `AuditLog(event_type=TRANSFER_RECEIVED_EVENT_TYPE, actor_role=KITCHEN_HEAD_ACTOR_ROLE, summary=..., snapshot_timestamp=None, idempotency_key=None, manual_override=False, reject_reason=None, metadata_json={9 kunci JSON-safe})`, `db.flush()`, tangkap `audit_log_id = audit_log.id` sebelum commit.
     11. Jalankan **1 `db.commit()` atomik** lalu kembalikan `TransferConfirmResponse`.

### Langkah 3 — Lapisan Router FastAPI & Kontrak OpenAPI (`routers/logistics.py`, `routers/audit_logs.py`, `main.py`, `openapi.json`)
1. **`backend/app/routers/logistics.py`:** `APIRouter(prefix="/api/logistics", tags=["Logistics & Audit"])`
   - `GET /transfers` (`operation_id="listLogisticsTransfers"`, query `target_branch_id: Annotated[str | None, Query()] = None`, `status: Annotated[OptionalTransferStatus, Query()] = None`, responses `422`/`503`).
   - `GET /purchase-orders` (`operation_id="listLogisticsPurchaseOrders"`, query `target_branch_id: Annotated[str | None, Query()] = None`, responses `503`).
   - `POST /transfers/{ticket_id}/confirm` (`operation_id="confirmLogisticsTransfer"`, `dependencies=[Depends(require_demo_session)]`, body opsional `payload: Annotated[TransferConfirmRequest | None, Body()] = None`, responses `401`/`404`/`409`/`422`/`503`).
2. **`backend/app/routers/audit_logs.py`:** `APIRouter(prefix="/api/audit-logs", tags=["Logistics & Audit"])`
   - `GET ""` (`operation_id="listAuditLogs"`, query `actor_role: Annotated[OptionalAuditActorRole, Query()] = None`, `event_type: Annotated[str | None, Query()] = None`, `limit: Annotated[int, Query(ge=1, le=500)] = 100`, responses `422`/`503`).
3. **`backend/app/main.py`:** Impor dan daftarkan `app.include_router(logistics.router)` serta `app.include_router(audit_logs.router)`.
4. **Ekspor Kontrak OpenAPI:** Jalankan `backend/.venv/bin/python scripts/export_openapi.py` untuk memperbarui & memvalidasi `docs/api/openapi.json`.

### Langkah 4 — Lapisan Tes Backend (`backend/tests/test_logistics_and_audit_api.py`)
Tulis suite `pytest` terisolasi (`api_client`, `isolated_db_session`, `demo_headers`, `FailingRollbackSessionStub`) yang mencakup:
1. `test_get_logistics_and_audit_logs_public_read_only_and_ordering` (`AC-1`): akses tanpa `X-Demo-Session` → `200`; verifikasi urutan `IN_TRANSIT` di atas `RECEIVED` pada `/transfers`, `created_at DESC` pada `/purchase-orders` & `/audit-logs`, serta nama master & `expires_at` ter-enrich.
2. `test_logistics_and_audit_logs_filters_and_empty_query_normalization` (`AC-2`): filter `target_branch_id`, `status` (termasuk `?status=` kosong → semua, `?status=BAD` → `422`), `actor_role` (`?actor_role=` kosong → semua, `?actor_role=HACKER` → `422`), `event_type`, dan `limit`.
3. `test_confirm_transfer_in_transit_to_received_creates_fefo_batch_and_audit_log` (`AC-3`): uji konfirmasi tanpa body & dengan body `{"branch_id": "CBG-A"}`, tiket berubah `RECEIVED` + `received_at` terisi, `Batch` baru `TRF-CBG-A-...` muncul di `GET /api/batches?branch_id=CBG-A` dengan `expires_at` persis sama dengan donor, dan tepat 1 `AuditLog` (`TRANSFER_RECEIVED`, `actor_role="KITCHEN_HEAD"`, 9 kunci `metadata_json`).
4. `test_confirm_transfer_error_paths_401_404_and_409_guards` (`AC-4`): tanpa `X-Demo-Session` (`401`), `ticket_id` hilang (`404 TRANSFER_TICKET_NOT_FOUND`), `ticket_id` bukan UUID (`422`), konfirmasi ulang tiket `RECEIVED` (`409 TRANSFER_ALREADY_RECEIVED`, 0 batch baru & 0 audit tambahan), `branch_id` beda (`409 TRANSFER_BRANCH_MISMATCH`), dan `donor_batch.expires_at <= now` (`409 BATCH_ALREADY_EXPIRED`).
5. `test_logistics_and_audit_endpoints_sanitize_503_database_errors` (OWASP): `FailingRollbackSessionStub` pada seluruh 4 endpoint → `503 DATABASE_UNAVAILABLE` tanpa kebocoran kredensial (+ `rollback() == True` saat mutasi).

---

## 6. Matriks Verifikasi & Kriteria Kelayakan (*Four-Tier Quality Gate*)
- **Tier 1 (Lint & Static AST):** `backend/.venv/bin/ruff check backend` → 0 error, 0 warning.
- **Tier 2 (Automated Tests):** `backend/.venv/bin/python -m pytest backend/tests/test_logistics_and_audit_api.py backend/tests/test_downstream_execution_api.py backend/tests/test_hitl_and_reset_api.py backend/tests/test_inventory_pos_api.py backend/tests/test_master_data_api.py backend/tests/test_demo_and_branches.py backend/tests/test_health.py backend/tests/test_seed_idempotency.py backend/tests/test_tools_deterministic.py` → 100% lulus.
- **Tier 3 (Compile & OpenAPI Sanity):** `backend/.venv/bin/python -m compileall -q backend/app` (exit code 0) + `backend/.venv/bin/python scripts/export_openapi.py --validate` (`[OK]` memuat 4 operasi baru).
- **Tier 4 (Visual Regression):** **BYPASS** (*Pure Backend — Zero UI Footprint*).
