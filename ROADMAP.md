# DEVELOPMENT ROADMAP — DerwiGo

> **Kompas Eksekusi & Urutan Kerja Tim (`Silahkan Langkah Pertamanya` — Ketua: Igo Ilham Ramadhan)**  
> **Target Preliminary Tech League 2026:** 6 Januari 2027 (23.59 WIB)  
> **Sumber Kebenaran Bisnis, Aktor, Aturan (`RULE-N`), & Fitur Ditunda (`Non-Goals`):** [PRD.md](./PRD.md)  
> **Sumber Kebenaran Arsitektur Teknis:** [.agents/rules/ARCHITECTURE.md](./.agents/rules/ARCHITECTURE.md)  
> **Sumber Kebenaran Sistem Desain Visual (*Warm Culinary Ledger*):** [.agents/rules/DESIGN.md](./.agents/rules/DESIGN.md)

---

## ⚡ Epik 0: Pra-Sprint & Bootstrap Lingkungan
> ⚡ Mode Bootstrap: Item di Epik 0 tidak perlu melalui SOP `/feature-spec`–`/review`. Cukup minta AI mengeksekusinya langsung lalu commit ke `main` sebelum memulai Epik 1.

- [ ] **E0-01** `[Manual/Setup]` Eksekusi `ONBOARDING.md` (verifikasi Python 3.8+, Node.js, akses PostgreSQL Supabase/Neon, Gemini API Key, serta MCP/LSP lokal).
- [x] **E0-02** Setup baseline kontrak `docs/api/openapi.json` *(FastAPI spec exporter: `scripts/export_openapi.py`)* & kalibrasi final `.agents/rules/DESIGN.md` + `docs/design/design-tokens.css` bertema *Warm Culinary Ledger*.

---

## 🧱 Epik 1: Fondasi Aplikasi, Otak Agen AI, & HITL Inti (*Foundational — Memblokir Epik 2+*)
> 🛡️ Mulai Epik 1–3, setiap item WAJIB masuk lewat `/feature-spec` (tautkan `(Issue #X)`) dan hanya dicentang `- [x]` setelah lulus `/review`.

