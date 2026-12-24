---
epic_name: "E1-S1 Foundation (Backend DB + Frontend Shell)"
created_at: "2026-12-22"
status: "IN_PROGRESS"
milestone: "Epik 1: Fondasi Aplikasi, Otak Agen AI, & HITL Inti"
---

# EPIK: E1-S1 — Fondasi Aplikasi DerwiGo (Backend FastAPI + PostgreSQL & Frontend React Shell)

## 1. Latar Belakang & Nilai Bisnis
Story `E1-S1` merupakan *blocking prerequisite* bagi seluruh fitur Epik 1–3 (`FR-03`, `RULE-11`). Saat audit awal (2026-12-22), database PostgreSQL Neon (`neondb`) masih kosong (`0 tabel`) dan struktur `backend/` maupun `frontend/` belum dibuat. Agar ukuran PR tetap ringan ditinjau rekan tim (`P1` — wajib 1 *Peer Approval*) dan memudahkan alur kerja paralel BE/FE, `E1-S1` dipecah (*Split-Story*) menjadi 2 tiket atomik: `E1-S1a` (Backend + DB + Seeder) dan `E1-S1b` (Frontend React Vite + Tailwind Shell).

## 2. Konsensus Arsitektur & Invariant Inti
- **Decoupled Architecture:** `frontend/` (React Vite + TS + Tailwind) ↔ `backend/` (Python FastAPI) ↔ PostgreSQL Neon (`neondb`).
- **Strategi Skema DB:** **SQLAlchemy 2.0 ORM + Alembic** (`versioned migrations`) untuk 9 tabel inti (`branches`, `ingredients`, `batches`, `sales_logs`, `suppliers`, `hitl_queue`, `transfer_tickets`, `purchase_orders`, `audit_logs`).
- **Entry Point Terkunci:** `backend.app.main:app` agar kompatibel langsung dengan `scripts/export_openapi.py` dari `E0-02`.
- **Invariant Fondasi:**
  1. Seeder sintetis bersifat *idempotent* (3 cabang, 6 bahan baku segar umur simpan 48–120 jam multi-`batch_id` siap skenario FEFO, 3 pemasok *PRIMARY/BACKUP/EMERGENCY*, dan `sales_logs` awal).
  2. Constraint `CHECK` (`>= 0`, `lead_time_hours >= 1`, `expires_at > received_at`) dan `FOREIGN KEY` memakai `ON DELETE RESTRICT` untuk fondasi proteksi hapus CRUD `FR-15`.
  3. Zero secret leak di repo publik (`.env.example` placeholder saja; `/api/health` return `503` aman saat DB putus).
  4. Frontend mengimpor `docs/design/design-tokens.css` (*Warm Culinary Ledger*) tanpa mengubah nilai hex terverifikasi WCAG AA/AAA.

## 3. Master Checklist Pelaksanaan
- [x] **Fase 1 (`E1-S1a`):** Bootstrap Backend FastAPI, koneksi PostgreSQL Neon (`pool_pre_ping`), migrasi awal Alembic 9 tabel inti, *idempotent seeder*, `GET /api/health`, & `pytest` smoke tests (Target Modul: `backend/`, `.gitignore`) — Status: Selesai / Siap PR (Issue #1)
- [ ] **Fase 2 (`E1-S1b`):** Bootstrap Frontend React (Vite + TypeScript + Tailwind), integrasi `docs/design/design-tokens.css`, cek koneksi `/api/health`, & `Vitest` smoke test (Target Modul: `frontend/`) — Status: Backlog

## 4. Log Perjalanan, Utang Teknis, & Keputusan Penting
- **2026-12-22:** `E1-S1` dipecah (*Split-Story*) menjadi `E1-S1a` (BE+DB+Seeder) dan `E1-S1b` (FE Shell). Dipilih **SQLAlchemy 2.0 + Alembic** atas `create_all()` agar perubahan kolom di `E1-S3`, `E2-S1`, `E2-S2`, dan `E3-S1` aman di Neon tanpa *drop* database.
- **2026-12-24 (`E1-S1a` `/review`):** Fase 1 lulus `ruff`, `compileall`, & `pytest` unit (`6 passed, 4 skipped`). **Handoff & Catatan Terbuka:** (1) Sebelum merge PR `#1` (`P1` wajib 1 *Peer Approval*), jalankan `alembic upgrade head`, `python -m backend.app.seed` 2×, dan `pytest` dengan `TEST_DATABASE_URL` di branch Neon uji. (2) Lanjut **Fase 2 (`E1-S1b`)** untuk bootstrap `frontend/` React Vite + Tailwind + `docs/design/design-tokens.css` (`VITE_API_BASE_URL` ke `http://localhost:8000`).
- **Catatan Handoff Antar-Fase:** Validasi wajib `GEMINI_API_KEY` dan tabel tambahan seperti `agent_runs` / `quota_state` (jika diperlukan) sengaja ditunda ke `E1-S3` dan `E3-S1` lewat revisi migrasi Alembic baru. Saat `E1-S1b` dimulai, pastikan menyalin/mengimpor `docs/design/design-tokens.css` dan menyiapkan `VITE_API_BASE_URL` di `frontend/.env.example`.
