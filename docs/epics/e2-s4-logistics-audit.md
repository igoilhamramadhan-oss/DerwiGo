---
epic_name: "E2-S4 Logistik Dapur (/logistics) & Jejak Audit (/audit-logs)"
created_at: "2026-12-30"
status: "COMPLETED"
milestone: "Epik 2: Dapur Operasional, Ketahanan Eksekusi, & Logistik Cabang"
---

# EPIK: E2-S4 — Logistik Dapur (`/logistics`) & Jejak Audit (`/audit-logs`)

## 1. Latar Belakang & Nilai Bisnis
Story `E2-S4` menutup siklus logistik cabang dan keterlacakan kepatuhan pada **DerwiGo** (`FR-02`, `FR-11`, `FR-12`, `RULE-02`, `RULE-12`, `UJ-3`). Setelah `E2-S2` (Issue #13) menerbitkan `TransferTicket` (`IN_TRANSIT`) dan `PurchaseOrder`, **Kepala Dapur Cabang** (via *Role Switcher*) dan **Manajer Operasional** membutuhkan antarmuka & API untuk memantau tiket transfer FEFO, meninjau daftar PO, mengonfirmasi penerimaan barang (`IN_TRANSIT` → `RECEIVED` dengan penambahan *batch* FEFO di cabang tujuan), serta mengaudit seluruh jejak keputusan agen dan manusia secara kronologis.

Agar PR tetap ramping untuk *Peer Review* (`P1`), kontrak `docs/api/openapi.json` terkunci lebih dahulu, serta logika transaksi stok backend (`pytest`) terpisah bersih dari uji visual UI Tier 4, `E2-S4` dipecah (*Split-Story*) menjadi 2 fase: **`E2-S4a` (Backend API Logistik & Audit Log)** dan **`E2-S4b` (Frontend `/logistics` & `/audit-logs`)**.

## 2. Konsensus Arsitektur & Invariant Inti
- **Keputusan Desain Terkunci (`E2-S4a` — Issue #21, Profil `academic`):**
  - **Format `batch_id` Turunan (`Opsi 1`):** `TRF-{target_branch_id[:36]}-{ticket_id.hex[:8].upper()}` ($\le 49$ karakter aman dalam `varchar(64)`), mewarisi persis `expires_at` dari *batch* donor, dan dijaga dengan `donor_batch.expires_at > now` (`409 BATCH_ALREADY_EXPIRED`) sebelum insert untuk melindungi constraint `ck_batches_expiry_after_received`.
  - **Atomisitas Konfirmasi (`Opsi 1`):** Conditional Atomic `UPDATE` (`WHERE ticket_id = :id AND status = 'IN_TRANSIT'`, `synchronize_session=False`) + pembuatan `Batch` baru + pencatatan 1 `AuditLog` (`event_type="TRANSFER_RECEIVED"`, `actor_role="KITCHEN_HEAD"`, 9 kunci JSON-safe di `metadata_json`) dalam **1 `db.commit()` atomik**; klik ganda ditolak `409 TRANSFER_ALREADY_RECEIVED`, salah cabang ditolak `409 TRANSFER_BRANCH_MISMATCH`.
  - ***Server-Enriched Read Model* (`Opsi 1`):** Pola *Batch Lookup Dictionary* (`IN (...)` maks 3 kueri, 0 N+1) untuk memperkaya nama cabang/bahan/pemasok serta `expires_at` donor, dengan urutan `IN_TRANSIT` teratas pada `GET /api/logistics/transfers` dan `created_at DESC` pada `GET /api/logistics/purchase-orders` & `GET /api/audit-logs`.
  - **Kontrak Filter & Respons (`Opsi 1`):** Ketiga endpoint `GET` terbuka publik (`RULE-02`) dan mengembalikan array datar `list[...]` (`?limit=100`, maks `500` di `/api/audit-logs`), normalisasi query kosong (`?status=`, `?actor_role=`), body opsional `{"branch_id": ...}` di `POST .../confirm`, dan respons kaya `TransferConfirmResponse` (`ticket`, `created_batch`, `audit_log_id`, `message`).
- **3 *Invariant* Absolut:**
  1. `GET /api/logistics/*` & `GET /api/audit-logs` terbuka publik (`200`), sedangkan `POST /api/logistics/transfers/{ticket_id}/confirm` wajib membawa `X-Demo-Session` aktif (`401 DEMO_SESSION_REQUIRED`).
  2. Konfirmasi tiket `IN_TRANSIT` hanya dapat sukses tepat 1 kali (`IN_TRANSIT → RECEIVED`), membuat 1 `Batch` baru ber-`expires_at` identik donor, dan mencatat 1 `AuditLog` `KITCHEN_HEAD` dalam 1 transaksi atomik; konfirmasi ulang selalu ditolak `409 TRANSFER_ALREADY_RECEIVED`.
  3. Tabel `audit_logs` tetap *append-only* (`RULE-12`, nol endpoint edit/hapus satuan).

## 3. Master Checklist Pelaksanaan
- [x] **Fase 1 (`E2-S4a`):** Backend API Logistik Transfer FEFO (`GET /api/logistics/transfers`, `POST /api/logistics/transfers/{ticket_id}/confirm`), Daftar PO (`GET /api/logistics/purchase-orders`), & Jejak Audit (`GET /api/audit-logs`) + `pytest` & ekspor `docs/api/openapi.json` (Target Modul: `backend/app/schemas.py`, `backend/app/services/logistics_service.py`, `backend/app/routers/logistics.py`, `backend/app/routers/audit_logs.py`, `backend/app/main.py`, `backend/tests/test_logistics_and_audit_api.py`, `docs/api/openapi.json`) — Status: Selesai (Issue #21)
- [x] **Fase 2 (`E2-S4b`):** Frontend halaman `/logistics` (fokus otomatis *Role Switcher* Kepala Dapur Cabang + tombol *"Konfirmasi Barang Diterima"*, daftar tiket transfer & PO) dan `/audit-logs` (tabel kronologis + filter peran/event) bertema *Warm Culinary Ledger* + `Vitest` & uji visual Tier 4 (Target Modul: `frontend/src/pages/LogisticsPage.tsx`, `frontend/src/pages/AuditLogsPage.tsx`, `frontend/src/lib/api.ts`, `frontend/src/types/api.ts`, `frontend/src/__tests__/`) — Status: Selesai (Issue #33)

## 4. Log Perjalanan, Utang Teknis, & Keputusan Penting
- **2026-12-30 (`/review` Fase 1 — Issue #21 `PASS`):** Keempat endpoint baru (`GET /api/logistics/transfers`, `POST /api/logistics/transfers/{ticket_id}/confirm`, `GET /api/logistics/purchase-orders`, `GET /api/audit-logs`) lulus Fresh Tier 1–3 (`ruff check backend` 0 error, `pytest` 5/5 baru + `77 passed, 4 skipped` lintas 9 suite, `compileall` Exit Code 0, `docs/api/openapi.json` sinkron `28 paths, 35 operasi, 36 schemas`) dan lulus Audit CS50 3-Sumbu dengan `0` temuan `[must-fix]`. Baris induk `E2-S4` di `ROADMAP.md` dipertahankan `- [ ]` (*Anti-Premature Parent Check*) hingga Fase 2 (`E2-S4b`) selesai.
- **2026-12-31 (`/feature-spec` Fase 2 — Issue #33):** Mengunci spesifikasi UI `E2-S4b`: `/logistics` memakai 2 tab (`Tiket Transfer FEFO` | `Daftar PO Pemasok`) dengan sinkronisasi *Role Switcher* Kepala Dapur & `?branch=...` dan banner `created_batch.batch_id`; `/audit-logs` memakai tabel kronologis *append-only* + filter `actor_role` & `event_type` + badge `MANUAL_OVERRIDE`.
- **2026-12-31 (`/review` Fase 2 — Issue #33 `PASS`):** Frontend `/logistics` (`TransferTicketsTable`, `PurchaseOrdersTable`) & `/audit-logs` lulus penuh (`finish_lint.py` CLEAN 0/0/0, `Vitest` 8/8 files & 49/49 tests passed, `tsc && vite build` Exit Code 0). Seluruh fase `E2-S4` tuntas (`status: COMPLETED`).
- **Catatan Handoff Antar-Fase (`E2-S4a` → `E2-S4b`):**
  - *Sinkronisasi Kontrak FE (`E2-S4b`):* Gunakan `docs/api/openapi.json` terbaru (`28 paths, 35 operasi, 36 schemas`) sebagai sumber tipe TypeScript untuk `TransferTicketResponse`, `TransferConfirmRequest`, `TransferConfirmResponse`, `PurchaseOrderListItem`, dan `AuditLogResponse`.
  - *Perilaku Role Switcher & Guard UI (`E2-S4b`):* Pada `/logistics`, saat *Role Switcher* aktif sebagai **Kepala Dapur Cabang** (`CBG-A`/`CBG-B`/`CBG-C`), kirim `?target_branch_id=<cabang_aktif>` dan kirim `{"branch_id": "<cabang_aktif>"}` ke `POST /api/logistics/transfers/{ticket_id}/confirm`; nonaktifkan tombol konfirmasi di mode *read-only preview* atau mode Manajer Operasional.
  - *Catatan Lingkungan Uji Lokal:* Pastikan `backend/.venv/bin/pip install -r backend/requirements.txt` dijalankan bila ingin mengeksekusi 4 tes live-Gemini (`google-genai`) di `test_agent_sse.py` & `test_hitl_resilience_api.py`.
