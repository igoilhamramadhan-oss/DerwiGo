# [TECH SPEC] [FEAT] Issue #5: E1-S2 Kerangka Navigasi 4 Menu, Read-Only Preview + Demo 1-Klik, & Role Switcher
- **Target GitHub Issue:** #5
- **Branch Terkait:** `feature/issue-5-nav-demo-role-switcher`
- **Traceability (`PRD.md`):** `[Covers: FR-01, FR-02, RULE-01, RULE-02]`
- **Arsip Permanen:** `docs/specs/issue-05-feat-nav-demo-role-switcher.md`

---

## 1. Tujuan & Pijakan Fakta Repositori
Membangun kerangka aplikasi web terpadu **DerwiGo** bertema ***Warm Culinary Ledger*** yang langsung terbuka dalam mode *read-only preview* tanpa form login pemblokir (`RULE-02`), dilengkapi tombol **Aktifkan Sesi Demo (1-Klik)** beserta kredensial demo tertulis, navigasi 4 menu (`/`, `/inventory`, `/logistics`, `/audit-logs`), serta sakelar **Role Switcher** (*Manajer Operasional ↔ Kepala Dapur Cabang*) yang terhubung ke daftar cabang nyata di PostgreSQL Neon.

- **Fakta Audit Fisik (🟢 Verified):**
  - **Backend API & DB:** [`backend/app/main.py`](../../backend/app/main.py) (baris 35–56) baru memiliki `GET /api/health`. Tabel `branches` pada PostgreSQL Neon (terverifikasi via MCP PostgreSQL dan [`backend/app/models.py`](../../backend/app/models.py) baris 34–53) memiliki 6 kolom (`id`, `code`, `name`, `location`, `transfer_cost_base_idr`, `created_at`) dengan 3 cabang *seeder* (`CBG-A`, `CBG-B`, `CBG-C`).
  - **Kontrak Baseline OpenAPI (`E0-02`):** [`docs/api/openapi.json`](../api/openapi.json) (baris 48–124 & 1021–1075) telah mendefinisikan `GET /api/demo/status` (`DemoStatusResponse`), `POST /api/demo/activate` (`DemoActivateResponse`: `session_token`, `role_default`, `demo_credentials_note`, `status`), dan `GET /api/branches` (`BranchSummary`).
  - **Frontend Eksisting:** [`frontend/package.json`](../../frontend/package.json) belum memasang `react-router-dom`. [`frontend/src/index.css`](../../frontend/src/index.css) sudah mengimpor `.ledger-tabular` dan `.ledger-focus-ring` dari [`frontend/src/styles/design-tokens.css`](../../frontend/src/styles/design-tokens.css), tetapi `@theme inline` belum mengekspos token `--color-info-*` serta class `.badge-transit` & `.badge-replay`.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/design-review #5`)
1. **Patuhi Kontrak `docs/api/openapi.json` Tanpa Menimpa Baseline:** FastAPI mengimplementasikan persis skema `BranchSummary`, `DemoActivateResponse`, dan `DemoStatusResponse` (`X-Demo-Session` header). File [`docs/api/openapi.json`](../api/openapi.json) **tidak ditimpa** secara parsial agar kontrak endpoint Epik 1–3 lainnya tetap utuh; kepatuhan diuji via `python scripts/export_openapi.py --validate` dan *contract test* di `pytest`.
2. **In-Memory Demo Session Store di Backend (`E1-S2`):** `POST /api/demo/activate` menerbitkan `session_token` UUID yang disimpan pada store *in-memory* sederhana di FastAPI tanpa migrasi Alembic DB baru (persistensi kuota `Q1` ke PostgreSQL tetap di `E3-S1`). Frontend menyimpan `session_token` di `sessionStorage` dan menyinkronkannya via `GET /api/demo/status`.
3. **Router SPA & Tata Letak Topbar `64px`:** Menggunakan `react-router-dom` + `frontend/vercel.json` (*rewrite* ke `/index.html`). Desktop (`≥ 1024px`) menampilkan Sticky Topbar `64px` satu baris; Mobile/Tablet (`< 1024px`) memakai *collapsible mobile menu* dengan tap-target `44px`; sedangkan kredensial demo tertulis & status *read-only preview* ditempatkan di `ReadOnlyBanner` tepat di bawah Topbar.
4. **Perilaku *Role Switcher* & Preview:** *Role Switcher* tetap dapat digeser saat *read-only preview* untuk melihat perspektif *Kepala Dapur Cabang*, 4 menu tetap dapat diklik bebas, perpindahan ke *Kepala Dapur* mengarahkan ke `/logistics?branch=<id>`, dan seluruh aksi mutasi wajib berstatus `disabled` sampai `session_active === true`.

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* Dependensi & Kompromi)
* **Dependensi `react-router-dom`:** Menambah ~15–20 kB gzip pada *bundle* client dan mewajibkan `frontend/vercel.json` agar *hard refresh* URL sub-rute di Vercel tidak mengembalikan `404`.
* **In-Memory Session Store:** Token demo akan hilang bila container backend restart sebelum `E3-S1` memindahkannya ke PostgreSQL; ditangani mulus di frontend dengan mengembalikan status ke *read-only preview* tanpa error layar.
* **Mobile Collapsible Menu:** Pada layar `< 1024px`, 4 menu navigasi dan *Role Switcher* memerlukan 1 ketukan tombol menu untuk membuka panel, sebagai harga agar ruang vertikal layar HP tetap lega untuk Kartu Keputusan HITL (`E1-S4`).

