# [TECH SPEC] [INFRA] Issue #1: E1-S1a Bootstrap Backend FastAPI, PostgreSQL Neon (Alembic), & Idempotent Seeder
- **Target GitHub Issue:** #1
- **Branch Terkait:** `feature/issue-1-backend-db-foundation`
- **Traceability (`PRD.md`):** `[Covers: FR-03, RULE-11]`
- **Prasasti Epik:** `docs/epics/e1-s1-foundation.md` *(Fase 1 dari 2)*
- **Arsip Permanen:** `docs/specs/issue-01-infra-backend-db-foundation.md`

---

## 1. Tujuan & Pijakan Fakta Repositori
Membangun fondasi backend Python **FastAPI** yang terhubung aman ke **PostgreSQL Neon (`neondb`)** dengan **9 tabel inti** bermigrasi **Alembic**, *seeder* data sintetis idempoten, endpoint `GET /api/health`, dan *smoke test* `pytest` agar story `E1-S2`–`E1-S4` tidak lagi terblokir.

- **Fakta Audit Fisik (🟢 Verified):**
  - Neon `neondb` (PostgreSQL 18.7) saat ini berisi **`0 tabel`** pada schema `public`.
  - [`scripts/export_openapi.py`](scripts/export_openapi.py) mengharapkan entry point **`backend.app.main:app`** (`DEFAULT_APP_PATH`, baris 30).
  - [`.gitignore`](.gitignore) saat ini hanya berisi `.agents/mcp_config.json` (belum melindungi `.env`, `.venv/`, `__pycache__/`, `.pytest_cache/`).
  - Lingkungan Python lokal (`3.10.6`) belum memasang paket backend apa pun (`fastapi`, `sqlalchemy`, `alembic`, `psycopg`, `pydantic_settings`, `pytest`, `httpx`, `ruff` = semua belum terpasang).
  - Kontrak API baseline tersedia di [`docs/api/openapi.json`](docs/api/openapi.json) (`26 paths`, `33 operasi`, `32 schemas`).

---

## 2. Konsensus Arsitektur Terkunci (Dari `/design-review #1`)
1. **Strategi Database Uji (`pytest`):** Kombinasi ringan berbasis `TEST_DATABASE_URL` (branch Neon terpisah untuk tes integrasi DB/seeder, otomatis *skip* ramah bila env kosong) + FastAPI `dependency_overrides` untuk tes unit cepat `GET /api/health` (`200` & `503` aman).
2. **Normalisasi URL Neon (`psycopg` v3):** Helper `normalize_database_url(url: str) -> str` di `backend/app/config.py` mengubah `postgres://` dan `postgresql://` polos menjadi `postgresql+psycopg://` (membiarkan URL ber-driver eksplisit/SQLite tetap utuh), dan dipakai ulang oleh `backend/migrations/env.py`.
3. **Strategi Primary Key Hibrida:**
   - `String(64)` yang mudah dibaca manusia untuk `branches.id`, `ingredients.id`, `suppliers.id`, dan `batches.batch_id`.
   - `UUID` native PostgreSQL untuk `sales_logs.id`, `hitl_queue.draft_id`, `transfer_tickets.ticket_id`, `purchase_orders.po_id`, dan `audit_logs.id`.
4. **Relasi `suppliers` ↔ `ingredients`:** Tetap **9 tabel inti** selaras `openapi.json`; `suppliers.ingredient_id` bersifat nullable FK `ON DELETE RESTRICT` (`NULL` = melayani seluruh katalog bahan dengan `price_multiplier`). Fungsi `seed_baseline(session)` dibuat modular agar siap dipanggil ulang oleh `POST /api/demo/reset` di `E1-S4`.

---

## 3. Rancangan Skema 9 Tabel Inti (`backend/app/models.py` ↔ `0001_initial_core_tables.py`)
> Seluruh kolom selaras dengan schema komponen di [`docs/api/openapi.json`](docs/api/openapi.json). Nominal uang & kuantitas memakai `Numeric` (bukan `Float`) demi presisi desimal.

