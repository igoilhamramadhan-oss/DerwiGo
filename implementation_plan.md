# [TECH SPEC] [FEAT] Issue #28: Frontend UI Indikator Kuota Q1, Hitung Mundur Cooldown 10 Detik, & Pita Mode Cadangan Replay (E3-S1b)
- **Target GitHub Issue:** #28
- **Branch Terkait:** `feature/issue-28-frontend-quota-replay-ui`
- **Traceability (`PRD.md`):** `[Covers: FR-13, RULE-03, RULE-02, FR-01]`
- **Arsip Permanen:** `docs/specs/issue-28-feat-frontend-quota-replay-ui.md`
- **Prasasti Epik:** `docs/epics/e3-s1-quota-replay-guard.md` (Fase 2 dari 2; lanjutan dari `E3-S1a` Issue #26)
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 5 temuan CS50 Pedagogy Plan Review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Menuntaskan **Fase 2 Epik `E3-S1`** ([`docs/epics/e3-s1-quota-replay-guard.md`](../epics/e3-s1-quota-replay-guard.md)) pada antarmuka React **DerwiGo** bertema *Warm Culinary Ledger* (Light Mode tunggal) sehingga juri dan *voter* QR Code hingga 19 Januari 2027 memperoleh transparansi penuh atas pengaman kuota `Q1`:
1. **Pratinjau Publik Jujur (`1A`):** Memanggil `GET /api/demo/status` sekali saat halaman `/` dimuat (baik publik tanpa token maupun sesi aktif) untuk menampilkan pemakaian harian global aktual (`Harian Y/40 WIB`) dan penanda `REPLAY_MODE` jika kuota harian penuh atau API key tidak tersedia.
2. **Indikator Kuota *Progressive Disclosure*:** Bilah atas (`AppShell`) menampilkan badge ringkas `Sesi X/5` atau `REPLAY_MODE` tanpa pergeseran lebar header `64px`; `ReadOnlyBanner` menampilkan `Harian Y/40 WIB` aktual (+ chip `REPLAY_MODE` jika penuh); `QuotaStatusStrip` di dalam `WhatIfSimulatorPanel` menampilkan ringkasan `Sesi X/5`, `Harian Y/40 WIB`, status jeda tenang, dan **pita 3 alasan spesifik Mode Cadangan Replay**.
3. **Sinkronisasi Instan & Hitung Mundur Wall-Clock Deadline (`Opsi 1`):** Menerapkan `quota_status` dari respons sukses `/what-if`, `/replan`, dan `/reject` (ke-1/ke-2) tanpa HTTP call tambahan, menyinkronkan `retry_after_seconds` saat error `429 COOLDOWN_ACTIVE`, serta menjalankan 1 timer lokal berbasis `Date.now() + seconds * 1000` (0 polling HTTP per detik).
4. **Pemisahan Mutlak Tombol Cooldown vs Bebas Cooldown (`2A`):** Saat `cooldownRemainingSeconds > 0`, tepat 3 kelompok tombol pemicu agen baru (3 skenario *What-If*, *Hitung Ulang Agen Sekarang*, dan submit *Reject* ke-1/ke-2) terkunci dengan label `Tunggu X dtk`, sementara tombol **Approve**, **Edit & Approve**, **Reset Data Simulasi**, **Reject ke-3**, dan **Retry SSE** tetap aktif normal.

### Fakta Audit Fisik (`🟢 Verified`)
- **Kontrak Backend `E3-S1a` Sudah Terpasang di `main` (`backend/app/schemas.py` & `docs/api/openapi.json`):**
  - `DemoStatusResponse` (`backend/app/schemas.py:102-110`): `session_active`, `session_runs_used`, `session_runs_limit`, `daily_runs_used`, `daily_runs_limit`, `cooldown_remaining_seconds`, `replay_mode`, dan `replay_reason: "SESSION_LIMIT_REACHED" | "DAILY_LIMIT_REACHED" | "API_KEY_UNAVAILABLE" | null`.
  - `AgentRunStartResponse` (`backend/app/schemas.py:317-323`) & `HitlRejectResponse` (`backend/app/schemas.py:445-455`): menyertakan field aditif `replay_reason` dan `quota_status: DemoStatusResponse | null`.
  - Error cooldown mengembalikan HTTP `429` dengan `{ code: "COOLDOWN_ACTIVE", message: "...", detail: { retry_after_seconds: number, cooldown_seconds: 10 } }`.
- **Celah Tipe & Client API (`frontend/src/types/api.ts:28-36, 113-118, 198-207` & `frontend/src/lib/api.ts:152-177`):**
  - Belum mendefinisikan `ReplayReason`, `replay_reason`, dan `quota_status`.
  - `fetchDemoStatus()` langsung melakukan cast JSON tanpa runtime shape guard; belum ada `extractCooldownRetrySeconds(detail)`.
- **Celah State Global (`frontend/src/context/DemoSessionContext.tsx:96-120`):**
  - Hanya memanggil `fetchDemoStatus()` bila `storedToken` ada di `sessionStorage`.
  - Baris `108-113` mereset `setDemoStatus(DEFAULT_DEMO_STATUS)` ketika `!status.session_active`, sehingga menghapus `daily_runs_used` dan `replay_mode` publik dari server saat token lama kedaluwarsa.
  - Belum memiliki `isStatusLoading`, `cooldownRemainingSeconds` berbasis deadline, `applyDemoStatus`, `applyCooldownSeconds`, maupun `refreshDemoStatus`.
- **Celah Komponen UI (`AppShell.tsx`, `ReadOnlyBanner.tsx`, `WhatIfSimulatorPanel.tsx`, `HitlDecisionCard.tsx`, `HitlRejectForm.tsx`, `CommandPage.tsx`):**
  - `WhatIfSimulatorPanel.tsx` (`311` baris, `L62`) menggabungkan kondisi `disabled` untuk 3 tombol skenario *What-If* dan tombol **Reset Data Simulasi** dalam 1 variabel `controlsDisabled`.
  - `CommandPage.tsx` (`L367-L597`) belum menyinkronkan `quota_status`, belum memanggil `refreshDemoStatus()` pasca-reset, dan belum menangani `429 COOLDOWN_ACTIVE` dengan pesan tenang *auto-clear*.
- **Temuan Regresi Tes Eksisting (`App.test.tsx:41-135`, `NavigationAndDemo.test.tsx:136`, `CommandCenter.test.tsx:188,314-370`, `HitlResilience.test.tsx:525-590`):**
  - `App.test.tsx` merutekan semua URL selain `/api/branches` dan `/api/hitl/queue` sebagai `/api/health`; begitu mount publik memanggil `/api/demo/status`, mock di `App.test.tsx` wajib merutekan `/api/demo/status` secara eksplisit.
  - `NavigationAndDemo.test.tsx:136` memakai `screen.getByText(/0\/5/)` secara sinkron tepat setelah `render(<App />)`; karena itu `AppShell` tetap merender `Sesi 0/5` secara sinkron dari default awal (tanpa menggantinya dengan teks loading), sementara `QuotaStatusStrip` menampilkan teks loading ringan saat `isStatusLoading` lalu merender `Sesi X/5` setelah status tiba (dan asersi `NavigationAndDemo.test.tsx` tetap dijaga rapi).
  - `CommandCenter.test.tsx:188,314-370` dan `HitlResilience.test.tsx:525-590` menjalankan simulasi beruntun dan memakai `getByText('REPLAY_MODE')`; oleh karena itu default `commandMock.ts` wajib mempertahankan `cooldown_remaining_seconds: 0`, `replay_mode: false`, serta `quota_status` bersifat opt-in khusus tes baru.
- **Zero Dependensi Eksternal Baru:** `frontend/package.json` tidak berubah; seluruh styling memakai token resmi `frontend/src/styles/design-tokens.css` & `frontend/src/index.css`.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/feature-spec` & `/design-review #28`)
1. **Fase 1 (`1A + 2A`):** Transparan `Harian Y/40 WIB` & status `REPLAY_MODE` sejak pratinjau publik; hitung mundur kontekstual `Tunggu X dtk` langsung di tombol pemicu agen sambil menjaga *Approve*, *Edit & Approve*, *Reset Data Simulasi*, *Reject* ke-3, dan *Retry* SSE bebas cooldown; 3 kalimat alasan spesifik untuk `SESSION_LIMIT_REACHED`, `DAILY_LIMIT_REACHED`, dan `API_KEY_UNAVAILABLE`.
2. **Isu #1 (`Opsi 1` - Defensive Shape Guard + Single-Request Public Sync):** `fetchDemoStatus()` memvalidasi bentuk field inti di runtime (kembalikan `null` bila tidak valid agar tidak pernah tampil `undefined/undefined`); `DemoSessionContext` memanggil `GET /api/demo/status` tepat 1 kali saat mount (publik/bertoken) dan saat token basi hanya menghapus `sessionToken`/`sessionStorage` sambil mempertahankan `daily_runs_used`, `replay_mode`, dan `replay_reason` dari server.
3. **Isu #2 (`Opsi 1` - Centralized Sync + Auto-Clearing `429` Notice + Wall-Clock Deadline):** Timer 1 detik terpusat di `DemoSessionContext` berbasis `cooldownEndsAtMs = Date.now() + seconds * 1000` (berhenti otomatis di `0`, bebas *timer drift* saat tab sleep, 0 polling per detik). `CommandPage` memakai helper sinkronisasi terpusat untuk `quota_status` + fallback `refreshDemoStatus()` (termasuk pasca-reset), dan menyimpan pesan `429 COOLDOWN_ACTIVE` pada state `cooldownNotice` bernuansa tenang yang otomatis hilang saat `cooldownRemainingSeconds === 0`.
4. **Isu #3 (`Opsi 1` - Modular `QuotaStatusStrip.tsx` + Pure Helper `lib/quota.ts`):** Ekstrak helper murni `frontend/src/lib/quota.ts` dan sub-komponen presentasional `frontend/src/components/command/QuotaStatusStrip.tsx` untuk dipasang di atas `WhatIfSimulatorPanel.tsx` agar file panel tetap ramping (~320 baris) dan mudah dijelaskan dalam 2 menit saat presentasi.

---

## 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & *Visual Contract Gate*)

> **Kalibrasi `antislop` (Mode `DURING` - Session Override):**
> *Design Read:* Layar Komando Operasional & Bilah Status Kuota Publik **DerwiGo** untuk Juri, *Voter* QR Code, dan Manajer Operasional, gaya *Warm Culinary Ledger* (Light Mode tunggal sesuai `.agents/rules/DESIGN.md` §2 sebagai *override* resmi `R-21/R-37`), dial **`ENERGY 1 / RHYTHM 2 / MOTION 1`**. Seluruh copy UI baru wajib bebas karakter em dash (`R-02`), memakai label tombol spesifik (`R-15`), rasio kontras WCAG AA `>= 4.5:1` (`R-25`), target sentuh mobile `>= 44px` (`R-03`), angka sejajar `.ledger-tabular`, `aria-live="polite"`, dan `cursor: pointer`/`not-allowed` (`R-39`).

### 1. Daftar Field Data yang Sah Tampil
- **Bilah Atas (`AppShell.tsx` - Desktop `64px` & Menu Seluler):**
  - Mode Live: badge ringkas `Sesi X/5` (`.ledger-tabular`, `border-border-subtle bg-bg-subtle text-text-secondary`).
  - Mode Cadangan: badge `REPLAY_MODE` (`badge-replay`, Slate Teal `--badge-replay-*`).
  - Tidak menampilkan detik hitung mundur di bilah atas agar lebar Topbar `64px` 100% stabil (*zero jitter*).
- **Pita Status Global (`ReadOnlyBanner.tsx`):**
  - Baris akun demo tetap: `Akun demo: demo-manager@derwigo.id`
  - Baris kuota harian aktual (`.ledger-tabular`): saat loading menampilkan `Memuat kuota harian...`, setelah siap menampilkan `Harian Y/40 WIB` secara ringkas (pada layar desktop tetap dapat menampilkan `Batas sesi: 5 run` saat pratinjau baca-saja, sementara pada layar seluler/sesi aktif tidak menggandakan rincian `Sesi X/5` & `REPLAY_MODE` yang sudah ada tepat di bawahnya pada `QuotaStatusStrip`).
  - Bila `demoStatus.replay_mode === true`, tampilkan chip ringkas `REPLAY_MODE` (`badge-replay`) di baris status atas pada mode pratinjau baca-saja atau desktop agar langsung terlihat sejak mendarat (`1A`).
- **Strip Kuota & Pita Alasan Mode Cadangan Replay (`QuotaStatusStrip.tsx` di bagian atas `WhatIfSimulatorPanel.tsx`):**
  - **Anti *Nested Boxes* (`antislop-ui`):** Strip menyatu datar di dalam kartu `WhatIfSimulatorPanel` dengan pemisah garis tipis (`border-y border-border-subtle`, tanpa kotak bingkai ganda) agar mata manajer langsung fokus ke status dan tombol aksi; gunakan `flex-wrap` agar badge tidak pernah terpotong di layar `375px`.
  - Header strip ringkas (`.ledger-tabular`): `Sesi X/5` dan `Harian Y/40 WIB` (atau teks bertinggi tetap `Memuat kuota harian...` saat `isStatusLoading`), dipasangkan dengan badge manajerial **`AI Langsung`** (`badge-safe` saat Live) atau badge kontrak **`REPLAY_MODE`** (`badge-replay` Slate Teal saat cadangan aktif).
  - Penanda jeda aktif (tampil hanya jika `cooldownRemainingSeconds > 0`, `aria-live="polite"`, warna lembut `bg-amber-50 border-amber-200 text-amber-700`): `Siap picu lagi dalam X dtk · Approve, Edit, Reset, & Retry tetap aktif.`
  - Pita **Mode Cadangan Replay** (tampil hanya jika `demoStatus.replay_mode === true`, `aria-live="polite"`, palet tenang Slate Teal `bg-info-50 border-info-200 text-info-700` dengan chip `REPLAY_MODE` `badge-replay`):
    1. `SESSION_LIMIT_REACHED`: judul *"Mode Cadangan Replay Aktif (Batas Sesi 5/5)"* + pesan *"Jatah 5 run Gemini langsung untuk sesi browser ini telah tercapai. Anda tetap dapat menguji seluruh skenario dan alur HITL melalui jejak penalaran terstruktur."*
    2. `DAILY_LIMIT_REACHED`: judul *"Mode Cadangan Replay Aktif (Kuota Harian 40/40 WIB)"* + pesan *"Kuota harian global 40 run Gemini langsung hari ini telah penuh dan pulih otomatis pukul 00:00 WIB. Seluruh simulasi dan HITL tetap berjalan lancar via mode cadangan."*
    3. `API_KEY_UNAVAILABLE` *(atau fallback saat `replay_mode === true` tanpa alasan)*: judul *"Mode Cadangan Replay Aktif (Layanan AI Cadangan)"* + pesan *"Layanan Gemini langsung sedang dialihkan ke mode cadangan. Seluruh 5 langkah penalaran deterministik dan gerbang HITL tetap dapat diuji normal."*
- **Pesan Tenang `429 COOLDOWN_ACTIVE` (`cooldownNotice`):**
  - Tampil di `WhatIfSimulatorPanel` (bila 429 berasal dari `/what-if`) atau `HitlDecisionCard`/`HitlRejectForm` (bila 429 berasal dari `/replan` atau `/reject`) dalam kotak tenang `border-amber-200 bg-amber-50 text-amber-700` (`role="status"`), otomatis hilang saat `cooldownRemainingSeconds === 0`.
- **Label Tombol Saat Cooldown Aktif (`cooldownRemainingSeconds > 0`):**
  - 3 tombol skenario *What-If*: menampilkan badge/teks sisa waktu sejajar (`.ledger-tabular`), misal `Jalankan Simulasi Lonjakan (Tunggu 8 dtk)`.
  - Tombol *Hitung Ulang Agen Sekarang* (`STALE_REPLAN_REQUIRED`): `Tunggu 8 dtk untuk Hitung Ulang`.
  - Tombol submit *Reject* ke-1 & ke-2 (`draft.reject_count < 2`): `Tunggu 8 dtk untuk Kirim Penolakan`.

### 2. Daftar Tombol Aksi & Handler / Endpoint Tujuan (Pemisahan Cooldown)
| Tombol Aksi | Komponen | Endpoint / Handler | Kena Cooldown 10 dtk? | Kondisi `disabled` |
| :--- | :--- | :--- | :--- | :--- |
| **3 Skenario What-If** (`Lonjakan`, `FEFO`, `MOQ`) | `WhatIfSimulatorPanel` | `POST /api/agent/what-if` -> `applyDemoStatus(quota_status)` | **YA** (`Tunggu X dtk`) | `!canMutate \|\| isStreaming \|\| isResetting \|\| isCooldownActive` |
| **Reset Data Simulasi** | `WhatIfSimulatorPanel` | `POST /api/demo/reset` -> `refreshDemoStatus()` | **TIDAK (Bebas)** | `!canMutate \|\| isStreaming \|\| isResetting` |
| **Sahkan Keputusan (Approve)** | `HitlDecisionCard` | `POST /api/hitl/{draft_id}/approve` | **TIDAK (Bebas)** | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Edit & Approve** + **Simpan & Sahkan Perubahan** | `HitlDecisionCard` / `HitlEditForm` | `POST /api/hitl/{draft_id}/edit-approve` | **TIDAK (Bebas)** | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Hitung Ulang Agen Sekarang** (`STALE_REPLAN_REQUIRED`) | `HitlDecisionCard` | `POST /api/hitl/{draft_id}/replan` -> `applyDemoStatus(quota_status)` | **YA** (`Tunggu X dtk`) | `!canMutate \|\| isBusy \|\| isStreaming \|\| isCooldownActive` |
| **Kirim Penolakan & Hitung Ulang** (`reject_count < 2`) | `HitlRejectForm` | `POST /api/hitl/{draft_id}/reject` -> `applyDemoStatus(quota_status)` | **YA** (`Tunggu X dtk`) | `!canMutate \|\| isBusy \|\| isStreaming \|\| isCooldownActive` |
| **Lanjut ke Penyesuaian Manual / Tutup Draf Permanen** (`reject_count >= 2`) | `HitlRejectForm` | `POST /api/hitl/{draft_id}/reject` (penolakan ke-3, tanpa *re-plan*) | **TIDAK (Bebas)** | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Lanjutkan dari Checkpoint (Retry)** | `AgentThoughtTracePanel` | `POST /api/agent/runs/{run_id}/retry` | **TIDAK (Bebas)** | `!canMutate \|\| isStreaming \|\| isRetrying \|\| !failedRunId` |

*(Keterangan: `isCooldownActive = cooldownRemainingSeconds > 0`; `canMutate = demoStatus.session_active && role === 'MANAGER'`.)*

### 3. Spesifikasi 5 State Wajib (`DESIGN.md` §7)
1. **Default:** Bilah atas menampilkan `Sesi X/5` (atau `REPLAY_MODE`); `ReadOnlyBanner` menampilkan `Harian Y/40 WIB` aktual; `QuotaStatusStrip` menampilkan ringkasan `Sesi X/5` & `Harian Y/40 WIB` rapi dalam kotak `bg-bg-subtle border-border-subtle` (serta pita Slate Teal jika `replay_mode === true`).
2. **Loading:** Saat `isStatusLoading === true` pada mount awal, `ReadOnlyBanner` dan `QuotaStatusStrip` menampilkan teks/blok bertinggi tetap (`Memuat kuota harian...`) tanpa menggeser tinggi kartu (*zero CLS*), sementara `AppShell` tetap menampilkan `Sesi 0/5` agar header tidak berkedip.
3. **Empty / Public Preview (`session_active === false`):** Sebelum sesi diaktifkan, `Harian Y/40 WIB` dan status `REPLAY_MODE` (jika penuh) tetap tampil jujur; tombol mutasi tetap terkunci dengan pesan panduan *Aktifkan Sesi Demo (1-Klik)*.
4. **Error (`429 COOLDOWN_ACTIVE` & Gagal Fetch Awal):**
   - `429 COOLDOWN_ACTIVE`: menyinkronkan `retry_after_seconds` ke timer global dan menampilkan kotak tenang `bg-amber-50 border-amber-200 text-amber-700` (`role="status"`) yang hilang otomatis di `0` detik.
   - Gagal fetch `GET /api/demo/status` awal: tetap merender nilai fallback aman (`0/5`, `0/40`) tanpa crash layar putih.
5. **Focus / Cooldown Disabled:** Seluruh kontrol menjaga `.ledger-focus-ring`, target sentuh mobile `>= 44px` (`min-h-11`), `cursor: not-allowed` pada tombol yang sedang menunggu cooldown, dan angka detik `.ledger-tabular` agar lebar tombol stabil.

### 4. *Visual Scope Lock* (Larangan Ekspansi di `/prototype`)
- Dilarang menambah tombol *Dark Mode*, grafik/chart penggunaan kuota, modal popup cooldown, atau menu navigasi baru di luar 4 menu resmi (`/`, `/inventory`, `/logistics`, `/audit-logs`).
- Dilarang mengubah struktur tata letak 3 Kartu Cabang, 5 langkah *SSE Thought Trace*, maupun halaman `/inventory`, `/logistics`, dan `/audit-logs`.
- Seluruh warna dan radius wajib diambil 100% dari `frontend/src/styles/design-tokens.css` (dilarang warna hex acak di luar palet *Warm Culinary Ledger*).

### 5. Prototype Manifest (`✅ VISUAL CONTRACT: PASS` - 2026-12-31)
- **File Penpot:** `DerwiGo` ([buka kanvas Penpot](https://design.penpot.app/?screen=workspace&team-id=51f2d744-23b9-8138-8008-f14c1806283c&file-id=af0d4999-2a12-80e9-8009-2bdb0027ee25&page-id=c62f5ede-a495-8007-8009-2dfd2ece65b7))
- **Nama Page:** `E3-S1b - Indikator Kuota Q1, Cooldown, & Replay`
- **Daftar Board / Frame (`Satu Frame = Satu State`):**
  1. `F1-Desktop-Public-Preview` (`1280 x 820`) - Pratinjau baca-saja (`Harian 12/40 WIB`, Topbar `Sesi 0/5`, `AI Langsung`).
  2. `F2-Desktop-Cooldown-Active` (`1280 x 820`) - Jeda 10 dtk aktif (`8 dtk`): tombol *What-If*, *Hitung Ulang*, & *Reject* ke-1/2 terkunci, sementara *Approve*, *Edit & Approve*, *Reset Data Simulasi*, & *Retry* tetap aktif.
  3. `F3-Desktop-Replay-Session` (`1280 x 820`) - Mode Cadangan Replay (`SESSION_LIMIT_REACHED`, `Sesi 5/5`) + contoh pemberitahuan tenang `429` *auto-clear*.
  4. `F4-Desktop-Replay-Daily-Public` (`1280 x 820`) - Pratinjau publik saat `DAILY_LIMIT_REACHED` (`40/40 WIB`, pulih `00:00 WIB`) + variasi `API_KEY_UNAVAILABLE`.
  5. `F5-Mobile-Quota-Cooldown` (`375 x 920`) - Reflow seluler (`>= 44px` tap target, bebas *nested boxes*, `QuotaStatusStrip` tersusun rapi tanpa *clipping* badge `REPLAY_MODE`, `ReadOnlyBanner` ringkas tanpa duplikasi).
- **Daftar *Play Flow*:**
  1. `Flow Desktop - Kuota Q1, Cooldown 10s, & Mode Replay` (mulai `F1-Desktop-Public-Preview`)
  2. `Flow Mobile 375px - Reflow Kuota & Cooldown` (mulai `F5-Mobile-Quota-Cooldown`)
- **Cakupan Wiring & Integritas:** `20 wired, 0 missing`, `0 unreachable`, `0 dead-ends`, `0 em dash`, `0 copy leak`, `0 LIVE_GEMINI leftover` di `QuotaStatusStrip`.
- **Pengecualian `[PROTOTYPE-ONLY]` (Non-Kontrak, DILARANG Masuk Kode Produksi):** 6 tombol navigasi skenario antar-frame bertanda `[PROTOTYPE-ONLY]` di F1, F2, F3, F4, dan F5.
- **Status Visual Contract Gate:** `✅ VISUAL CONTRACT: PASS` (siap masuk `/project-tdd` & `/project-execute`).

---

## 3. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi (Waspada Regresi)
1. `frontend/src/types/api.ts`: tambah `ReplayReason`, `replay_reason` di `DemoStatusResponse`, serta `replay_reason` & `quota_status` di `AgentRunStartResponse` dan `HitlRejectResponse`.
2. `frontend/src/lib/api.ts`: tambah runtime shape guard `normalizeDemoStatus` di `fetchDemoStatus()` + helper `extractCooldownRetrySeconds(detail)`.
3. `frontend/src/context/DemoSessionContext.tsx`: mount publik + bertoken `GET /api/demo/status`, `isStatusLoading`, pelestarian status publik saat token basi, wall-clock deadline timer 1 detik, `cooldownRemainingSeconds`, `applyDemoStatus`, `applyCooldownSeconds`, `refreshDemoStatus`.
4. `frontend/src/components/AppShell.tsx`: badge ringkas `Sesi X/5` atau `REPLAY_MODE` di desktop dan drawer seluler.
5. `frontend/src/components/ReadOnlyBanner.tsx`: tampilkan `Harian Y/40 WIB` aktual (+ placeholder loading) dan chip `REPLAY_MODE` sejak pratinjau publik.
6. `frontend/src/components/command/WhatIfSimulatorPanel.tsx`: pasang `QuotaStatusStrip`, tampilkan `cooldownNotice`, pisahkan `scenarioDisabled` (kena cooldown + `Tunggu X dtk`) dari `resetDisabled` (bebas cooldown).
7. `frontend/src/components/command/HitlDecisionCard.tsx`: teruskan `cooldownRemainingSeconds` & `cooldownNotice`, kunci tombol *Hitung Ulang Agen Sekarang* saat cooldown (`Tunggu X dtk`) sambil menjaga *Approve* & *Edit & Approve* tetap aktif.
8. `frontend/src/components/command/HitlRejectForm.tsx`: terima `cooldownRemainingSeconds`, kunci tombol submit hanya saat `draft.reject_count < 2 && cooldownRemainingSeconds > 0` (`Tunggu X dtk`) sambil menjaga penolakan ke-3 (`draft.reject_count >= 2`) tetap bebas cooldown.
9. `frontend/src/pages/CommandPage.tsx`: helper `syncQuotaFromResponse`, handler `429 COOLDOWN_ACTIVE` dengan `cooldownNotice` *auto-clear* di `0` detik, panggil `refreshDemoStatus()` setelah reset, dan teruskan prop `cooldownRemainingSeconds` + `cooldownNotice` ke panel simulator & kartu HITL.
10. `frontend/src/__tests__/helpers/commandMock.ts`: dukung custom `demoStatus`, `replay_reason`, `quota_status`, dan penghitungan `calls.demoStatus` untuk membuktikan 0 polling per detik.
11. `frontend/src/__tests__/App.test.tsx`: rutekan `/api/demo/status` secara eksplisit di 4 mock `fetch` agar tidak tertangkap sebagai `/api/health`.
12. `frontend/src/__tests__/NavigationAndDemo.test.tsx`: selaraskan asersi `0/5` pada tes pratinjau awal bila muncul di lebih dari satu komponen setelah status dimuat.

### Berkas Baru yang Dibuat
1. `frontend/src/lib/quota.ts`: helper murni mapping 3 pesan `ReplayReason` (`getReplayReasonCopy`) & formatter tombol cooldown (`formatCooldownWaitLabel`).
2. `frontend/src/components/command/QuotaStatusStrip.tsx`: sub-komponen presentasional strip kuota `Sesi X/5` + `Harian Y/40 WIB` + info jeda + pita Slate Teal Mode Cadangan Replay.
3. `frontend/src/__tests__/QuotaAndReplay.test.tsx`: suite pengujian otomatis baru untuk seluruh 4 *Invariant* Issue #28.

### Berkas yang Dilarang Disentuh
- Seluruh `backend/`, `docs/api/openapi.json`, `frontend/package.json`, `frontend/src/pages/InventoryPage.tsx`, `LogisticsPage.tsx`, `AuditLogsPage.tsx`, `README.md`, serta `package.json`/`package-lock.json` lokal di root.

---

## 4. Urutan Eksekusi *Bottom-Up* (6 Langkah Konkret Profil `academic`)

### Langkah 1: Kontrak Tipe, Runtime Shape Guard, & Helper Copy Murni
- **`frontend/src/types/api.ts`:**
  - Tambah `export type ReplayReason = 'SESSION_LIMIT_REACHED' | 'DAILY_LIMIT_REACHED' | 'API_KEY_UNAVAILABLE';`
  - Tambah `replay_reason?: ReplayReason | null;` pada `DemoStatusResponse`, `AgentRunStartResponse`, dan `HitlRejectResponse`.
  - Tambah `quota_status?: DemoStatusResponse | null;` pada `AgentRunStartResponse` dan `HitlRejectResponse`.
- **`frontend/src/lib/api.ts`:**
  - Tambah `isValidReplayReason(value)` dan `normalizeDemoStatus(payload): DemoStatusResponse | null` (memastikan field boolean/number inti valid, menerima `replay_reason === undefined` sebagai `null` agar mock tes lama tetap kompatibel, menormalisasi `cooldown_remaining_seconds` dengan `Math.max(0, Math.ceil(n))`, dan mengembalikan `null` bila payload rusak).
  - Gunakan `normalizeDemoStatus` di `fetchDemoStatus()`.
  - Tambah `extractCooldownRetrySeconds(detail): number` yang membaca `detail.retry_after_seconds` (fallback `10` jika angka positif tidak tersedia namun `code === 'COOLDOWN_ACTIVE'`).
- **`frontend/src/lib/quota.ts` (Baru):**
  - `getReplayReasonCopy(reason: ReplayReason | null | undefined): { title: string; description: string; shortLabel: string }` untuk tepat 3 penyebab (`SESSION_LIMIT_REACHED`, `DAILY_LIMIT_REACHED`, `API_KEY_UNAVAILABLE` + fallback aman).
  - `formatCooldownWaitLabel(seconds: number): string` (mis. `Tunggu 8 dtk`) yang dipakai seragam oleh `WhatIfSimulatorPanel`, `HitlDecisionCard`, dan `HitlRejectForm`.

### Langkah 2: State Global & Wall-Clock Deadline Timer (`DemoSessionContext.tsx`)
- Tambah state & ref penjaga anti-race:
  - `isStatusLoading: boolean` (mulai `true`, menjadi `false` setelah `GET /api/demo/status` awal selesai atau gagal).
  - `cooldownEndsAtMs: number | null` dan `cooldownRemainingSeconds: number` sebagai **satu-satunya sumber kebenaran** hitung mundur (tidak perlu memutasi balik `demoStatus.cooldown_remaining_seconds`).
  - `sessionTokenRef = useRef<string | null>(sessionToken)` (selalu diperbarui sinkron di `activateDemo` & pembersihan token basi) dan `statusRequestSeqRef = useRef(0)` untuk mencegah respons `GET /api/demo/status` mount yang lambat menimpa sesi baru hasil klik *Aktifkan Sesi Demo (1-Klik)*.
- Buat fungsi `applyDemoStatus(nextStatus: DemoStatusResponse)`:
  - Naikkan `statusRequestSeqRef.current += 1` agar request status lama yang masih terbang diabaikan.
  - Set `demoStatus` ke `nextStatus` (dengan `replay_reason: nextStatus.replay_reason ?? null`).
  - Set `cooldownSeconds = Math.max(0, Math.ceil(nextStatus.cooldown_remaining_seconds))`.
  - Jika `cooldownSeconds > 0`, set `cooldownEndsAtMs(Date.now() + cooldownSeconds * 1000)` dan `cooldownRemainingSeconds(cooldownSeconds)`; jika `0`, set `cooldownEndsAtMs(null)` dan `cooldownRemainingSeconds(0)`.
- Buat fungsi `applyCooldownSeconds(seconds: number)`:
  - Naikkan `statusRequestSeqRef.current += 1`.
  - Set `safeSeconds = Math.max(0, Math.ceil(seconds))`, lalu perbarui `cooldownEndsAtMs` dan `cooldownRemainingSeconds` saja (1 sumber kebenaran).
- Satukan seluruh sinkronisasi server ke 1 fungsi `refreshDemoStatus()` (dipanggil oleh `useEffect` mount awal maupun fallback pasca-reset/aksi):
  - Catat `const requestSeq = ++statusRequestSeqRef.current` dan `const requestedToken = sessionTokenRef.current`.
  - Panggil `fetchDemoStatus(requestedToken, apiBaseUrl)` sekali; bila komponen sudah unmount atau `requestSeq !== statusRequestSeqRef.current`, langsung `return` (abaikan respons basi).
  - Jika respons valid: apabila `requestedToken && !status.session_active && sessionTokenRef.current === requestedToken`, bersihkan `SESSION_TOKEN_STORAGE_KEY`, set `sessionTokenRef.current = null`, `setSessionToken(null)`, lalu **tetap panggil `applyDemoStatus(status)`** agar `daily_runs_used` & `replay_mode` publik tidak terhapus.
  - Pada pemanggilan mount awal, akhiri dengan `finally { if (isMounted) setIsStatusLoading(false); }`.
- Buat `useEffect` timer deadline:
  - Aktif hanya saat `cooldownEndsAtMs !== null`.
  - Tiap `1000ms` (atau segera jika sudah lewat), hitung `remaining = Math.max(0, Math.ceil((cooldownEndsAtMs - Date.now()) / 1000))`; saat `remaining <= 0`, set `cooldownEndsAtMs(null)`, `cooldownRemainingSeconds(0)`, dan bersihkan interval.
  - Cleanup `window.clearInterval(intervalId)` wajib berjalan pada unmount atau saat deadline berubah.
- Perbarui `activateDemo()` agar memperbarui `sessionTokenRef.current` secara sinkron dan menerapkan `result.data.status` melalui `applyDemoStatus()` (yang otomatis menaikkan `statusRequestSeqRef.current`).
- Ekspos di `DemoSessionContextValue`: `isStatusLoading`, `cooldownRemainingSeconds`, `applyDemoStatus`, `applyCooldownSeconds`, `refreshDemoStatus`.

### Langkah 3: Komponen Presentasional & Pita Status (`AppShell`, `ReadOnlyBanner`, `QuotaStatusStrip`)
- **`AppShell.tsx`:**
  - Ubah `quotaBadgeLabel` menjadi `demoStatus.replay_mode ? 'REPLAY_MODE' : \`Sesi ${demoStatus.session_runs_used}/${demoStatus.session_runs_limit}\``.
  - Terapkan label ringkas tersebut konsisten di Topbar desktop dan menu drawer seluler (memakai `.ledger-tabular` dan `badge-replay` saat Replay).
- **`ReadOnlyBanner.tsx`:**
  - Tampilkan chip `REPLAY_MODE` (`badge-replay`) di samping badge `READ-ONLY PREVIEW` / `SESI DEMO AKTIF` ketika `demoStatus.replay_mode` bernilai `true`.
  - Perbarui baris metadata menjadi:
    - Saat `isStatusLoading`: `Memuat kuota harian...` (mempertahankan tinggi baris agar zero CLS).
    - Saat siap: `Harian ${demoStatus.daily_runs_used}/${demoStatus.daily_runs_limit} WIB` (plus `Sesi ${demoStatus.session_runs_used}/${demoStatus.session_runs_limit}` saat sesi aktif, atau `Batas sesi: ${demoStatus.session_runs_limit} run` saat pratinjau baca-saja agar tetap harmonis dengan teks awal).
- **`QuotaStatusStrip.tsx` (Baru):**
  - Props murni: `demoStatus`, `isStatusLoading`, `cooldownRemainingSeconds`.
  - Merender strip datar bebas *nested boxes* (`border-y border-border-subtle py-2.5`) dengan `flex-wrap` agar aman di `375px`:
    - Saat `isStatusLoading`: baris teks `Memuat status kuota...` bertinggi tetap.
    - Saat siap: baris metrik sejajar `.ledger-tabular` (`Sesi X/5` & `Harian Y/40 WIB`) + badge status manajerial **`AI Langsung`** (`badge-safe`) atau **`REPLAY_MODE`** (`badge-replay`).
    - Bila `cooldownRemainingSeconds > 0`: baris tenang `bg-amber-50 border-amber-200 text-amber-700` (`aria-live="polite"`) menampilkan `Siap picu lagi dalam X dtk · Approve, Edit, Reset, & Retry tetap aktif.`
    - Bila `demoStatus.replay_mode === true`: kotak informasi tenang Slate Teal (`bg-info-50 border-info-200 text-info-700`, `aria-live="polite"`) berisi `title` & `description` dari `getReplayReasonCopy(demoStatus.replay_reason)`.

### Langkah 4: Pemisahan Cooldown pada Panel Simulator & Kartu HITL
- **`WhatIfSimulatorPanel.tsx`:**
  - Terima props tambahan: `demoStatus`, `isStatusLoading`, `cooldownRemainingSeconds`, `cooldownNotice`.
  - Render `<QuotaStatusStrip />` tepat di bawah subjudul panel.
  - Render `cooldownNotice` (bila ada) dalam kotak tenang `role="status"` (`border-amber-200 bg-amber-50 text-amber-700`).
  - Pisahkan `const isCooldownActive = cooldownRemainingSeconds > 0;`, `const scenarioDisabled = !canMutate || isStreaming || isResetting || isCooldownActive;`, dan `const resetDisabled = !canMutate || isStreaming || isResetting;`!
  - Pada 3 tombol skenario *What-If*, gunakan `disabled={scenarioDisabled}` dan saat `isCooldownActive && !isStreaming` tampilkan `${preset.label} (${formatCooldownWaitLabel(cooldownRemainingSeconds)})` dengan `.ledger-tabular`.
  - Pada tombol **Reset Data Simulasi**, gunakan `disabled={resetDisabled}` (100% bebas cooldown!).
- **`HitlDecisionCard.tsx`:**
  - Terima props tambahan: `cooldownRemainingSeconds: number`, `hitlCooldownNotice: string | null`.
  - Render `hitlCooldownNotice` (bila ada & `effectiveCardMode === 'VIEW'`) dalam kotak tenang `role="status"` (`border-amber-200 bg-amber-50 text-amber-700`).
  - Pada tombol **Hitung Ulang Agen Sekarang** (`STALE_REPLAN_REQUIRED`): `disabled={!canMutate || isBusy || isStreaming || cooldownRemainingSeconds > 0}` dengan label saat cooldown `${formatCooldownWaitLabel(cooldownRemainingSeconds)} untuk Hitung Ulang` (`.ledger-tabular`).
  - Teruskan `cooldownRemainingSeconds` dan `cooldownNotice={hitlCooldownNotice}` ke `HitlRejectForm`.
  - Pastikan tombol **Approve** dan **Edit & Approve** TIDAK menerima `cooldownRemainingSeconds` sebagai syarat `disabled`.
- **`HitlRejectForm.tsx`:**
  - Terima `cooldownRemainingSeconds?: number` dan `cooldownNotice?: string | null`.
  - Hitung `const isRejectCooldownLocked = !isReplanLimitReached && (cooldownRemainingSeconds ?? 0) > 0;` (hanya berlaku untuk penolakan ke-1 dan ke-2; penolakan ke-3 saat `draft.reject_count >= 2` 100% bebas cooldown!).
  - Tambahkan guard `if (!canMutate || isBusy || isRejectCooldownLocked) return;` di awal `handleSubmit` agar submit lewat tombol Enter keyboard juga tertahan aman selama cooldown.
  - Tombol submit menggunakan `disabled={!canMutate || isBusy || isRejectCooldownLocked}` dengan label `${formatCooldownWaitLabel(cooldownRemainingSeconds ?? 0)} untuk Kirim Penolakan` saat terkunci cooldown.
  - Render `cooldownNotice` (bila ada) dalam kotak tenang `role="status"`.
- **`AgentThoughtTracePanel.tsx`:**
  - Tidak ada perubahan pembatasan pada tombol **Lanjutkan dari Checkpoint (Retry)** sehingga tetap 100% bebas cooldown; badge `REPLAY_MODE` sudah sinkron dengan `replayActive || runMode === 'REPLAY_MODE'`.

### Langkah 5: Orkestrasi `CommandPage.tsx`
- Ambil `isStatusLoading`, `cooldownRemainingSeconds`, `applyDemoStatus`, `applyCooldownSeconds`, `refreshDemoStatus` dari `useDemoSession()`.
- Tambah state terfokus: `cooldownNotice: { target: 'WHATIF' | 'HITL'; message: string } | null`.
- Tambah `useEffect`: saat `cooldownRemainingSeconds === 0`, bersihkan `setCooldownNotice(null)` otomatis!
- Tambah 2 helper linear sederhana di dalam `CommandPage`:
  - `syncQuotaAfterTrigger(quotaStatus?: DemoStatusResponse | null)`: jika `quotaStatus` tersedia -> panggil `applyDemoStatus(quotaStatus)`, selain itu -> `void refreshDemoStatus()`.
  - `handleCooldown429(detail, message, target)`: ekstrak `seconds = extractCooldownRetrySeconds(detail)`, panggil `applyCooldownSeconds(seconds)`, dan set `setCooldownNotice({ target, message })`.
- Sambungkan pada 4 handler:
  1. `handleTriggerScenario`: jika `isCooldownActive` return lebih awal; **tunda pembersihan `stepsByIndex`, `failedRunId`, `checkpointStep`, `runMode`, `replayActive` sampai `startResult.ok === true`** (serahkan reset trace ke `startAgentStream`) sehingga bila server membalas `429 COOLDOWN_ACTIVE`, jejak 5 langkah terakhir dan tombol **Retry** tetap utuh. Saat `429 && code === 'COOLDOWN_ACTIVE'` panggil `handleCooldown429(..., 'WHATIF')`; saat sukses panggil `syncQuotaAfterTrigger(startResult.data.quota_status)` sebelum `startAgentStream`.
  2. `handleReplanDraft`: jika `isCooldownActive` return lebih awal; saat `429 && code === 'COOLDOWN_ACTIVE'` panggil `handleCooldown429(..., 'HITL')`; saat sukses panggil `syncQuotaAfterTrigger(result.data.quota_status)`.
  3. `handleRejectDraft`: saat `429 && code === 'COOLDOWN_ACTIVE'` panggil `handleCooldown429(..., 'HITL')`; saat sukses, **hanya** panggil `syncQuotaAfterTrigger(result.data.quota_status)` bila `result.data.quota_status` terisi atau `result.data.replan_run_id` ada (penolakan ke-3 tidak memotong kuota/cooldown).
  4. `handleConfirmReset`: setelah reset sukses, tetap panggil `setReplayActive(false)` agar panel `AgentThoughtTracePanel` kosong konsisten kembali ke `SIAGA` (status global `REPLAY_MODE` tetap tampil di `AppShell`, `ReadOnlyBanner`, dan `QuotaStatusStrip`), serta panggil `void refreshDemoStatus()` agar angka kuota & sisa cooldown dari database tetap sinkron.

### Langkah 6: Pengujian Otomatis (`Vitest`) & Audit Visual Tier 4
- Perbarui `frontend/src/__tests__/helpers/commandMock.ts` agar mendukung `demoStatus`, `demoStatusResponse`, `calls.demoStatus`, serta `quota_status` bersifat **opt-in** khusus tes baru (default tetap `cooldown_remaining_seconds: 0`, `replay_mode: false` agar suite lama `CommandCenter.test.tsx` dan `HitlResilience.test.tsx` 100% aman dari regresi).
- Perbarui 4 mock di `frontend/src/__tests__/App.test.tsx` untuk menangani `/api/demo/status` secara eksplisit, dan cek `NavigationAndDemo.test.tsx` agar seluruh suite eksisting tetap 100% HIJAU.
- Tulis suite baru `frontend/src/__tests__/QuotaAndReplay.test.tsx` (dibuat dulu pada `/project-tdd` Red Phase) mencakup minimal 7 skenario inti:
  1. **Invariant 1 (Public Preview + Stale Token Preservation + Offline Fallback):** Membuka `/` tanpa token memanggil `GET /api/demo/status` 1x dan menampilkan `Harian 12/40 WIB` serta `REPLAY_MODE` jika penuh; token basi dibersihkan tanpa menghapus `Harian 40/40 WIB`; jika `/api/demo/status` gagal/503, halaman tetap render aman `0/5` tanpa crash.
  2. **Invariant 2 (Snapshot Sync + Wall-Clock Countdown + 0 Polling):** Setelah `/what-if` mengembalikan `quota_status` (`session_runs_used: 1`, `daily_runs_used: 15`, `cooldown_remaining_seconds: 10`), counter langsung terbarui ke `Sesi 1/5` dan `Harian 15/40 WIB`, timer berkurang tiap detik sampai `0` (menggunakan fake timers + loncatan `Date.now()` untuk membuktikan bebas drift), dan jumlah panggilan `GET /api/demo/status` tetap konstan (**0 polling per detik**).
  3. **Invariant 3a (Pemisahan Cooldown di Simulator & HITL):** Saat cooldown `8` detik aktif, 3 tombol *What-If*, tombol *Hitung Ulang Agen Sekarang* (`STALE_REPLAN_REQUIRED`), dan submit *Reject* ke-1 (`reject_count: 0`) berstatus `disabled` dengan teks `Tunggu 8 dtk`, sementara **Reset Data Simulasi**, **Approve**, **Edit & Approve**, **Reject ke-3 (`reject_count: 2`)**, dan **Retry SSE** tetap `enabled`.
  4. **Invariant 3b (Sinkronisasi `/replan` & `/reject` + Reset Sync):** Memicu `/replan` dan `/reject` ke-1 menyinkronkan `quota_status`, sedangkan `POST /api/demo/reset` memanggil `refreshDemoStatus()` dan mempertahankan angka kuota serta cooldown aktif.
  5. **Invariant 4 (3 Pesan Alasan Replay Spesifik):** Memverifikasi teks berbeda untuk `SESSION_LIMIT_REACHED`, `DAILY_LIMIT_REACHED`, dan `API_KEY_UNAVAILABLE` lengkap dengan `badge-replay` (Slate Teal) di Topbar & `QuotaStatusStrip`.
  6. **Edge Case `429 COOLDOWN_ACTIVE` + Auto-Clear:** Ketika `/what-if` atau `/replan` menerima HTTP `429 COOLDOWN_ACTIVE` (`detail.retry_after_seconds: 6`), timer langsung tersinkron ke `6` detik, pesan tenang tampil (`role="status"`), lalu pesan otomatis hilang dan tombol kembali `enabled` setelah 6 detik berlalu.

---

## 5. Sisi Gelap, Risiko Regresi, & Mitigasi
- **Dampak Bundle & Dependensi:** `0 KB` dependensi eksternal baru (hanya React built-in `useState`/`useEffect` + ~180 baris TypeScript murni).
- **Biaya Re-render 1 Hz Saat Cooldown:** Selama maksimal 10 detik saat cooldown berjalan, `DemoSessionProvider` me-render ulang konsumen `useDemoSession()` 1 kali per detik. Di DerwiGo konsumen aktif di `/` hanya ~5 komponen ringan tanpa kalkulasi berat di dalam body render, dan `setInterval` berhenti total saat detik `0`.
- **Risiko Fake Timers di `Vitest`:** Penggunaan `vi.useFakeTimers()` bersama `@testing-library/user-event` berpotensi menyebabkan `userEvent.click()` menggantung bila `advanceTimers` tidak dipasang. Mitigasi: gunakan `userEvent.setup({ advanceTimers: vi.advanceTimersByTime })` atau `fireEvent` secara disiplin khusus pada tes timer deadline, lalu selalu pulihkan `vi.useRealTimers()` di `afterEach`.
- **Risiko Regresi Suite Lama:** `App.test.tsx` (asumsi catch-all `/api/health`) dan `NavigationAndDemo.test.tsx` (`getByText(/0\/5/)`) telah diidentifikasi sejak `/design-review` dan dimasukkan ke Langkah 6.

---

## 6. Kriteria Selesai (DoD) & Perintah Verifikasi Tier 1-4
- **Tier 1 (Typecheck & Static Lint):**
  - `Set-Location frontend; npx tsc -p tsconfig.app.json --noEmit` (Exit Code 0)
  - `python .agents/skills/project-review/scripts/finish_lint.py frontend/src` (0 error, 0 warning)
- **Tier 2 (Automated Tests `Vitest`):**
  - `Set-Location frontend; npm test` (Seluruh suite lama + `QuotaAndReplay.test.tsx` 100% HIJAU)
- **Tier 3 (Production Build):**
  - `Set-Location frontend; npm run build` (Exit Code 0)
- **Tier 4 (Visual Regression Gate - Jalur 3 Active Visual UI):**
  - Penpot Visual Contract Gate lulus pada `/project-prototype`.
  - Uji visual Playwright Chromium pada viewport `1280x680`, `768x680`, dan `375x667` memverifikasi: 0 horizontal overflow, kontras WCAG AA, `tabular-nums`, target sentuh mobile `>= 44px`, dan bukti tangkapan layar penuh untuk state Pratinjau Publik, Cooldown Aktif, dan Mode Cadangan Replay.