---

## 4. 🎨 Kontrak Antarmuka *(Input Wajib untuk `/prototype` & Visual Contract Gate)*
1. **Daftar Field Data yang Sah Tampil:**
   * **Topbar (`64px`):** Logo & judul **DerwiGo**, 4 tautan menu (`Komando` `/`, `Inventaris` `/inventory`, `Logistik` `/logistics`, `Audit` `/audit-logs`), sakelar **Role Switcher** (`Manajer Operasional` atau `Kepala Dapur — [Nama Cabang]`), badge indikator kuota `Q1` (`.ledger-tabular`: `Sesi Demo: X/5 run` atau `Siap Demo (0/5)`), serta badge/tombol status demo.
   * **Pita Status (`ReadOnlyBanner`):** Status mode (`MODE READ-ONLY PREVIEW` atau `SESI DEMO AKTIF`), kredensial demo tertulis (`Akun Demo: demo-manager@derwigo.id · Peran Default: Manajer Operasional · Aktivasi 1-Klik`), serta penanda cabang aktif bila berada di mode Kepala Dapur.
   * **Konten 4 Halaman Kerangka:**
     * `/`: Kartu status layanan (`/api/health`), ringkasan daftar cabang dari `GET /api/branches`, serta pratinjau panel kerangka Komando (placeholder tombol aksi mutasi berstatus `disabled` saat *preview*).
     * `/inventory`: Kerangka halaman Inventaris *Batch* FEFO & Master Data + tombol pintas/aksi placeholder sesuai status sesi demo.
     * `/logistics`: Sorotan cabang terpilih dari `?branch=<id>` (atau *fallback* cabang pertama bila parameter tidak valid) + tombol placeholder *"Konfirmasi Barang Diterima"* yang patuh status sesi & peran.
     * `/audit-logs`: Kerangka halaman Jejak Audit kronologis beserta catatan status sesi demo aktif.
2. **Daftar Tombol Aksi & Handler / Endpoint Tujuan:**
   * **"Aktifkan Sesi Demo (1-Klik)"** → `POST /api/demo/activate` → simpan `session_token` di `sessionStorage` dan perbarui `DemoSessionContext`.
   * **Tautan 4 Menu (`NavLink`)** → navigasi client-side `react-router-dom` ke `/`, `/inventory`, `/logistics`, `/audit-logs`.
   * **Sakelar *Role Switcher*** → ubah peran (`MANAGER` ↔ `KITCHEN_HEAD` + `branch_id`); saat memilih Kepala Dapur Cabang, navigasi otomatis ke `/logistics?branch=<branch_id>`.
   * **"Buka Menu" (Mobile `< 1024px`)** → toggle panel navigasi mobile (`aria-expanded`).
   * **"Coba Lagi"** (saat error fetch cabang atau aktivasi) → memanggil ulang `GET /api/branches` atau `POST /api/demo/activate`.
   * **Tombol Aksi Placeholder di 4 Halaman** (mis. *"Jalankan Simulasi (Hadir di E1-S4)"*, *"Konfirmasi Barang Diterima (Hadir di E2-S4)"*) → `disabled` pada mode *read-only preview*, menampilkan keterangan ramah saat sesi aktif tanpa menembak endpoint fiktif.