- [x] **E1-S1** *(Blocking Prerequisite)* **[Covers: FR-03, RULE-11]** — Inisialisasi struktur proyek React (Vite + TypeScript + Tailwind) & Python FastAPI + PostgreSQL, skema tabel inti, serta *seeder* data sintetis 3 cabang, 5–8 bahan baku segar per `batch_id`, dan 3 pemasok (*Mock API*). — *(Prasasti: [`docs/epics/e1-s1-foundation.md`](./docs/epics/e1-s1-foundation.md))*
  - [x] **E1-S1a** Bootstrap Backend FastAPI, SQLAlchemy 2.0 + Alembic (9 tabel inti Neon), *idempotent seeder*, `GET /api/health`, & `pytest` smoke tests (Issue #1)
  - [x] **E1-S1b** Bootstrap Frontend React (Vite + TypeScript + Tailwind), integrasi `design-tokens.css`, cek koneksi `/api/health`, & `Vitest` smoke test (Issue #3)
- [x] **E1-S2** *(Depends: E1-S1)* **[Covers: FR-01, FR-02, RULE-01, RULE-02]** — Kerangka navigasi 4 menu ringkas (`/`, `/inventory`, `/logistics`, `/audit-logs`), tampilan awal *read-only preview* + aktivasi **Akun Demo 1-Klik**, dan sakelar *Role Switcher* (Manajer Operasional ↔ Kepala Dapur Cabang) (Issue #5).
- [x] **E1-S3** *(Depends: E1-S1)* **[Covers: FR-05, FR-06, RULE-04, RULE-05]** — Mesin **5 Tool Deterministik** (*audit burn rate & batch FEFO*, *evaluasi transfer antar-cabang anti-waste*, *komparasi katalog Mock API pemasok*, *kalkulasi batas umur simpan vs MOQ + `WASTE_RISK_WARNING`*, *staging draft `PENDING_APPROVAL`*) beserta orkestrasi **Gemini Tool Calling** dan aliran SSE (Issue #8).
- [x] **E1-S4** *(Depends: E1-S2, E1-S3)* **[Covers: FR-03, FR-04, FR-05, FR-07, RULE-06, RULE-12]** — Layar Komando Terpadu (`/`): kartu kesehatan stok 3 cabang, panel **What-If Simulator** + tombol **Reset Data Simulasi**, panel **SSE *Agent Thought Trace***, serta **Kartu Keputusan HITL** (*Approve* dasar). — *(Prasasti: [`docs/epics/e1-s4-command-center.md`](./docs/epics/e1-s4-command-center.md))*
  - [x] **E1-S4a** Backend API antrean HITL (*server-enriched*), *Approve* dasar + `AuditLog` atomik, & *Reset Data Simulasi* penuh 9 tabel + `pytest` & `openapi.json` (Issue #11)
  - [x] **E1-S4b** Frontend Layar Komando Terpadu (`/`): 3 kartu kesehatan cabang, *What-If Simulator* + dialog konfirmasi *Reset*, panel *SSE Thought Trace*, & Kartu Keputusan HITL (*Approve* dasar) (Issue #15)
- **🏁 Checkpoint Demo Epik 1:** Penguji dapat membuka *preview* dan masuk demo 1-klik, menekan skenario *What-If*, menyaksikan 5 langkah penalaran agen mengalir *real-time* via SSE, dan berhenti wajib di Kartu Keputusan HITL untuk *Approve* dasar.

---

## 🛠️ Epik 2: Dapur Operasional, Ketahanan Eksekusi, & Logistik Cabang (*Riskiest Path First*)
- [x] **E2-S1** *(Depends: E1-S4)* **[Covers: FR-08, FR-09, FR-10, RULE-07, RULE-08, RULE-09, RULE-10]** — Gerbang HITL lanjutan & ketahanan eksekusi: ***Pre-Flight State Check*** (`snapshot_timestamp` vs ambang kritis 12 jam), *Edit & Approve* *inline* dengan peringatan risiko + cap `MANUAL_OVERRIDE`, *Reject* dengan *re-planning* agen maksimal 2 kali, serta tombol **Retry** dari *checkpoint* DB bila API/LLM *timeout*. — *(Prasasti: [`docs/epics/e2-s1-hitl-resilience.md`](./docs/epics/e2-s1-hitl-resilience.md))*
  - [x] **E2-S1a** Backend API Gerbang HITL Lanjutan (*Pre-Flight Check* 12 jam, *Edit & Approve* + `MANUAL_OVERRIDE`, *Reject* maks 2x + *re-plan*, `/replan`) & Persistensi Checkpoint DB (`agent_runs` Alembic `0002` + `Retry`) + `pytest` & `openapi.json` (Issue #20)
  - [x] **E2-S1b** Frontend UI Gerbang HITL Lanjutan (*Edit & Approve* inline, dialog konfirmasi `MANUAL_OVERRIDE`, *Reject* + mode manual penolakan ke-3, banner *Pre-Flight* + tombol Hitung Ulang) & tombol *Retry* SSE di `/` (Issue #23)
- [x] **E2-S2** `[P]` *(Depends: E1-S4)* **[Covers: FR-09, RULE-10]** — Eksekusi hilir & ***Idempotency Key* (UUID)**: pengiriman PO otomatis ke *Mock Webhook* pemasok tanpa transaksi ganda dan penerbitan tiket transfer internal terkunci `batch_id` FEFO berstatus `IN_TRANSIT` (Issue #13).
- [ ] **E2-S3** `[P]` *(Depends: E1-S2, E2-S2)* **[Covers: FR-03, FR-04, FR-14, RULE-11]** — Halaman **Inventaris *Batch* & Pemasok (`/inventory`)**: tabel *batch* FEFO per cabang, riwayat transaksi POS + form simulasi penjualan manual, serta tabel katalog 3 pemasok (*Mock API*). — *(Prasasti: [`docs/epics/e2-s3-s5-inventory-master-data.md`](./docs/epics/e2-s3-s5-inventory-master-data.md))*
  - [x] **E2-S3a** Backend API *batch* FEFO per cabang, riwayat & input POS manual potong FEFO atomik, serta katalog 3 pemasok *Mock API* (`effective_unit_price_idr`) (Issue #6)
  - [ ] **E2-S3b** Frontend `/inventory`: tabel *batch* FEFO, riwayat & form simulasi POS manual, serta tabel katalog pemasok *(Backlog)*
- [x] **E2-S4** *(Depends: E1-S2, E2-S2)* **[Covers: FR-02, FR-11, FR-12, RULE-12]** — Halaman **Logistik Dapur (`/logistics`)** & **Jejak Audit (`/audit-logs`)**: fokus otomatis *Role Switcher* Kepala Dapur dengan tombol **"Konfirmasi Barang Diterima"** (`IN_TRANSIT` → `RECEIVED`) dan tabel Audit Log kronologis permanen per sesi. — *(Prasasti: [`docs/epics/e2-s4-logistics-audit.md`](./docs/epics/e2-s4-logistics-audit.md))*
  - [x] **E2-S4a** Backend API Logistik Transfer FEFO (`IN_TRANSIT` → `RECEIVED`), Daftar PO, & Jejak Audit + `pytest` & `openapi.json` (Issue #21)
  - [x] **E2-S4b** Frontend `/logistics` (fokus otomatis *Role Switcher* Kepala Dapur + tombol *"Konfirmasi Barang Diterima"*) & `/audit-logs` (Issue #29)
- [ ] **E2-S5** `[P]` *(Depends: E1-S2, E2-S3)* **[Covers: FR-15, RULE-11]** — **CRUD Master Data di `/inventory` (`1B`):** form tambah, edit, dan hapus **Cabang**, **Katalog Bahan Baku**, serta **Pemasok (*Mock API*)** lengkap dengan proteksi integritas bila masih terikat *batch* aktif, antrean HITL, atau tiket `IN_TRANSIT`. — *(Prasasti: [`docs/epics/e2-s3-s5-inventory-master-data.md`](./docs/epics/e2-s3-s5-inventory-master-data.md))*
  - [x] **E2-S5a** Backend API CRUD penuh Master Data Cabang, Bahan Baku, & Pemasok dengan proteksi tolak hapus `409` (`RULE-11`) & guard `X-Demo-Session` (Issue #6)
  - [ ] **E2-S5b** Frontend form CRUD Master Data di `/inventory` beserta dialog peringatan konflik `409` (`RULE-11`) *(Backlog)*
- **🏁 Checkpoint Demo Epik 2:** Seluruh siklus bisnis *end-to-end* DerwiGo berjalan tahan banting—mulai kelola master cabang/bahan/pemasok, *Edit/Reject* HITL, *Pre-Flight Check*, pengiriman PO idempoten, hingga Kepala Dapur mengonfirmasi barang tiba dan semua tercatat rapi di Audit Log.

---

## 🚀 Epik 3: Pengaman Kuota Publik, Pemolesan Visual, & Rilis Lomba (`/ship`)
- [ ] **E3-S1** `[P]` *(Depends: E1-S4)* **[Covers: FR-13, RULE-03]** - **Pengaman Demo Publik & Kuota Gemini (`Q1`):** pembatas kuota **5 *run*/sesi *browser*** (*cooldown* 10 detik) dan **40 *run*/hari**, indikator sisa kuota di UI, serta **Mode Cadangan *Replay*** otomatis bila kuota harian tercapai. *(Prasasti: [`docs/epics/e3-s1-quota-replay-guard.md`](./docs/epics/e3-s1-quota-replay-guard.md))*
  - [x] **E3-S1a** Backend Pengaman Kuota `Q1` Persisten PostgreSQL (`demo_sessions` + `daily_quota_usage` via Alembic `0003`), Cooldown 10 Detik (`429 COOLDOWN_ACTIVE`), Auto-Switch `REPLAY_MODE` (`replay_reason`), 3 Titik Pemicu + Retry Gratis, `pytest`, & `openapi.json` (Issue #26)
  - [ ] **E3-S1b** Frontend UI Indikator Kuota `Q1` (`Sesi X/5` + `Harian Y/40 WIB`), Hitung Mundur Cooldown 10 Detik, Pita Alasan Mode Cadangan Replay, Sinkronisasi Otomatis `DemoSessionContext`, `Vitest`, & Uji Visual Tier 4 *(Backlog)*
- [ ] **E3-S2** `[P]` *(Depends: E2-S4)* **[Covers: FR-01, FR-02, RULE-01]** — Pemolesan UI/UX ***Warm Culinary Ledger***, verifikasi tata letak responsif desktop & mobile, serta penyusunan `README.md` lengkap sesuai syarat *Guidebook* (fitur, *tech stack*, *env vars*, cara jalan, & kredensial demo).
- [ ] **E3-S3** *(Depends: E2-S1, E2-S5, E3-S1, E3-S2)* **[Covers: FR-01, FR-02, FR-03, FR-04, FR-05, FR-06, FR-07, FR-08, FR-09, FR-10, FR-11, FR-12, FR-13, FR-14, FR-15]** — Uji skenario *end-to-end* untuk Video Demonstrasi *one-take* (90 detik–3 menit), *live deployment* publik (Vercel + Railway/Render + PostgreSQL), verifikasi akses tanpa hambatan, dan penguncian rilis (`/ship`).
- **🏁 Checkpoint Demo Epik 3:** **DerwiGo** *live* di *cloud*, aman dari lonjakan klik *voter* hingga 19 Januari 2027, dan siap direkam video *one-take* maupun didemokan langsung di Final!

---

## 🤝 Execution Order & Parallel Team Strategy
1. **Fase Blocking (Kerja Bersama — Minggu 1):** Seluruh anggota tim menuntaskan **Epik 0 & Epik 1** terlebih dahulu agar skema PostgreSQL, data sintetis, *Role Switcher*, dan mesin 5 tool Gemini + SSE stabil sebelum fitur lanjutan dipecah.
2. **Fase Paralel (Setelah Epik 1 Hijau — Minggu 2 & 3):** Item bertanda `[P]` di Epik 2 dan Epik 3 dapat dibagi serempak antar anggota tim pada cabang Git terisolasi (`feature/issue-XX-...`):
   * **Jalur Backend/AI:** Fokus ke `E2-S1` (*Pre-Flight*, *Override*, *Re-plan*, *Retry*) lalu `E3-S1` (*Quota Guard & Replay*), sementara rekan lain mengerjakan `E2-S2` (*Idempotent Mock Webhook*).
   * **Jalur Frontend/UI:** Setelah kontrak API Epik 1 siap, dapat paralel mengerjakan `E2-S3` (`/inventory`), `E2-S4` (`/logistics` & `/audit-logs`), `E2-S5` (CRUD Master Data), dan `E3-S2` (*Warm Culinary Ledger polish* + `README.md`).