1. **`branches`** — `id` (`VARCHAR(64)` PK), `code` (`VARCHAR(32)` UNIQUE NOT NULL), `name` (`VARCHAR(120)` NOT NULL), `location` (`VARCHAR(160)` NOT NULL), `transfer_cost_base_idr` (`NUMERIC(12,2)` NOT NULL DEFAULT 25000, CHECK `>= 0`), `created_at` (`TIMESTAMPTZ` server default).
2. **`ingredients`** — `id` (`VARCHAR(64)` PK), `sku` (`VARCHAR(32)` UNIQUE NOT NULL), `name` (`VARCHAR(120)` NOT NULL), `unit` (`VARCHAR(24)` NOT NULL), `default_shelf_life_hours` (`INTEGER` NOT NULL, CHECK `12..240`), `safety_stock_qty` (`NUMERIC(10,2)` NOT NULL, CHECK `>= 0`), `unit_cost_idr` (`NUMERIC(12,2)` NOT NULL, CHECK `>= 0`), `created_at` (`TIMESTAMPTZ`).
3. **`suppliers`** — `id` (`VARCHAR(64)` PK), `name` (`VARCHAR(120)` UNIQUE NOT NULL), `tier` (`VARCHAR(24)` NOT NULL, CHECK `PRIMARY|BACKUP|EMERGENCY`), `ingredient_id` (`VARCHAR(64)` NULL FK → `ingredients.id` `RESTRICT`), `unit_price_idr` (`NUMERIC(12,2)` NOT NULL, CHECK `>= 0`), `price_multiplier` (`NUMERIC(5,2)` NOT NULL DEFAULT `1.00`, CHECK `> 0`), `moq_qty` (`NUMERIC(10,2)` NOT NULL DEFAULT `0`, CHECK `>= 0`), `lead_time_hours` (`INTEGER` NOT NULL, CHECK `>= 1`), `is_mock_api` (`BOOLEAN` NOT NULL DEFAULT `true`), `created_at` (`TIMESTAMPTZ`).
4. **`batches`** — `batch_id` (`VARCHAR(64)` PK), `branch_id` (`VARCHAR(64)` NOT NULL FK → `branches.id` `RESTRICT`), `ingredient_id` (`VARCHAR(64)` NOT NULL FK → `ingredients.id` `RESTRICT`), `remaining_qty` (`NUMERIC(10,2)` NOT NULL, CHECK `>= 0`), `received_at` (`TIMESTAMPTZ` NOT NULL), `expires_at` (`TIMESTAMPTZ` NOT NULL), CHECK `expires_at > received_at`, index `ix_batches_fefo` pada `(branch_id, ingredient_id, expires_at)`.
5. **`sales_logs`** — `id` (`UUID` PK), `branch_id` (`VARCHAR(64)` NOT NULL FK → `branches.id` `RESTRICT`), `ingredient_id` (`VARCHAR(64)` NOT NULL FK → `ingredients.id` `RESTRICT`), `qty_used` (`NUMERIC(10,2)` NOT NULL, CHECK `> 0`), `note` (`TEXT` NULL), `recorded_at` (`TIMESTAMPTZ` NOT NULL server default).
6. **`hitl_queue`** — `draft_id` (`UUID` PK), `run_id` (`UUID` NOT NULL), `status` (`VARCHAR(32)` NOT NULL, CHECK `PENDING_APPROVAL|APPROVED|MANUAL_OVERRIDE|REJECTED|STALE_REPLAN_REQUIRED`), `snapshot_timestamp` (`TIMESTAMPTZ` NOT NULL), `target_branch_id` (`VARCHAR(64)` NOT NULL FK → `branches.id` `RESTRICT`), `source_branch_id` (`VARCHAR(64)` NULL FK → `branches.id` `RESTRICT`), `locked_batch_id` (`VARCHAR(64)` NULL FK → `batches.batch_id` `RESTRICT`), `ingredient_id` (`VARCHAR(64)` NOT NULL FK → `ingredients.id` `RESTRICT`), `net_deficit_qty` (`NUMERIC(10,2)` NOT NULL, CHECK `>= 0`), `proposed_transfer_qty` (`NUMERIC(10,2)` NOT NULL DEFAULT `0`, CHECK `>= 0`), `estimated_transfer_cost_idr` (`NUMERIC(12,2)` NOT NULL DEFAULT `0`, CHECK `>= 0`), `saved_waste_value_idr` (`NUMERIC(12,2)` NOT NULL DEFAULT `0`, CHECK `>= 0`), `proposed_supplier_id` (`VARCHAR(64)` NULL FK → `suppliers.id` `RESTRICT`), `proposed_po_qty` (`NUMERIC(10,2)` NOT NULL DEFAULT `0`, CHECK `>= 0`), `estimated_po_cost_idr` (`NUMERIC(12,2)` NOT NULL DEFAULT `0`, CHECK `>= 0`), `waste_risk_warning` (`BOOLEAN` NOT NULL DEFAULT `false`), `reject_count` (`INTEGER` NOT NULL DEFAULT `0`, CHECK `0..3`), `badges` (`JSONB` NOT NULL DEFAULT `'[]'`), `reasoning_summary` (`TEXT` NOT NULL DEFAULT `''`), `created_at` (`TIMESTAMPTZ` NOT NULL server default).
7. **`transfer_tickets`** — `ticket_id` (`UUID` PK), `source_branch_id` (`VARCHAR(64)` NOT NULL FK → `branches.id` `RESTRICT`), `target_branch_id` (`VARCHAR(64)` NOT NULL FK → `branches.id` `RESTRICT`), `locked_batch_id` (`VARCHAR(64)` NOT NULL FK → `batches.batch_id` `RESTRICT`), `ingredient_id` (`VARCHAR(64)` NOT NULL FK → `ingredients.id` `RESTRICT`), `qty` (`NUMERIC(10,2)` NOT NULL, CHECK `> 0`), `status` (`VARCHAR(24)` NOT NULL, CHECK `IN_TRANSIT|RECEIVED`), `created_at` (`TIMESTAMPTZ` NOT NULL server default), `received_at` (`TIMESTAMPTZ` NULL).
8. **`purchase_orders`** — `po_id` (`UUID` PK), `supplier_id` (`VARCHAR(64)` NOT NULL FK → `suppliers.id` `RESTRICT`), `target_branch_id` (`VARCHAR(64)` NOT NULL FK → `branches.id` `RESTRICT`), `ingredient_id` (`VARCHAR(64)` NOT NULL FK → `ingredients.id` `RESTRICT`), `qty` (`NUMERIC(10,2)` NOT NULL, CHECK `> 0`), `total_cost_idr` (`NUMERIC(12,2)` NOT NULL, CHECK `>= 0`), `idempotency_key` (`UUID` UNIQUE NOT NULL), `duplicate_prevented` (`BOOLEAN` NOT NULL DEFAULT `false`), `status` (`VARCHAR(40)` NOT NULL DEFAULT `'SENT_TO_MOCK_WEBHOOK'`), `created_at` (`TIMESTAMPTZ` NOT NULL server default).
9. **`audit_logs`** — `id` (`UUID` PK), `event_type` (`VARCHAR(64)` NOT NULL), `actor_role` (`VARCHAR(24)` NOT NULL, CHECK `MANAGER|KITCHEN_HEAD|AI_AGENT|SYSTEM`), `summary` (`TEXT` NOT NULL), `snapshot_timestamp` (`TIMESTAMPTZ` NULL), `idempotency_key` (`UUID` NULL), `manual_override` (`BOOLEAN` NOT NULL DEFAULT `false`), `reject_reason` (`TEXT` NULL), `metadata_json` (`JSONB` NULL — dipetakan ke field Pydantic `metadata` agar tidak bentrok dengan atribut bawaan `Base.metadata` milik SQLAlchemy), `created_at` (`TIMESTAMPTZ` NOT NULL server default).

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi
- `.gitignore` — tambahkan `.env`, `backend/.env`, `.venv/`, `backend/.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`.

