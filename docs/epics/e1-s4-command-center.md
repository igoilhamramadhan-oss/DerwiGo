---
epic_name: "E1-S4 Layar Komando Terpadu (Backend HITL & Reset + Frontend Command Center)"
created_at: "2026-12-29"
status: "IN_PROGRESS"
milestone: "Epik 1: Fondasi Aplikasi, Otak Agen AI, & HITL Inti"
---

# EPIK: E1-S4 — Layar Komando Terpadu (`/`) & Gerbang HITL Dasar

## 1. Latar Belakang & Nilai Bisnis
Story `E1-S4` menutup **Checkpoint Demo Epik 1** (`FR-03`, `FR-04`, `FR-05`, `FR-07`, `RULE-02`, `RULE-06`, `RULE-12`): pengunjung atau juri membuka layar `/` dalam mode *read-only preview*, mengaktifkan Demo 1-Klik, memicu skenario **What-If Simulator**, menyaksikan 5 langkah penalaran agen mengalir *real-time* via SSE, lalu mengesahkan keputusan pada **Kartu Keputusan HITL** (*Approve* dasar) serta memulihkan panggung demo dengan 1 klik **Reset Data Simulasi**.

Hasil Pre-Flight Audit (2026-12-29) membuktikan bahwa `POST /api/agent/what-if`, SSE `GET /api/agent/runs/{run_id}/stream`, dan `GET /api/branches` (`health_status`) sudah siap, tetapi Backend belum memiliki endpoint pembacaan antrean HITL (`GET /api/hitl/queue`, `GET /api/hitl/{draft_id}`), *Approve* dasar (`POST /api/hitl/{draft_id}/approve`), maupun *Reset* penuh simulasi (`POST /api/demo/reset`). Agar setiap PR tetap ramping untuk *Peer Review* (`P1`) dan memisahkan audit transaksi DB dari audit visual UI Tier 4, `E1-S4` dipecah (*Split-Story*) menjadi 2 tiket atomik: **`E1-S4a` (Backend API HITL & Reset)** dan **`E1-S4b` (Frontend Layar Komando `/`)**.

## 2. Konsensus Arsitektur & Invariant Inti
- **Keputusan Bisnis Terkunci (`1A`, `2A`, `3A`):**
  - **`1A` (*Approve* Dasar):** `POST /api/hitl/{draft_id}/approve` mengubah status draf `PENDING_APPROVAL` → `APPROVED` + menyisipkan tepat 1 baris `AuditLog` (`event_type="HITL_APPROVED"`, `actor_role="MANAGER"`, menyalin `snapshot_timestamp`) dalam 1 transaksi atomik. Eksekusi hilir (*Pre-Flight Check*, *Edit & Override*, *Reject* maks 2×, tiket `IN_TRANSIT`, PO *Idempotency Key*) tetap berada di `E2-S1` dan `E2-S2`.
  - **`2A` + `3A` (Reset Penuh Atomik & Audit Bersih):** `POST /api/demo/reset` membersihkan 100% 9 tabel (termasuk data master kustom) menggunakan ordered ORM `delete(model)` (anak → induk) lalu memanggil `seed_baseline(session, commit=False)` dan 1 `commit()` atomik, disusul `clear_agent_runs()` **hanya setelah commit sukses**. Pasca-reset, `audit_logs` & `hitl_queue` bersih `0` baris (`3A`) dan token `X-Demo-Session` pemanggil tetap aktif.
- **Kontrak API & Read Model (`E1-S4a` — Profil `academic`):**
  - *Thin router* (`backend/app/routers/hitl.py`) + fungsi linear konkret (`backend/app/services/hitl_service.py`), tanpa migrasi Alembic baru.
  - ***Server-Enriched Read Model*:** `GET /api/hitl/queue` & `GET /api/hitl/{draft_id}` menyertakan `target_branch_name`, `source_branch_name`, `ingredient_name`, `ingredient_unit`, dan `proposed_supplier_name` lewat *batch lookup* kamus (0 N+1 query).
  - **Kontrak Ekstensibel `E2-S2`:** `HitlApproveResponse` menyediakan slot opsional `transfer_ticket_id: null` & `purchase_order_id: null` agar `docs/api/openapi.json` bebas *breaking change* saat `E2-S2` masuk.
- **3 *Invariant* Absolut:**
  1. `POST /api/hitl/{draft_id}/approve` hanya menerima status `PENDING_APPROVAL` dan menulis tepat 1 `AuditLog` atomik; pemanggilan ulang atau status non-pending ditolak `409` (`HITL_DRAFT_ALREADY_PROCESSED`) dengan `0` audit tambahan.
  2. `POST /api/demo/reset` memulihkan tepat `3 cabang, 6 bahan, 3 pemasok, 9 batch, 5 sales logs`, `0 audit_logs`, `0 hitl_queue`, + `clear_agent_runs()` pasca-commit tanpa mencabut token `X-Demo-Session`; bila DB gagal → *rollback* penuh + `503 DATABASE_UNAVAILABLE` ter-sanitasi.
  3. Gerbang *Read-Only Preview* (`RULE-02`): `GET /api/hitl/*` terbuka publik (`200`), sedangkan `POST /api/hitl/{draft_id}/approve` & `POST /api/demo/reset` wajib ditolak `401` (`DEMO_SESSION_REQUIRED`) tanpa sesi demo aktif.