3. **Spesifikasi 5 State Wajib (`DESIGN.md` §7):**
   * **Default:** Tema *Warm Culinary Ledger* (`#FAF8F4` canvas, `#FFFDF9` card, `#1E6B4B` emerald, `#E5DDD0` hairline), angka kuota memakai `.ledger-tabular`, badge status konsisten (`SAFE`, `PENDING_APPROVAL`, `IN_TRANSIT`).
   * **Loading:** Skeleton krem (`#ECE6DA`) pada daftar cabang / *Role Switcher* & status tombol *"Mengaktifkan..."* (`disabled`) tanpa pergeseran tinggi Topbar (`64px`).
   * **Empty:** Jika `GET /api/branches` mengembalikan `[]`, tampilkan kotak informasi ramah bahwa belum ada cabang terdaftar beserta instruksi menjalankan *seeder*.
   * **Error / Timeout:** Kotak crimson lembut (`--color-danger-50`, `--color-danger-700`) berbahasa Indonesia tanpa *stack trace* mentah + tombol **Coba Lagi**.
   * **Focus / Disabled:** Ring fokus `.ledger-focus-ring` (`2px solid #1E6B4B`) pada seluruh tautan, `<select>`, dan tombol; kontrol mutasi pada mode *read-only preview* memiliki atribut `disabled` dan teks petunjuk mengaktifkan Demo 1-Klik.
4. **Visual Scope Lock:**
   * **Dilarang menambah** *What-If Simulator* penuh, *SSE Agent Thought Trace* streaming, Kartu Keputusan HITL (`E1-S4`), tabel *batch* FEFO / form CRUD Master Data (`E2-S3`/`E2-S5`), logika konfirmasi tiket `IN_TRANSIT -> RECEIVED` nyata (`E2-S4`), atau toggle *Dark Mode* pada kode maupun kanvas prototipe tiket ini.
5. **Prototype Manifest & Karakter Visual Anti-Template AI (`✅ VISUAL CONTRACT: PASS`):**
   * **Mode Prototipe:** Jalur Fallback Wireframe Terstruktur (`DESIGN.md` + `anthropic_frontend_design.md`, tanpa Penpot MCP aktif).
   * **Daftar Frame & Alur Interaktif (`5 Frame, 0 Dead-End`):** `Frame 1: / (Read-Only Preview)` → `Frame 2: / (Sesi Demo Aktif)` ↔ `Frame 3: /logistics?branch=CBG-B (Kepala Dapur)` + `Frame 4: Error / Empty State` + `Frame 5: Mobile 375x812 (Collapsible Drawer)`.
   * **Pengecualian `[PROTOTYPE-ONLY]`:** Tidak ada elemen `[PROTOTYPE-ONLY]` di luar kontrak; seluruh tombol placeholder di 4 halaman menampilkan pesan status informatif saat sesi demo aktif dan tetap `disabled` saat *preview*.
   * **Arahan Desain Non-Template AI (Wajib Diikuti di `/execute`):**
     - Hindari pola *SaaS-card kit* seragam (jangan potong seluruh halaman menjadi kartu identik bersudut bulat & bayangan sama rata). Gunakan struktur **Ruled Culinary Ledger** (baris daftar cabang bergaris tipis `#E5DDD0` seperti buku kas dapur + panel asimetris `5:7` atau `7:5` dengan hierarki visual nyata).
     - Penanda menu aktif di Topbar `64px` memakai garis bawah tegas (`border-b-2` emerald) ala pembatas buku catatan, bukan deretan *pill* seragam.
     - `ReadOnlyBanner` ditata menyerupai *kitchen docket / ledger slip* dengan aksen garis kiri tegas (`border-l-4`) tanpa eyebrow ALL-CAPS berulang di atas setiap judul dan tanpa panah dekoratif `→` pada label tombol.
     - Tulis copy datar dan langsung (*plain verbs*), tanpa string meta berderet `A · B · C` berlebihan.

---

## 5. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi
* **Backend:**
  - `backend/app/schemas.py` — tambah `ErrorResponse`, `StockHealthBadge`, `BranchSummary`, `DemoStatusResponse`, `DemoActivateResponse`.
  - `backend/app/main.py` — tambah endpoint `GET /api/branches`, `POST /api/demo/activate`, dan `GET /api/demo/status`.
* **Frontend:**
  - `frontend/package.json` & `frontend/package-lock.json` — tambah dependensi `react-router-dom`.
  - `frontend/src/index.css` — lengkapi `@theme inline` (`--color-info-*`) serta class `.badge-transit` dan `.badge-replay` *(tanpa menduplikasi `.ledger-tabular` & `.ledger-focus-ring` yang sudah ada di `design-tokens.css`)*.
  - `frontend/src/types/api.ts` — tambah tipe `BranchSummary`, `DemoStatusResponse`, `DemoActivateResponse`, `DemoRole`.
  - `frontend/src/lib/api.ts` — tambah `fetchBranches()`, `activateDemoSession()`, `fetchDemoStatus()` dengan timeout `AbortController`.
  - `frontend/src/App.tsx` — bungkus aplikasi dengan `BrowserRouter` + `DemoSessionProvider` + `AppShell` dan definisikan 4 rute.
  - `frontend/src/__tests__/App.test.tsx` — selaraskan pengujian halaman `/` agar membungkus komponen dalam router/provider atau tetap menguji status `/api/health`.

