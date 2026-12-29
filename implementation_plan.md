# [TECH SPEC] [FEAT] Issue #6: Backend API Inventaris FEFO, POS Manual, Katalog Mock Supplier, & CRUD Master Data (E2-S3a & E2-S5a)
- **Target GitHub Issue:** #6
- **Branch Terkait:** `feature/issue-6-be-inventory-master-data`
- **Traceability (`PRD.md`):** `[Covers: FR-03, FR-04, FR-14, FR-15, RULE-02, RULE-11]`
- **Prasasti Epik:** `docs/epics/e2-s3-s5-inventory-master-data.md` *(Fase 1 dari 3)*
- **Arsip Permanen:** `docs/specs/issue-06-feat-be-inventory-master-data.md`

---

## 1. Tujuan & Pijakan Fakta Repositori
Membangun lapisan Backend REST API FastAPI terpadu untuk kebutuhan halaman `/inventory` (Inventaris *Batch* FEFO, riwayat & input transaksi POS manual, katalog 3 pemasok *Mock API* dengan kalkulasi harga efektif) serta CRUD penuh Master Data (**Cabang**, **Bahan Baku**, & **Pemasok**) dengan proteksi hapus referensial (`RULE-11`) dan guard sesi demo (`RULE-02`), sehingga Frontend Fase 2 (`E2-S3b`) dan Fase 3 (`E2-S5b`) dapat langsung mengonsumsi kontrak `docs/api/openapi.json` secara paralel.