## 3. Master Checklist Pelaksanaan
- [x] **Fase 1 (`E1-S4a`):** Backend API Antrean HITL (`GET /api/hitl/queue`, `GET /api/hitl/{draft_id}`), *Approve* Dasar + Audit Log (`POST /api/hitl/{draft_id}/approve`), & Reset Data Simulasi Penuh (`POST /api/demo/reset`) + `pytest` + ekspor `docs/api/openapi.json` (Target Modul: `backend/app/routers/hitl.py`, `backend/app/services/hitl_service.py`, `backend/app/seed.py`, `backend/app/agent.py`, `backend/app/main.py`, `backend/app/schemas.py`, `backend/tests/test_hitl_and_reset_api.py`, `docs/api/openapi.json`) — Status: Selesai (Issue #11)
- [ ] **Fase 2 (`E1-S4b`):** Frontend Layar Komando Terpadu (`/`) bertema *Warm Culinary Ledger* (*One-Take Demo Split View*: 3 Kartu Kesehatan Cabang dengan badge semantik dinamis, panel *What-If Simulator* + dialog konfirmasi *Reset Data Simulasi*, panel *SSE Agent Thought Trace* 5 langkah, & Kartu Keputusan HITL *Approve* dasar + `Vitest` & verifikasi visual Tier 4) (Target Modul: `frontend/src/pages/CommandPage.tsx`, `frontend/src/components/`, `frontend/src/lib/api.ts`, `frontend/src/types/api.ts`, `frontend/src/__tests__/`) — Status: Backlog

## 4. Log Perjalanan, Utang Teknis, & Keputusan Penting
- **2026-12-29 (`/feature-spec` Fase 1 — Issue #11):** Memecah `E1-S4` (*Split-Story*) menjadi `E1-S4a` (Backend API HITL & Reset) dan `E1-S4b` (Frontend Layar Komando `/`). Mengunci keputusan `1A`, `2A`, `3A`, dan *Server-Enriched Read Model*. Issue #11 resmi diterbitkan dan ditautkan ke `ROADMAP.md`.
- **2026-12-29 (`/review` Fase 1 — Issue #11 `PASS`):** 4 operasi REST baru (`GET /api/hitl/queue`, `GET /api/hitl/{draft_id}`, `POST /api/hitl/{draft_id}/approve`, `POST /api/demo/reset`) lulus `ruff` (0 error), `pytest` (11/11 baru + 66 regresi 7 suite), `compileall`, dan diekspor ke `docs/api/openapi.json` (`18 paths, 25 operasi, 24 schemas`). Keputusan tambahan terkunci: Conditional Atomic `UPDATE` yang sekaligus membersihkan badge `"PENDING_APPROVAL"`, guard `409 AGENT_RUN_IN_PROGRESS` saat SSE `RUNNING`, normalisasi `?status=` kosong ➔ `None`, `AuditLog.metadata_json` 13 kunci forensik, dan `ResetCounts` 9 tabel. Siap lanjut ke Fase 2 (`E1-S4b`) via `/feature-spec` setelah PR Issue #11 lulus 1 *Peer Approval* (`P1`).
- **Catatan Handoff Antar-Fase (`E1-S4a` ➔ `E1-S4b` & Epik 2):**
  - *Sinkronisasi Kontrak FE (`E1-S4b`):* Setelah Issue #11 lulus `/review`, gunakan `docs/api/openapi.json` terbaru sebagai sumber kebenaran tipe TypeScript di `frontend/src/types/api.ts` & `frontend/src/lib/api.ts`.
  - *Temuan Audit UI Eksisting untuk `E1-S4b`:* Perbaiki `CommandPage.tsx:266` yang masih menempelkan class `badge-safe` statis untuk seluruh `branch.health_status` (harus dinamis `SAFE` / `EXPIRING_SOON` / `CRITICAL` sesuai `DESIGN.md`), sediakan dialog konfirmasi singkat sebelum memanggil `POST /api/demo/reset` (`2A`), tampilkan pesan jujur pasca-*Approve* dasar (`1A`), dan nonaktifkan tombol mutasi saat mode *read-only preview* atau *Role Switcher* Kepala Dapur.
  - *Kesiapan `E2-S1` & `E2-S2`:* `HitlApproveResponse` telah menyediakan slot `transfer_ticket_id: null` & `purchase_order_id: null`, dan `HitlDraftResponse` sudah mengekspos `snapshot_timestamp`, `reject_count`, `badges`, serta `waste_risk_warning` agar fitur lanjutan Epik 2 menempel tanpa *breaking change*.