### Berkas Baru yang Dibuat
- **Konfigurasi & Env:**
  - `backend/requirements.txt`
  - `backend/.env.example`
  - `backend/alembic.ini`
- **Migrasi Alembic:**
  - `backend/migrations/env.py`
  - `backend/migrations/script.py.mako`
  - `backend/migrations/versions/0001_initial_core_tables.py`
- **Aplikasi FastAPI (`backend/app/`):**
  - `backend/app/__init__.py`
  - `backend/app/config.py`
  - `backend/app/database.py`
  - `backend/app/models.py`
  - `backend/app/schemas.py`
  - `backend/app/seed.py`
  - `backend/app/main.py`
- **Automated Tests (`backend/tests/`):**
  - `backend/tests/__init__.py`
  - `backend/tests/test_health.py`
  - `backend/tests/test_seed_idempotency.py`

### Scope OUT (Dilarang Disentuh pada Issue #1)
- `frontend/` (dijadwalkan di `E1-S1b`).
- Orkestrasi Gemini Tool Calling, SSE, & validasi wajib `GEMINI_API_KEY` (dijadwalkan di `E1-S3`).
- Endpoint CRUD Master Data, HITL, Mock Webhook PO, & Audit Writer (dijadwalkan di `E1-S4`, `E2-S1`, `E2-S2`, `E2-S5`).

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita membangun **pondasi beton & pipa air** (`models`, `migrations`, `seed`) terlebih dahulu, baru memasang **keran pemeriksaan** (`GET /api/health`) dan **penguji otomatis** (`pytest`).