- **Fakta Audit Fisik (🟢 Verified):**
  - **Skema PostgreSQL Neon Riil (`MCP PostgreSQL`):** Seluruh **9 tabel inti** (`branches`, `ingredients`, `suppliers`, `batches`, `sales_logs`, `hitl_queue`, `transfer_tickets`, `purchase_orders`, `audit_logs`) beserta constraint `CHECK`, `UNIQUE` (`branches_code_key`, `ingredients_sku_key`, `suppliers_name_key`), dan seluruh FK `ON DELETE RESTRICT` sudah aktif di schema `public` — **0 migrasi Alembic baru diperlukan**.
  - **[`backend/app/models.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/app/models.py) (baris 1–398):** Sudah memuat kolom `Supplier.price_multiplier` (`Numeric(5, 2)`, default `1.00`, CHECK `> 0`), index FEFO `ix_batches_fefo` pada `(branch_id, ingredient_id, expires_at)`, dan constraint `default_shelf_life_hours BETWEEN 12 AND 240`.
  - **[`backend/app/main.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/app/main.py) (baris 1–56) & [`backend/app/schemas.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/app/schemas.py) (baris 1–10):** Baru mengekspos `GET /api/health` dan skema `HealthResponse`.
  - **[`backend/app/seed.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/app/seed.py) (baris 102–135):** 3 pemasok *baseline* (`SUP-PRIMARY`, `SUP-BACKUP`, `SUP-EMERGENCY`) bersifat lintas-bahan (`ingredient_id=None`, `unit_price_idr=0.00`) dengan `price_multiplier` masing-masing `1.00`, `1.18`, `1.35`, serta data awal 3 cabang (`CBG-A` defisit Salmon, `CBG-B` *batch* Selada kedaluwarsa ~24 jam, `CBG-C` aman).
  - **[`backend/tests/conftest.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/tests/conftest.py) (baris 1–89):** Sudah memiliki fixture `healthy_db_override`, `failing_db_override`, `test_database_url`, dan `db_session`; `backend/.venv` lokal telah terpasang penuh (`pytest 8.4.2`, `fastapi`, `sqlalchemy`, `ruff`) dengan `DATABASE_URL` dan `TEST_DATABASE_URL` aktif.
  - **Catatan Hygiene Git (🟢 Verified):** Repositori saat ini masih berada di branch `main` (belum ada branch `feature/issue-6-be-inventory-master-data`) dan terdapat folder untracked `backend/venv/` (sementara virtual environment aktif yang di-ignore adalah `backend/.venv/`). Pastikan isolasi branch sudah aktif sebelum `/tdd` atau `/execute`.

---

## 2. Konsensus Arsitektur & Kontrak Domain

```mermaid
flowchart LR
  Client["Client / Swagger / Frontend"] --> Router["Thin Routers\n(master_data, inventory, mock_suppliers)"]
  Router -->|"POST/PUT/DELETE"| Guard["require_demo_session\n(X-Demo-Session -> 401)"]
  Router --> Service["Linear Services\n(master_data_service, inventory_service)"]
  Service --> DB[("PostgreSQL Neon\n9 Tabel Inti + ix_batches_fefo")]
  Service -->|"ApiError 404/409"| Handler["Exception Handler (main.py)\nErrorResponse {code, message, detail}"]
```

1. **Pola Modul *Academic KISS* (Tanpa Repository/Interface Berlapis):**
   - **Thin Routers (`backend/app/routers/`):** Hanya menangani parsing HTTP, dependency `get_db` & `require_demo_session`, lalu memanggil fungsi service dan mengembalikan Pydantic schema.
   - **Linear Services (`backend/app/services/`):** Fungsi Python murni berbasis `Session` SQLAlchemy (tanpa abstraksi `Repository`/`Interface`/`Factory`) agar alur terbaca dari atas ke bawah dalam $\le 2$ menit dan langsung bisa dipanggil ulang oleh 5 *tool* Agen AI di `E1-S3`.
2. **Format Error Terpadu (`ApiError` → `ErrorResponse`):**
   - Kelas ringan `ApiError(Exception)` (`status_code`, `code`, `message`, `detail`) diletakkan di `backend/app/dependencies.py` dengan docstring modul yang jelas (mempertahankan kepatuhan ketat terhadap *Blast Radius* Issue #6 tanpa menambah berkas di luar daftar) dan ditangkap oleh `@app.exception_handler(ApiError)` di `backend/app/main.py` untuk selalu mengembalikan JSON `{code, message, detail}`.
   - Tambahkan pula handler `RequestValidationError` (`422`) dan fallback sanitasi `IntegrityError` (`409`) agar respons error konsisten dengan skema `ErrorResponse` di `docs/api/openapi.json` tanpa pernah membocorkan raw SQL, kredensial, atau *stack trace*.
3. **Presisi `Decimal` di Backend + JSON `number` untuk Kontrak OpenAPI/TS:**
   - Seluruh perhitungan uang/kuantitas (`effective_unit_price_idr`, pengurangan `remaining_qty`) menggunakan `Decimal` dengan pembulatan `ROUND_HALF_UP` ke `0.01`.
   - Pada **skema respons** Pydantic, gunakan tipe alias ringan `DecimalNumber = Annotated[Decimal, PlainSerializer(lambda v: float(v), return_type=float, when_used="json")]` sehingga Python menjaga akurasi `Decimal` namun JSON & `openapi.json` mengekspor `number` bersih untuk TypeScript Frontend. Untuk field opsional seperti `effective_unit_price_idr`, deklarasikan sebagai `DecimalNumber | None` (bukan `Annotated[Decimal | None, ...]`) agar nilai `None` tidak memicu error `float(None)`.
4. **Handoff Paralel Lintas-Story (`E1-S2` & `E1-S3`):**
   - `require_demo_session` di `backend/app/dependencies.py` memeriksa header `X-Demo-Session` tidak kosong/spasi (`401 DEMO_SESSION_REQUIRED`). Saat `E1-S2` selesai, cukup perbarui isi 1 fungsi ini untuk memverifikasi token terhadap store sesi resmi.
   - `POST /api/sales-logs` menerima `trigger_agent: bool = False` dan sementara mengembalikan `agent_run_id: None` hingga orkestrator `E1-S3` terpasang.

---

## 3. Spesifikasi Endpoint (16 Operasi HTTP pada 6 Resource Path)

| Method & Path | Guard | Query / Payload Utama | Status & Respons |
| :--- | :--- | :--- | :--- |
| `GET /api/branches` | Publik | — | `200` `list[BranchSummary]` (dengan `health_status`, `expiring_batch_count`, `critical_ingredient_count`) |
| `POST /api/branches` | `X-Demo-Session` | `BranchCreate` | `201` `BranchSummary` / `401`, `409` (duplikat `code`), `422` |
| `PUT /api/branches/{branch_id}` | `X-Demo-Session` | `BranchCreate` | `200` `BranchSummary` / `401`, `404`, `409`, `422` |
| `DELETE /api/branches/{branch_id}` | `X-Demo-Session` | — | `200` `MessageResponse` / `401`, `404`, `409` (`RULE-11`) |
| `GET /api/ingredients` | Publik | — | `200` `list[IngredientResponse]` |
| `POST /api/ingredients` | `X-Demo-Session` | `IngredientCreate` | `201` `IngredientResponse` / `401`, `409` (duplikat `sku`), `422` |
| `PUT /api/ingredients/{ingredient_id}` | `X-Demo-Session` | `IngredientCreate` | `200` `IngredientResponse` / `401`, `404`, `409`, `422` |
| `DELETE /api/ingredients/{ingredient_id}` | `X-Demo-Session` | — | `200` `MessageResponse` / `401`, `404`, `409` (`RULE-11`) |
| `GET /api/suppliers` | Publik | — | `200` `list[SupplierResponse]` |
| `POST /api/suppliers` | `X-Demo-Session` | `SupplierCreate` | `201` `SupplierResponse` / `401`, `404` (`ingredient_id` tak ada), `409` (duplikat `name`), `422` |
| `PUT /api/suppliers/{supplier_id}` | `X-Demo-Session` | `SupplierCreate` | `200` `SupplierResponse` / `401`, `404`, `409`, `422` |
| `DELETE /api/suppliers/{supplier_id}` | `X-Demo-Session` | — | `200` `MessageResponse` / `401`, `404`, `409` (`RULE-11`) |
| `GET /api/batches` | Publik | `?branch_id`, `?ingredient_id`, `?only_available=false` | `200` `list[InventoryBatchResponse]` terurut `expires_at ASC, batch_id ASC` |
| `GET /api/sales-logs` | Publik | `?branch_id`, `?ingredient_id` | `200` `list[SalesLogItem]` terurut `recorded_at DESC` |
| `POST /api/sales-logs` | `X-Demo-Session` | `SalesLogCreate` | `201` `SalesLogResponse` (`agent_run_id: null`) / `401`, `404`, `409` (stok kurang), `422` |
| `GET /api/mock-suppliers/catalog` | Publik | `?ingredient_id` | `200` `list[SupplierCatalogItem]` dengan `effective_unit_price_idr` / `404` jika `ingredient_id` tak ditemukan |

---

## 4. Aturan Kalkulasi & Invariant Deterministik

### 4.1 Ambang Status `InventoryBatch` & `BranchSummary`
- **Satu Sumber Konstanta & Helper** di `backend/app/services/inventory_service.py` (lalu diimpor ulang oleh `master_data_service.py` agar bebas duplikasi & *magic numbers*):
  - `CRITICAL_EXPIRY_HOURS = 12.0` *(selaras ambang kritis 12 jam pada `RULE-09`)*
  - `EXPIRING_SOON_HOURS = 24.0`
  - Helper tunggal `classify_expiry_badge(hours_to_expiry: float) -> StockHealthBadge`:
    - `hours_to_expiry <= 12.0` $\rightarrow$ `"CRITICAL"`
    - `12.0 < hours_to_expiry <= 24.0` $\rightarrow$ `"EXPIRING_SOON"`
    - `hours_to_expiry > 24.0` $\rightarrow$ `"SAFE"`
- **Ringkasan `BranchSummary` (bebas N+1 via 1 query agregasi, bebas jebakan *stockout* `0`):**
  - `expiring_batch_count`: jumlah *batch* **aktif (`remaining_qty > 0`)** cabang dengan `hours_to_expiry <= 24.0`.
  - `critical_ingredient_count`: jumlah bahan yang pernah tercatat punya *batch* di cabang tersebut (**termasuk yang sudah habis `remaining_qty == 0`**) dengan total `SUM(remaining_qty) < ingredient.safety_stock_qty` — sehingga ketika stok terjual habis sampai `0`, cabang tetap terbaca `CRITICAL` (bukan keliru berubah menjadi `SAFE`).
  - `health_status`: `"CRITICAL"` bila `critical_ingredient_count > 0` atau ada *batch* aktif (`remaining_qty > 0`) dengan `hours_to_expiry <= 12.0`; `"EXPIRING_SOON"` bila `expiring_batch_count > 0`; selain itu `"SAFE"`. *(Dengan data `seed.py`, hasilnya otomatis memetakan `CBG-A=CRITICAL`, `CBG-B=EXPIRING_SOON`, `CBG-C=SAFE`.)*

### 4.2 Pemotongan FEFO Atomik pada `POST /api/sales-logs` (`1A`)
1. Validasi eksistensi `branch_id` (`404 BRANCH_NOT_FOUND`) dan `ingredient_id` (`404 INGREDIENT_NOT_FOUND`).
2. Ambil seluruh *batch* cabang & bahan tersebut dengan `remaining_qty > 0`, terurut `expires_at ASC, batch_id ASC` (memanfaatkan index `ix_batches_fefo`).
3. Hitung `total_available = sum(b.remaining_qty)`. Jika `total_available < qty_used`: `db.rollback()` dan lempar `409 INSUFFICIENT_STOCK` dengan detail `{available_qty, requested_qty}` (nol mutasi parsial, nol baris `sales_logs`).
4. Potong *batch* satu per satu secara berurutan hingga `remaining_to_deduct == 0`, tambahkan baris `SalesLog`, lalu lakukan **1 kali `db.commit()`** (rollback bila gagal).

### 4.3 Kalkulasi Harga Efektif Katalog Pemasok (`GET /api/mock-suppliers/catalog`)
- Jika query `?ingredient_id` diberikan: validasi eksistensi bahan (`404 INGREDIENT_NOT_FOUND`), lalu filter pemasok `Supplier.ingredient_id IS NULL OR Supplier.ingredient_id == ingredient_id`.
- Rumus `effective_unit_price_idr` (`Decimal`, `ROUND_HALF_UP` `0.01`):
  - Jika `supplier.unit_price_idr > 0` $\rightarrow$ pakai `supplier.unit_price_idr`.
  - Else jika ada bahan target (`ingredient_id` query atau `supplier.ingredient_id`) $\rightarrow$ `ingredient.unit_cost_idr * supplier.price_multiplier`.
  - Else (dipanggil tanpa `?ingredient_id` untuk pemasok lintas-bahan `unit_price_idr == 0`) $\rightarrow$ `None`.
- Urutkan katalog berdasarkan harga efektif terendah (`effective_unit_price_idr ASC NULLS LAST, lead_time_hours ASC, id ASC`).

### 4.4 Generasi Slug ID Deterministik (Anti-Spoofing)
- Helper linear `generate_master_slug(db, model, prefix, raw_text)`:
  - Normalisasi teks ke huruf kapital, ganti karakter non-alfanumerik dengan `-`, pangkas `-` di ujung. Jika hasil alfanumeriknya kosong (mis. input simbol `"!!!"`), gunakan fallback `"ITEM"` atau tolak `422` pada field `code`/`sku` sesuai konteks agar slug tidak pernah menjadi `"CBG-"` kosong.
  - Tambahkan prefix `CBG-`/`BHM-`/`SUP-` jika belum diawali prefix tersebut, lalu potong ke batas `MAX_SLUG_LEN = 64` (sesuai `String(64)` di DB).
  - Bila ID sudah terpakai di DB, tambahkan akhiran `"-2"`, `"-3"`, dst. dengan memangkas dasar slug ke `64 - len(suffix)` agar hasil akhir **dijamin $\le 64$ karakter**.
- Kolom `id` dan `created_at` tidak pernah dibaca dari payload klien dan tidak pernah diubah saat `PUT`.

### 4.5 Matriks Proteksi Hapus `RULE-11` (`2A` — Prioritas Status Aktif → Riwayat)
Sebelum `db.delete()`, service memeriksa secara berurutan dan mengembalikan `409 INTEGRITY_CONFLICT` dengan alasan spesifik:
- **`Branch`:** (1) `batches` aktif `remaining_qty > 0` → (2) `hitl_queue` `PENDING_APPROVAL` (`target_branch_id` atau `source_branch_id`) → (3) `transfer_tickets` `IN_TRANSIT` (`source_branch_id` atau `target_branch_id`) → (4) riwayat lama (`batches` `0`, `sales_logs`, `purchase_orders`, `hitl_queue` historis, `transfer_tickets` `RECEIVED`).
- **`Ingredient`:** (1) `batches` aktif `remaining_qty > 0` → (2) `hitl_queue` `PENDING_APPROVAL` → (3) `transfer_tickets` `IN_TRANSIT` → (4) `suppliers.ingredient_id` → (5) riwayat lama (`batches` `0`, `sales_logs`, `purchase_orders`, `hitl_queue` historis, `transfer_tickets` `RECEIVED`).
- **`Supplier`:** (1) `hitl_queue` `PENDING_APPROVAL` (`proposed_supplier_id`) → (2) `purchase_orders` (`supplier_id`) → (3) `hitl_queue` historis (`proposed_supplier_id`).
- *Defense-in-depth:* tangkap `IntegrityError` di sekitar `db.commit()` sebagai jaring pengaman terakhir agar `500` mentah mustahil terjadi.

---

## 5. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi (Waspada Regresi)
- [`backend/app/schemas.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/app/schemas.py) — tambah skema Pydantic Master Data, Inventory Batch, POS Manual, Mock Supplier Catalog, `ErrorResponse`, dan `MessageResponse` (pertahankan `HealthResponse` tetap utuh).
- [`backend/app/main.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/app/main.py) — daftarkan exception handler `ApiError` & `RequestValidationError` serta `include_router` untuk 3 router baru (pertahankan `GET /api/health` & CORS tetap utuh).
- [`backend/tests/conftest.py`](file:///home/muhzakifp/Documents/Project/DerwiGo/backend/tests/conftest.py) — tambah fixture `isolated_db_session` (savepoint SQLAlchemy 2.0 `join_transaction_mode="create_savepoint"` + `seed_baseline`) & `api_client` (override `get_db`), tanpa mengubah fixture eksisting (`healthy_db_override`, `failing_db_override`, `db_session`).
- [`docs/api/openapi.json`](file:///home/muhzakifp/Documents/Project/DerwiGo/docs/api/openapi.json) — diekspor ulang otomatis via `python scripts/export_openapi.py` dan diverifikasi dengan `--validate`.

### Berkas Baru yang Dibuat
- **Guard & Domain Error:** `backend/app/dependencies.py`
- **Services (Fungsi Linear Konkret):**
  - `backend/app/services/__init__.py`
  - `backend/app/services/master_data_service.py`
  - `backend/app/services/inventory_service.py`
- **Routers (Thin HTTP Handlers):**
  - `backend/app/routers/__init__.py`
  - `backend/app/routers/master_data.py`
  - `backend/app/routers/inventory.py`
  - `backend/app/routers/mock_suppliers.py`
- **Automated Tests (T2):**
  - `backend/tests/test_master_data_api.py`
  - `backend/tests/test_inventory_pos_api.py`

### Scope OUT (Dilarang Disentuh pada Issue #6)
- `backend/migrations/` & `backend/app/models.py` (nol migrasi DB baru).
- `frontend/` (dijadwalkan pada Fase 2 `E2-S3b` dan Fase 3 `E2-S5b`).
- Orkestrasi Gemini 5 Tool / SSE (`E1-S3`), `/api/demo/activate` (`E1-S2`), serta Mock Webhook PO idempoten (`E2-S2`).

---

## 6. Rencana Implementasi *Bottom-Up*

> **Analogi alur:** Kita pasang dulu **gerbang tiket masuk & kontrak formulir** (`dependencies.py`, `schemas.py`), lalu bangun **mesin hitung dapur & penjaga arsip** (`services/`), sambungkan ke **loket pelayanan HTTP** (`routers/` & `main.py`), terakhir uji seluruh skenario dengan **pengawas otomatis** (`pytest` + ekspor `openapi.json`).

1. **Langkah 1 — Guard Sesi Demo & Domain Error (`backend/app/dependencies.py`):**
   - Definisikan `ApiError(status_code, code, message, detail=None)`.
   - Definisikan dependency `require_demo_session(x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None) -> str` yang menolak `401` (`DEMO_SESSION_REQUIRED`) jika header tidak dikirim atau hanya spasi.
2. **Langkah 2 — Kontrak Skema Pydantic (`backend/app/schemas.py`):**
   - Definisikan `DecimalNumber` (khusus field respons; opsional ditulis `DecimalNumber | None`), `StockHealthBadge`, `SupplierTier`, `ErrorResponse`, `MessageResponse`.
   - Definisikan `BranchCreate` (`transfer_cost_base_idr: Decimal = Decimal("25000.00")`), `BranchSummary`, `IngredientCreate`, `IngredientResponse`, `SupplierCreate` (`unit_price_idr: Decimal = Decimal("0.00")`, `price_multiplier: Decimal = Decimal("1.00")`, `moq_qty: Decimal = Decimal("0.00")`), `SupplierResponse`, `SupplierCatalogItem`, `InventoryBatchResponse`, `SalesLogCreate`, `SalesLogItem`, `SalesLogResponse`.
   - Terapkan validator strip non-kosong serta **`max_length` persis sesuai kolom DB** (`code`/`sku` $\le 32$, `unit` $\le 24$, `name` $\le 120$, `location` $\le 160$ — mencegah `DataError 500` PostgreSQL) dan batas angka sesuai constraint (`default_shelf_life_hours` `12..240`, `lead_time_hours >= 1`, `price_multiplier > 0`, `qty_used > 0`, harga/MOQ/safety stock `>= 0`).
3. **Langkah 3 — Service Layer Master Data (`backend/app/services/master_data_service.py`):**
   - Tulis helper linear: `generate_master_slug()` (aman terhadap simbol kosong & batas 64 karakter termasuk akhiran `-2`), `_build_branch_summary()` (mengimpor `CRITICAL_EXPIRY_HOURS`, `EXPIRING_SOON_HOURS` dari `inventory_service.py`; 1 query agregasi yang tetap menghitung bahan berstok `0` sebagai `CRITICAL`), serta 3 fungsi guard hapus `_ensure_branch_deletable()`, `_ensure_ingredient_deletable()`, `_ensure_supplier_deletable()` mengikuti urutan prioritas aktif → riwayat (`RULE-11`).
   - Tulis fungsi CRUD: `list_branches`, `create_branch`, `update_branch`, `delete_branch`, `list_ingredients`, `create_ingredient`, `update_ingredient`, `delete_ingredient`, `list_suppliers`, `create_supplier`, `update_supplier`, `delete_supplier`.
   - Pastikan validasi duplikat unik (`code`, `sku`, `name`) **mengecualikan baris dirinya sendiri (`Model.id != target_id`) saat `PUT`** agar *self-update* berhasil `200`, dan validasi FK `Supplier.ingredient_id` mengembalikan `409`/`404` bersih.
4. **Langkah 4 — Service Layer Inventaris FEFO, POS Manual, & Katalog Mock Supplier (`backend/app/services/inventory_service.py`):**
   - Tulis `list_batches(db, branch_id, ingredient_id, only_available)` dengan 1 query `JOIN` (`Batch` + `Branch` + `Ingredient`) terurut `expires_at ASC, batch_id ASC`, menghitung `hours_to_expiry` dan `status_badge`.
   - Tulis `list_sales_logs(db, branch_id, ingredient_id)` terurut `recorded_at DESC`.
   - Tulis `record_manual_sale(db, payload)` dengan pemotongan FEFO multi-*batch* dalam 1 transaksi atomik dan rollback penuh (`409 INSUFFICIENT_STOCK`) jika total stok `< qty_used`.
   - Tulis `get_mock_supplier_catalog(db, ingredient_id)` dengan kalkulasi `effective_unit_price_idr` (`Decimal`, `ROUND_HALF_UP`).
5. **Langkah 5 — Thin Routers & Registrasi (`backend/app/routers/` & `backend/app/main.py`):**
   - Buat `master_data.py` (`/api/branches`, `/api/ingredients`, `/api/suppliers`), `inventory.py` (`/api/batches`, `/api/sales-logs`), dan `mock_suppliers.py` (`/api/mock-suppliers/catalog`).
   - Pasang `dependencies=[Depends(require_demo_session)]` **hanya** pada `POST`, `PUT`, dan `DELETE`; biarkan semua `GET` terbuka publik (`RULE-02`).
   - Daftarkan exception handlers (`ApiError`, `RequestValidationError`) dan ke-3 router di `backend/app/main.py`.
   - Ekspor & validasi kontrak API: `backend/.venv/bin/python scripts/export_openapi.py` dan `backend/.venv/bin/python scripts/export_openapi.py --validate`.
6. **Langkah 6 — Fixture Isolasi & Suite Pengujian `pytest` (`T2`):**
   - Perbarui `backend/tests/conftest.py` dengan fixture `isolated_db_session` + `api_client` (sertakan komentar singkat "amplop uji": transaksi luar dibuka sebelum tes dan di-rollback otomatis saat teardown dengan `join_transaction_mode="create_savepoint"`, sehingga `db.commit()` di service hanya menyimpan ke *savepoint* sementara tanpa meninggalkan sampah di `TEST_DATABASE_URL`).
   - Tulis `backend/tests/test_master_data_api.py`:
     - `GET` publik (`200`) tanpa header `X-Demo-Session` + verifikasi `health_status` cabang *seeder* (termasuk kasus bahan habis `0` tetap `CRITICAL`).
     - Guard `401` pada seluruh `POST`/`PUT`/`DELETE` tanpa header atau header spasi saja.
     - CRUD penuh Cabang, Bahan Baku, & Pemasok (verifikasi slug `CBG-`/`BHM-`/`SUP-` dari server, *self-update* `PUT` dengan `code`/`sku`/`name` yang sama tetap `200`, immutability `id` & `created_at` saat `PUT`, dan hapus entitas baru `200`).
     - Validasi `422` (`default_shelf_life_hours` di luar `12..240`, `lead_time_hours < 1`, `tier` ilegal, `price_multiplier <= 0`, string kosong, dan teks melebihi `max_length` kolom DB).
     - Duplikat `409` (`code`, `sku`, `name`) & `404` untuk ID tak ada.
     - Proteksi hapus `RULE-11` (`409` dengan pesan spesifik): Cabang/Bahan dengan *batch* aktif (`remaining_qty > 0`), `PENDING_APPROVAL` di `hitl_queue`, `IN_TRANSIT` di `transfer_tickets`, *batch* habis `0` / riwayat `sales_logs`, Bahan yang dirujuk `suppliers`, serta Pemasok dengan `PENDING_APPROVAL` dan `purchase_orders`.
   - Tulis `backend/tests/test_inventory_pos_api.py`:
     - `GET /api/batches` terurut FEFO (`expires_at ASC`), filter `branch_id`/`ingredient_id`, verifikasi `hours_to_expiry` & `status_badge`.
     - `POST /api/sales-logs` guard `401`, validasi `qty_used <= 0` (`422`), `branch_id`/`ingredient_id` tak ditemukan (`404`).
     - Pemotongan FEFO multi-*batch* atomik (Batch 1 `2.00` + Batch 2 `5.00`, jual `3.50` → Batch 1 = `0.00`, Batch 2 = `3.50`, `SalesLog` tercipta, `agent_run_id` = `None`).
     - Tolak stok tidak cukup (`total 3.00`, jual `5.00` → `409 INSUFFICIENT_STOCK`, nol `SalesLog` tersimpan, seluruh `remaining_qty` utuh).
     - `GET /api/mock-suppliers/catalog?ingredient_id=BHM-SALMON` menghitung `effective_unit_price_idr` akurat (`185000.00`, `218300.00`, `249750.00`), pemasok custom dengan `unit_price_idr > 0` memakai harga eksplisitnya, serta `404` bila `ingredient_id` tidak valid.

---

## 7. Sisi Gelap & Biaya Laten (Trade-Off Arsitektur)
- **Peralihan `docs/api/openapi.json` dari Baseline ke Live Export:** Menjalankan `scripts/export_openapi.py` mengganti dokumen statis `E0-02` (26 paths) menjadi hanya endpoint yang benar-benar aktif di FastAPI (7 paths / 17 operasi). Ini mencegah kontrak "hantu" yang belum ada di server, namun rekan Frontend yang mengerjakan story di luar `/inventory` tetap dapat merujuk histori git `E0-02` atau menunggu PR story terkait di-merge.
- **Guard Sementara `X-Demo-Session`:** Pengecekan header non-kosong di `dependencies.py` membuka jalur kerja paralel tanpa memblokir `E1-S2`, tetapi validasi token terhadap sesi persisten baru aktif penuh setelah `E1-S2` memperbarui fungsi tunggal `require_demo_session`.
- **Savepoint Rollback di `conftest.py` (`TEST_DATABASE_URL`):** Isolasi transaksi menjaga database uji Neon tetap bersih tanpa *side effect* antar-tes, dengan biaya latensi jaringan kecil per tes karena tetap terhubung ke PostgreSQL Neon (lebih jujur dibanding mock SQLite yang tidak mendukung `JSONB`/`UUID` PostgreSQL secara native).
- **Transaksi Atomik Sederhana pada Pemotongan FEFO:** Sesuai profil `academic` (*ZPD Guard*), pemotongan FEFO memakai satu transaksi database linear yang langsung rollback saat stok kurang tanpa mekanisme antrean kunci rumit. Kode menjadi bersih dan mudah dijelaskan saat tanya jawab juri, dengan kompromi bahwa dua klik serentak pada milidetik yang sama bisa saling bersaing—risiko yang sangat kecil untuk skala demonstrasi lomba.

---

## 8. Checklist Verifikasi & DoD (Tier 1–3 — Pure Backend, Tier 4 Bypass)
- [ ] **Tier 1 (Linter):** `backend/.venv/bin/ruff check backend` lulus (0 error, 0 warning).
- [ ] **Tier 2 (Tests — Regresi + T2):** `backend/.venv/bin/python -m pytest backend/tests -v` lulus 100% (`test_health.py`, `test_seed_idempotency.py`, `test_master_data_api.py`, `test_inventory_pos_api.py`).
- [ ] **Tier 3 (Compile Sanity):** `backend/.venv/bin/python -m compileall backend` sukses (Exit Code 0).
- [ ] **Kontrak OpenAPI:** `backend/.venv/bin/python scripts/export_openapi.py` dan `--validate` sukses tanpa `$ref` rusak.
- [ ] **Hygiene & Keamanan:** Nol raw SQL/stack trace/kredensial pada error JSON; nol migrasi Alembic baru; nol perubahan di luar *Blast Radius*; berada di branch `feature/issue-6-be-inventory-master-data` (bukan `main`).
