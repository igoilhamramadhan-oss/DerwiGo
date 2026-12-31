# Changelog — DerwiGo

Semua perubahan penting pada proyek **DerwiGo** (*Tech League 2026 — Software Development, GDGOC IPB*) didokumentasikan dalam berkas ini menggunakan standar [Semantic Versioning](https://semver.org/).

## [1.0.1] — 2026-12-31

Pemolesan UX & ketahanan frontend pasca-rilis `v1.0.0` (sinkronisasi akhir desain Penpot + adopsi peningkatan PR #37 sebelum penutupan `Issue #29`).

### 🐛 Perbaikan & Pemolesan (`fix` / `chore`)
- **Tampilan *SSE Agent Thought Trace* (`AgentThoughtTracePanel.tsx`):** Menyembunyikan nama fungsi Python mentah (`compare_supplier_catalog`, dll.) dari teks utama dan memindahkannya ke tooltip *hover* (`title`), sehingga panel penalaran lebih bersih untuk juri dan pengguna umum.
- **Filter `Tipe Event` Ramah Indonesia (`AuditLogsPage.tsx`):** Mengubah input teks bebas menjadi dropdown `<select>` berisi 7 label event resmi backend (`HITL_APPROVED`, `HITL_MANUAL_OVERRIDE`, `PREFLIGHT_STALE_BLOCKED`, `HITL_REJECTED`, `HITL_REJECT_LIMIT_REACHED`, `PO_DUPLICATE_PREVENTED`, `TRANSFER_RECEIVED`).
- **Guard *Race Condition* & Pesan Error `401` (`AuditLogsPage.tsx` & `LogisticsPage.tsx`):** Menambahkan `requestSeqRef` + `isMountedRef` agar respons API lama tidak menimpa filter terbaru, serta pesan error `401` yang langsung mengarahkan pengguna ke tombol **Aktifkan Sesi Demo (1-Klik)**.

---

## [1.0.0] — 2026-12-31

Rilis perdana MVP utuh **DerwiGo** (Tim *Silahkan Langkah Pertamanya* — Ketua: Igo Ilham Ramadhan), bertema visual ***Warm Culinary Ledger*** (*Light Mode* tunggal).

### ✨ Fitur Baru (`feat`)
- **Fondasi Backend & Database (`E1-S1a`, Issue #1):** FastAPI, SQLAlchemy 2.0 + Alembic (9 tabel inti PostgreSQL Neon/Supabase), *idempotent seeder* 3 cabang sintetis & bahan baku per `batch_id`, serta `GET /api/health`.
- **Fondasi Frontend (`E1-S1b`, Issue #3):** React 19 + Vite 6 + TypeScript + Tailwind CSS v4, integrasi `design-tokens.css`, cek koneksi `/api/health`, & smoke test `Vitest`.
- **Navigasi, Demo 1-Klik, & *Role Switcher* (`E1-S2`, Issue #5):** 4 menu utama (`/`, `/inventory`, `/logistics`, `/audit-logs`), mode awal *read-only preview* tanpa login pemblokir, aktivasi **Akun Demo 1-Klik**, dan *Role Switcher* (Manajer Operasional ↔ Kepala Dapur Cabang).
- **Otak Agen AI 5 Tool Deterministik + SSE (`E1-S3`, Issue #8):** 5 fungsi Python murni (audit *burn rate* & FEFO, evaluasi transfer anti-*waste*, komparasi katalog *Mock API* pemasok, batas umur simpan vs MOQ + `WASTE_RISK_WARNING`, *staging* `PENDING_APPROVAL`) dengan orkestrasi Gemini Tool Calling & *StreamingResponse* SSE.
- **Layar Komando Terpadu `/` (`E1-S4a` & `E1-S4b`, Issue #11 & #15):** Kartu kesehatan stok 3 cabang, *What-If Simulator* + dialog konfirmasi *Reset Data Simulasi*, panel *SSE Agent Thought Trace*, serta Kartu Keputusan HITL (*Approve* dasar + `AuditLog` atomik).
- **Gerbang HITL Lanjutan & Ketahanan Eksekusi (`E2-S1a` & `E2-S1b`, Issue #20 & #23):** *Pre-Flight State Check* (ambang 12 jam), *Edit & Approve* inline dengan peringatan risiko & cap `MANUAL_OVERRIDE`, *Reject* maks 2× dengan *re-planning*, serta *checkpoint* DB (`agent_runs`) + tombol **Retry** SSE.
- **Eksekusi Hilir Idempoten (`E2-S2`, Issue #13):** Pengiriman PO ke *Mock Webhook* pemasok dengan *Idempotency Key* (UUID) anti-transaksi ganda & penerbitan tiket transfer internal terkunci `batch_id` FEFO (`IN_TRANSIT`).
- **Inventaris *Batch* FEFO, POS Manual, & Katalog Pemasok (`E2-S3a` & `E2-S3b`, Issue #6 & #31):** Backend API & antarmuka 3 tab (`/inventory`: `Batch FEFO`, `POS Manual & Riwayat` potong stok FEFO atomik, `Katalog Pemasok` *Mock API*).
- **Logistik Dapur & Jejak Audit (`E2-S4a` & `E2-S4b`, Issue #21 & #33):** Backend API & antarmuka `/logistics` (2 tab: *Tiket Transfer FEFO* + tombol **Konfirmasi Barang Diterima** otomatis sesuai *Role Switcher* Kepala Dapur, *Daftar PO Pemasok*) dan `/audit-logs` kronologis (*append-only* + filter peran/event + badge `MANUAL_OVERRIDE`).
- **CRUD Master Data & Proteksi Integritas (`E2-S5a` & `E2-S5b`, Issue #6 & #35):** API & tab ke-4 **Master Data** di `/inventory` (Cabang, Bahan Baku, Pemasok) dengan dialog konfirmasi Hapus & dialog peringatan konflik **`409 Conflict` (`RULE-11`)**.
- **Pengaman Demo Publik & Kuota Gemini `Q1` (`E3-S1a` & `E3-S1b`, Issue #26 & #28):** Pembatas kuota persisten PostgreSQL (5 *run*/sesi dengan *cooldown* 10 detik, 40 *run*/hari WIB), indikator kuota di UI, dan peralihan otomatis ke **Mode Cadangan *Replay***.

### 🔧 Pemeliharaan, Dokumentasi, & Pemolesan (`refactor` / `docs` / `style`)
- **Kontrak OpenAPI & Token Desain (`E0-02`):** Ekspor `docs/api/openapi.json` & kalibrasi final `.agents/rules/DESIGN.md` + `docs/design/design-tokens.css`.
- **Shared Frontend Helpers (PR #19):** Penyatuan `format.ts`, `ApiError`, dan SSE parser.
- **Pemolesan UI & `README.md` (`E3-S2`):** Pembersihan peringatan `finish_lint.py` (20/20 berkas UI `CLEAN`, 0 blocker/0 high/0 warn) dan penyusunan `README.md` lengkap sesuai *Guidebook*.

### ✅ Ringkasan Verifikasi Rilis
- **Frontend `Vitest`:** 9/9 test files, **52/52 tests passed**.
- **Frontend Build:** `tsc -p tsconfig.app.json --noEmit && vite build` **Exit Code 0**.
- **UI Static Lint:** `finish_lint.py` **CLEAN (0 blocker, 0 high, 0 warn)**.
- **Secret Hygiene:** Zero `.env`/API Key/token ter-track di Git.