1. **Langkah 1 — Keamanan Repo & Dependensi (`backend/requirements.txt`, `backend/.env.example`, `.gitignore`):**
   - Perbarui `.gitignore` agar kredensial & folder virtual environment aman dari commit publik.
   - Tulis `backend/requirements.txt` (`fastapi`, `uvicorn[standard]`, `sqlalchemy>=2.0`, `alembic`, `psycopg[binary]`, `pydantic-settings`, `python-dotenv`, `pytest`, `httpx`, `ruff`).
   - Tulis `backend/.env.example` berisi placeholder `DATABASE_URL`, `TEST_DATABASE_URL`, `CORS_ORIGINS`, `APP_ENV`, dan catatan bahwa `GEMINI_API_KEY` baru diwajibkan di `E1-S3`.
2. **Langkah 2 — Konfigurasi & Koneksi DB (`config.py`, `database.py`):**
   - Buat `normalize_database_url(url: str) -> str` (helper linear ±6 baris) untuk mengubah prefix `postgres://` atau `postgresql://` polos menjadi `postgresql+psycopg://`.
   - Buat kelas `Settings` (`pydantic_settings.BaseSettings`) dengan default ramah untuk pengembangan lokal dan `cors_origins_list` property.
   - Buat `database.py` dengan `Base(DeclarativeBase)`, fungsi `get_engine()` yang menggunakan `pool_pre_ping=True`, `SessionLocal`, dan generator `get_db()` (lazy engine init agar import modul aman saat `DATABASE_URL` kosong di tes unit!).
3. **Langkah 3 — Model 9 Tabel Inti & Migrasi Alembic (`models.py`, `alembic.ini`, `migrations/`):**
   - Definisikan 9 model SQLAlchemy 2.0 menggunakan `Mapped` / `mapped_column`, `CheckConstraint`, `ForeignKey(..., ondelete="RESTRICT")`, dan index `ix_batches_fefo`.
   - Konfigurasi `backend/migrations/env.py` agar membaca `target_metadata = Base.metadata` dan URL ter-normalisasi dari `backend.app.config.settings`.
   - Tulis revisi `0001_initial_core_tables.py` dengan fungsi `upgrade()` (buat 9 tabel + index) dan `downgrade()` (hapus berurutan kebalikan FK).
4. **Langkah 4 — *Idempotent Synthetic Seeder* (`seed.py`):**
   - Definisikan data konstanta sintetis *baseline* yang jelas:
     - **3 Cabang:** `CBG-A` (Dapur Pusat Kemang), `CBG-B` (Cabang Senopati), `CBG-C` (Cabang Tebet).
     - **6 Bahan Baku Segar:** Fillet Salmon (`48 jam`), Dada Ayam Segar (`72 jam`), Susu UHT Barista/Fresh (`96 jam`), Tomat Cherry (`72 jam`), Selada Romaine (`48 jam`), Daging Sapi Slice (`120 jam`).
     - **3 Pemasok (*Mock API*, `ingredient_id=NULL`):** `SUP-PRIMARY` (`PRIMARY`, `price_multiplier=1.00`, `moq_qty=10`, `lead_time_hours=24`), `SUP-BACKUP` (`BACKUP`, `price_multiplier=1.18`, `moq_qty=5`, `lead_time_hours=12`), `SUP-EMERGENCY` (`EMERGENCY`, `price_multiplier=1.35`, `moq_qty=0`, `lead_time_hours=4`).
     - **Multi-`batch_id` FEFO:** Cabang A memiliki stok rendah untuk Salmon (`CRITICAL` / mendekati *safety stock*), Cabang B memiliki surplus *batch* Salmon yang kedaluwarsa ±30 jam lagi (siap memicu transfer anti-*waste* FEFO), Cabang C normal `SAFE`, lengkap dengan timestamp `received_at` & `expires_at` berbasis UTC agar konsisten lintas zona waktu.
     - **Log `sales_logs` awal:** memakai `uuid5` deterministik (agar *idempotent* saat `seed()` dipanggil berulang!).
   - Pisahkan `seed_baseline(session: Session) -> dict[str, int]` (cek keberadaan kunci unik sebelum `session.add`, tanpa *double commit* di dalam loop) + `main()` CLI (`python -m backend.app.seed`).