### Berkas Baru yang Dibuat
* **Backend:**
  - `backend/app/demo_session.py` — helper store sesi demo *in-memory* (`activate_demo_session`, `get_demo_status`, `clear_demo_sessions` untuk test isolation).
  - `backend/tests/test_demo_and_branches.py` — unit & integration test `pytest` + *contract check* terhadap `docs/api/openapi.json`.
* **Frontend:**
  - `frontend/vercel.json` — SPA fallback rewrite ke `/index.html`.
  - `frontend/src/context/DemoSessionContext.tsx` — state global sesi demo (`sessionStorage`), daftar cabang, dan *Role Switcher*.
  - `frontend/src/components/AppShell.tsx` — Sticky Topbar `64px`, 4 menu, *Role Switcher*, indikator kuota `Q1`, & *collapsible mobile menu*.
  - `frontend/src/components/ReadOnlyBanner.tsx` — pita status *Read-Only Preview*, kredensial demo tertulis, dan tombol **Aktifkan Sesi Demo (1-Klik)**.
  - `frontend/src/pages/CommandPage.tsx` (`/`), `frontend/src/pages/InventoryPage.tsx` (`/inventory`), `frontend/src/pages/LogisticsPage.tsx` (`/logistics`), `frontend/src/pages/AuditLogsPage.tsx` (`/audit-logs`).
  - `frontend/src/__tests__/NavigationAndDemo.test.tsx` — suite uji `Vitest` lengkap untuk navigasi 4 menu, Demo 1-Klik, *Role Switcher*, `?branch=` fallback, dan 5 state UI.

---

## 6. Urutan Implementasi *Bottom-Up* (Sesuai Konstitusi DerwiGo)

### Langkah 1: Skema Pydantic & Helper Sesi In-Memory (`backend/app/schemas.py`, `backend/app/demo_session.py`)
1. Di `backend/app/schemas.py`, tambahkan `ErrorResponse` (`code`, `message`, `detail`), `StockHealthBadge = Literal["SAFE", "EXPIRING_SOON", "CRITICAL"]`, `BranchSummary` (termasuk `transfer_cost_base_idr: float`), `DemoStatusResponse`, dan `DemoActivateResponse` dengan tipe field yang cocok 100% terhadap `docs/api/openapi.json`.
2. Di `backend/app/demo_session.py`, definisikan konstanta bernama `DEFAULT_SESSION_RUNS_LIMIT = 5` dan `DEFAULT_DAILY_RUNS_LIMIT = 40`, serta buat fungsi konkret `activate_demo_session()` (menghasilkan `session_token` UUID4, menyimpan ke `_ACTIVE_SESSIONS` dict), `get_demo_status(token: str | None)` (mengembalikan `DemoStatusResponse`), dan `clear_demo_sessions()` untuk isolasi tes.

### Langkah 2: Endpoint FastAPI (`backend/app/main.py`)
1. Tambahkan `GET /api/branches` (`response_model=list[BranchSummary]`) yang melakukan query `SELECT` pada model `Branch` terurut `Branch.code.asc()` dengan pemetaan eksplisit `transfer_cost_base_idr=float(branch.transfer_cost_base_idr)` dan nilai baseline awal `health_status="SAFE"`, `expiring_batch_count=0`, `critical_ingredient_count=0`. Tangani `SQLAlchemyError` dengan respons `503` memakai skema `ErrorResponse` (`code="DATABASE_UNAVAILABLE"`, `message` ramah tanpa *stack trace*).
2. Tambahkan `POST /api/demo/activate` (`response_model=DemoActivateResponse`) dan `GET /api/demo/status` (`response_model=DemoStatusResponse`, membaca header `X-Demo-Session`).
3. Jalankan `python scripts/export_openapi.py --validate` untuk memastikan baseline OpenAPI tetap valid.

