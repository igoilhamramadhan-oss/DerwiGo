---
epic_name: "E2-S3 & E2-S5 Inventory, POS Manual, Supplier Catalog, & Master Data CRUD"
created_at: "2026-12-27"
status: "COMPLETED"
milestone: "Epik 2: Dapur Operasional, Ketahanan Eksekusi, & Logistik Cabang"
---

# EPIK: E2-S3 & E2-S5 — Inventaris Batch FEFO, POS Manual, Katalog Mock Supplier, & CRUD Master Data

## 1. Latar Belakang & Nilai Bisnis
Halaman `/inventory` menyatukan dua kebutuhan operasional utama Manajer Operasional dan Pengunjung/Juri (*read-only preview*):
1. **`E2-S3` (`FR-03`, `FR-04`, `FR-14`, `RULE-11`):** Memantau daftar *batch* bahan baku segar berurutan FEFO (`expires_at ASC`) per cabang, melihat riwayat transaksi POS sekaligus menyuntikkan penjualan POS manual, serta meninjau katalog 3 pemasok (*Mock API*).
2. **`E2-S5` (`FR-15`, `RULE-11`):** Mengelola data master **Cabang**, **Katalog Bahan Baku**, dan **Pemasok (*Mock API*)** secara penuh (Tambah, Edit, Hapus) dengan proteksi integritas agar penghapusan entitas yang masih terikat *batch* aktif, antrean `PENDING_APPROVAL`, tiket `IN_TRANSIT`, atau riwayat audit ditolak secara aman.

Agar pekerjaan Backend dan Frontend dapat berjalan paralel serta ukuran PR tetap atomik dan mudah di-review rekan tim (`P1`), `E2-S3` dan `E2-S5` dipecah (*Split-Story*) menjadi 3 fase: 1 tiket Backend API terpadu (`E2-S3a + E2-S5a`) diikuti 2 tiket Frontend UI (`E2-S3b` dan `E2-S5b`).

## 2. Konsensus Arsitektur & Invariant Inti
- **Struktur Modul Backend (Profil `academic`):** *Thin routers* di `backend/app/routers/` (`master_data.py`, `inventory.py`, `mock_suppliers.py`) + fungsi logika linear konkret di `backend/app/services/` (`master_data_service.py`, `inventory_service.py`) tanpa *Repository/Interface* berlapis, sehingga langsung siap dipakai ulang oleh 5 *tool* Agen AI pada `E1-S3`.
- **Nol Migrasi DB Baru:** Memanfaatkan 100% 9 tabel eksisting di `backend/app/models.py` (termasuk index FEFO `ix_batches_fefo`, `ON DELETE RESTRICT`, dan kolom `Supplier.price_multiplier`).
- **Kontrak Harga Katalog Pemasok:** `Supplier` menyertakan `price_multiplier` (default `1.00`, `> 0`), dan `GET /api/mock-suppliers/catalog?ingredient_id=...` menghitung `effective_unit_price_idr` di Backend (`Decimal`) sebagai *Single Source of Truth*. ID slug master baru (`CBG-...`, `BHM-...`, `SUP-...`) dibangkitkan deterministik di server.
- **Invariant Inti:**
  1. **FEFO & Stok Anti-Minus (`1A`):** `GET /api/batches` selalu terurut `expires_at ASC`; `POST /api/sales-logs` memotong `remaining_qty` secara FEFO dalam 1 transaksi atomik dan menolak `409 Conflict` bila total stok cabang `< qty_used` (*full rollback*, nol stok negatif).
  2. **Proteksi Hapus Integritas (`2A`, `RULE-11`):** `DELETE` Cabang/Bahan/Pemasok memeriksa keterikatan aktif (*batch* `remaining_qty > 0`, `PENDING_APPROVAL`, `IN_TRANSIT`) untuk pesan alasan bisnis spesifik, sekaligus tetap menolak `409 Conflict` jika masih memiliki referensi riwayat lama (*batch* habis `0`, log POS, PO, tiket selesai).
  3. **Batas *Read-Only Preview* vs Mutasi (`RULE-02`):** Seluruh `GET` terbuka publik (`200`), sedangkan seluruh `POST`/`PUT`/`DELETE` dilindungi dependency terpusat `backend/app/dependencies.py` (`require_demo_session` → `401` bila header `X-Demo-Session` kosong).