5. **Langkah 5 — Skema Respons & Entry Point FastAPI (`schemas.py`, `main.py`):**
   - `schemas.py`: model Pydantic `HealthResponse` (`status`, `database`).
   - `main.py`: instance `app = FastAPI(title="DerwiGo API", version="0.1.0")`, middleware `CORSMiddleware` memakai `settings.cors_origins_list`, dan route `GET /api/health` yang menjalankan `SELECT 1` — bila sukses kembalikan `200 {"status": "ok", "database": "connected"}`, bila terjadi `SQLAlchemyError` kembalikan `JSONResponse(status_code=503, content={"status": "degraded", "database": "unavailable"})` tanpa membocorkan detail koneksi/password.
6. **Langkah 6 — Pengujian Otomatis (`test_health.py`, `test_seed_idempotency.py`):**
   - `test_health.py`: gunakan `TestClient(app)` + `app.dependency_overrides[get_db]` untuk menguji (a) `200 OK` saat DB normal, (b) `503 degraded` tanpa kebocoran string rahasia saat DB melempar `OperationalError`, plus (c) unit test `normalize_database_url()` (`postgres://`, `postgresql://`, `postgresql+psycopg://`, `sqlite://`).
   - `test_seed_idempotency.py`: baca `TEST_DATABASE_URL` (gunakan `pytest.mark.skipif` dengan pesan jelas bila env belum diisi); jalankan `seed_baseline()` **2× berturut-turut**, pastikan hitungan baris `branches == 3`, `ingredients == 6`, `suppliers == 3`, jumlah `batches` & `sales_logs` identik pada eksekusi ke-1 dan ke-2, serta verifikasi `DELETE` pada branch yang masih punya `batches` ditolak oleh `ON DELETE RESTRICT` (`IntegrityError`).

---

## 6. Sisi Gelap & Biaya Laten (Trade-Off Dependensi)
- **`psycopg[binary]` v3:** Mempermudah instalasi di Windows/Linux tanpa perlu *compiler* C (`libpq`), namun ukuran *wheel* lebih besar beberapa MB dibanding paket source murni.
- **Lazy `get_engine()`:** Mencegah error import saat `DATABASE_URL` belum diset di mesin CI/unit test, dengan biaya kecil berupa 1 pengecekan inisialisasi saat request DB pertama masuk.
- **Alembic Config (~3 file tambahan):** Menambah sedikit *boilerplate* dibanding `create_all()`, namun melindungi data Neon tim agar tidak pernah perlu di-*drop* ketika skema bertambah kolom di `E1-S3`–`E3-S1`.
- **Ketergantungan `TEST_DATABASE_URL`:** Tes integrasi DB nyata membutuhkan koneksi internet & 1 branch Neon uji gratis; jika anggota tim belum menyetelnya, tes unit `/api/health` + normalisasi URL tetap berjalan hijau 100%.

---

## 7. Checklist Verifikasi & DoD
- [ ] `backend/.venv` aktif dan dependensi `backend/requirements.txt` terpasang.
- [ ] `alembic upgrade head` sukses di Neon `neondb` (9 tabel + index `ix_batches_fefo` terlihat lewat MCP `postgres`).
- [ ] `python -m backend.app.seed` dijalankan 2× berturut-turut menghasilkan jumlah baris tetap (3 cabang, 6 bahan, 3 pemasok, `batches` & `sales_logs` stabil).
- [ ] `pytest backend/tests` lulus hijau (`test_health.py` + `normalize_database_url` + `test_seed_idempotency.py` bila `TEST_DATABASE_URL` diisi).
- [ ] `ruff check backend/` bersih (0 error, 0 warning).
- [ ] `python scripts/export_openapi.py --validate` tetap hijau dan `from backend.app.main import app` berhasil tanpa error.
- [ ] Tidak ada `.env` atau kredensial asli di `git status` / `git diff`.