### Langkah 3: Lapisan Tes Backend (`backend/tests/test_demo_and_branches.py`)
1. Uji `GET /api/branches` (sukses mengembalikan list terurut lengkap dengan `transfer_cost_base_idr` + `503` aman berbentuk `ErrorResponse` saat DB gagal memakai fixture `failing_db_override`).
2. Uji `POST /api/demo/activate` (mengembalikan `session_token`, `role_default == "MANAGER"`, `status.session_active is True`, `status.session_runs_limit == 5`), menggunakan `clear_demo_sessions()` antar tes agar bersih.
3. Uji `GET /api/demo/status` (tanpa header -> `session_active is False`; dengan header valid -> `session_active is True`; dengan token asing -> `session_active is False`).
4. Uji *contract sanity* agar field JSON ketiga endpoint cocok dengan `components.schemas` di `docs/api/openapi.json`.

### Langkah 4: Klien API & CSS Token Frontend (`frontend/`)
1. Pasang `react-router-dom` dan buat `frontend/vercel.json`.
2. Lengkapi `frontend/src/index.css` dengan `--color-info-*` pada `@theme inline` serta badge `.badge-transit` & `.badge-replay` (tetap memakai `.ledger-tabular` dan `.ledger-focus-ring` bawaan `design-tokens.css`).
3. Perbarui `frontend/src/types/api.ts` dan `frontend/src/lib/api.ts` untuk `fetchBranches()`, `activateDemoSession()`, dan `fetchDemoStatus()` (memakai `AbortController` timeout 8 detik seperti `fetchHealth()`).

### Langkah 5: Context & Komponen UI (`DemoSessionContext`, `AppShell`, `ReadOnlyBanner`, 4 Halaman)
1. Buat `DemoSessionContext.tsx` yang memuat daftar cabang (`GET /api/branches`), membaca `session_token` & peran (`MANAGER` | `KITCHEN_HEAD` + `branchId`) dari `sessionStorage`, menyediakan aksi `activateDemo()`, `switchToManager()`, `switchToKitchen(branchId)`, dan `retryBranches()`. Pastikan bila daftar cabang kosong (`[]`) atau gagal dimuat, pemilihan cabang mengembalikan `null` secara aman (tidak melempar error akses indeks pertama).
2. Susun `AppShell.tsx` (Sticky Topbar `64px`, 4 `NavLink`, *Role Switcher* yang menonaktifkan opsi *Kepala Dapur Cabang* sementara saat cabang kosong/error dan menavigasi ke `/logistics?branch=<id>` saat cabang tersedia, badge kuota `Q1`, serta drawer mobile `< 1024px`) dan `ReadOnlyBanner.tsx` (kredensial tertulis + tombol 1-Klik + error retry).
3. Susun 4 halaman (`CommandPage.tsx`, `InventoryPage.tsx`, `LogisticsPage.tsx`, `AuditLogsPage.tsx`) dengan *fallback* aman saat `?branch=` pada `/logistics` tidak cocok dengan daftar cabang (fallback ke cabang pertama bila tersedia, atau tampilkan *Empty State* / *Error State + Coba Lagi* bila daftar cabang kosong/gagal), serta integrasikan ke `App.tsx`.

### Langkah 6: Lapisan Tes Frontend (`Vitest` & Verifikasi Build)
1. Buat `frontend/src/__tests__/NavigationAndDemo.test.tsx` untuk menguji semua skenario kritis `T2, L2`:
   - Mode awal *read-only preview* terbuka tanpa login wall, kredensial demo tampil, dan kontrol mutasi `disabled`.
   - Klik **Aktifkan Sesi Demo (1-Klik)** memanggil `POST /api/demo/activate`, menyimpan token ke `sessionStorage`, dan membuka kontrol status aktif.
   - Navigasi antar 4 menu (`/`, `/inventory`, `/logistics`, `/audit-logs`) berjalan lancar.
   - *Role Switcher* ke Kepala Dapur Cabang mengarahkan ke `/logistics?branch=CBG-B` dan `?branch=INVALID` aman *fallback* ke cabang pertama.
   - State *Loading* skeleton, *Empty* cabang, dan *Error* (`503`/network failure) + klik **Coba Lagi**.
2. Jalankan linter, `pytest`, `npm run test`, `npm run build`, dan `finish_lint.py frontend/src/`.

---

## 7. Checklist Verifikasi Akhir
- [ ] `ruff check backend/` 0 error & 0 warning.
- [ ] `pytest backend/tests/` lulus 100% (termasuk regresi `test_health.py` & tes baru `test_demo_and_branches.py`).
- [ ] `python scripts/export_openapi.py --validate` valid tanpa error.
- [ ] `npm run test` (`Vitest`) di `frontend/` lulus 100%.
- [ ] `npm run build` (`tsc --noEmit && vite build`) di `frontend/` Exit Code `0`.
- [ ] `python .agents/skills/project-prototype/scripts/finish_lint.py frontend/src/` **CLEAN** (0 blocker, 0 high).