## 3. Master Checklist Pelaksanaan
- [x] **Fase 1 (`E2-S3a + E2-S5a`):** Backend API Inventaris FEFO, POS Manual, Katalog Mock Supplier, & CRUD Master Data + proteksi hapus `RULE-11` + `pytest` + ekspor `docs/api/openapi.json` (Target Modul: `backend/app/routers/`, `backend/app/services/`, `backend/app/dependencies.py`, `backend/app/schemas.py`, `backend/tests/`, `docs/api/openapi.json`) — Status: Selesai (Issue #6)
- [x] **Fase 2 (`E2-S3b`):** Frontend `/inventory` — tabel *batch* FEFO per cabang, riwayat transaksi POS + form simulasi penjualan manual, serta tabel katalog 3 pemasok *Mock API* (Target Modul: `frontend/src/`) — Status: Selesai (Issue #31)
- [x] **Fase 3 (`E2-S5b`):** Frontend CRUD Master Data di `/inventory` — form Tambah/Edit/Hapus Cabang, Bahan Baku, & Pemasok beserta dialog peringatan penolakan `409` (`RULE-11`) (Target Modul: `frontend/src/`) — Status: Selesai (Issue #35)

## 4. Log Perjalanan, Utang Teknis, & Keputusan Penting
- **2026-12-27 (`/feature-spec` Fase 1 — Issue #6):** Memecah `E2-S3` & `E2-S5` menjadi 3 fase (*Split-Story* BE/FE). Mengunci keputusan `1A` (POS manual potong FEFO atomik, tolak `409` jika stok kurang), `2A` (proteksi hapus ketat aktif + riwayat), struktur `routers/` + `services/` fungsi konkret, `effective_unit_price_idr` dihitung Backend, serta guard terpusat `require_demo_session`.
- **2026-12-29 (`/review` Fase 1 — Issue #6 PASS):** 16 operasi REST API lulus Tier 1–3 (`ruff` 0 error, `pytest` 32 lulus, `compileall` 0, `docs/api/openapi.json` valid 10 paths / 17 operasi / 16 schemas) serta CS50 3-Sumbu (termasuk batas presisi `Decimal` & handler global `IntegrityError`). Siap dilanjutkan oleh Fase 2 (`E2-S3b`) dan Fase 3 (`E2-S5b`) memakai kontrak `docs/api/openapi.json`.
- **2026-12-31 (`/feature-spec` Fase 2 — Issue #31):** Mengunci spesifikasi UI `E2-S3b` dengan 3 tab navigasi (`Batch FEFO` | `POS Manual & Riwayat` | `Katalog Pemasok`), filter cabang tersinkron URL (`?branch_id=...`), form POS manual tetap terlihat *disabled* saat *read-only*, serta penanganan `409 Conflict` tanpa mengosongkan input pengguna.
- **2026-12-31 (`/review` Fase 2 — Issue #31 PASS):** 3 tab `/inventory` (`BatchFefoTable`, `PosManualPanel`, `SupplierCatalogTable`) lulus penuh (`finish_lint` 0 blocker/0 high, `Vitest` 7/7 files & 43/43 tests lulus, `tsc && vite build` Exit Code 0). Siap dilanjutkan ke Fase 3 (`E2-S5b` — CRUD Master Data).
- **2026-12-31 (`/feature-spec` Fase 3 — Issue #35):** Mengunci spesifikasi UI `E2-S5b` sebagai tab ke-4 (`Master Data`) di `/inventory` dengan 3 sub-tab (`Cabang`, `Bahan Baku`, `Pemasok`), form inline Tambah/Edit, dialog konfirmasi Hapus, serta dialog peringatan konflik `409` (`RULE-11`).
- **2026-12-31 (`/review` Fase 3 — Issue #35 `PASS`):** Tab ke-4 `Master Data` di `/inventory` (`MasterDataPanel` — 3 sub-tab CRUD + dialog konfirmasi Hapus & dialog konflik `409` `RULE-11`) lulus penuh (`finish_lint.py` CLEAN 0/0/0, `Vitest` 9/9 files & 52/52 tests passed, `tsc && vite build` Exit Code 0). Seluruh fase `E2-S3 & E2-S5` tuntas (`status: COMPLETED`).
- **Catatan Handoff Lintas-Story (`E1-S2` & `E1-S3`):**
  - *Cutover `E1-S2` (`X-Demo-Session`):* Pada Issue #6, `require_demo_session` di `backend/app/dependencies.py` memvalidasi header `X-Demo-Session` non-kosong. Saat `E1-S2` (Issue #5) selesai membangun store sesi `/api/demo/activate`, cukup perbarui isi 1 fungsi `require_demo_session` untuk memverifikasi token terhadap store resmi tanpa mengubah router CRUD/POS.
  - *Hook `E1-S3` (`trigger_agent`):* `POST /api/sales-logs` menerima `trigger_agent: bool = False` dan sementara mengembalikan `agent_run_id: null` hingga orkestrator 5 tool Agen AI (`E1-S3`) siap disambungkan.
  - *Sinkronisasi Kontrak FE (`E2-S3b` & `E2-S5b`):* Setelah Issue #6 lulus `/review`, pastikan `docs/api/openapi.json` terbaru dijadikan acuan tipe TypeScript bagi Fase 2 dan Fase 3.
