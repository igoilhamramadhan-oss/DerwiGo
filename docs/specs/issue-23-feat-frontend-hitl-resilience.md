# [TECH SPEC] [FEAT] Issue #23: Frontend UI Gerbang HITL Lanjutan & Tombol Retry SSE di Layar Komando (/) (E2-S1b)
- **Target GitHub Issue:** #23
- **Branch Terkait:** `feature/issue-23-frontend-hitl-resilience`
- **Traceability (`PRD.md`):** `[Covers: FR-08, FR-09, FR-10, RULE-07, RULE-08, RULE-09, RULE-10]`
- **Arsip Permanen:** `docs/specs/issue-23-feat-frontend-hitl-resilience.md`
- **Prasasti Epik:** `docs/epics/e2-s1-hitl-resilience.md` (Fase 2 dari 2; lanjutan dari `E2-S1a` Issue #20)
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 5 temuan CS50 Pedagogy Plan Review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Menuntaskan **Fase 2 Epik `E2-S1`** ([`docs/epics/e2-s1-hitl-resilience.md`](../epics/e2-s1-hitl-resilience.md)) pada **Layar Komando Terpadu (`/`)** bertema *Warm Culinary Ledger* agar seluruh mekanisme ketahanan gerbang Human-in-the-Loop (HITL) dan pemulihan *checkpoint* SSE dapat digunakan langsung oleh Manajer Operasional dan juri:
1. **Form *Edit & Approve* inline** (ubah kuantitas transfer, kuantitas PO, dan pilihan pemasok) disertai **dialog konfirmasi merah `MANUAL_OVERRIDE`** (`409 OVERRIDE_CONFIRMATION_REQUIRED`) yang merinci 3 pagar risiko lunak dan selisih biaya awal vs baru (`RULE-07`).
2. **Form *Reject* inline** (alasan wajib 3-500 huruf + 3 pilihan cepat koreksi deterministik) dengan batas maksimal **2 kali *re-plan* agen**, serta **penolakan ke-3** yang otomatis membuka form penyesuaian manual + akses langsung ke **Tutup Draf Permanen** (`RULE-08`).
3. **Banner terracotta *Pre-Flight Stale*** (`409 PREFLIGHT_STALE_REPLAN_REQUIRED`) berisi daftar alasan stok/umur simpan basi + tombol 1-klik **"Hitung Ulang Agen Sekarang"** menuju `/api/hitl/{draft_id}/replan` (`RULE-09`).
4. **4 tab filter antrean HITL** (`Semua`, `Menunggu`, `Hitung Ulang`, `Selesai`) dan **tombol *Retry* di panel *Agent Thought Trace*** yang mempertahankan langkah `1..K` tetap hijau serta menyinkronkan status *checkpoint* via `GET /api/agent/runs/{run_id}` saat koneksi SSE terputus (`FR-10`, `RULE-10`).

### Fakta Audit Fisik (`🟢 Verified`)
- **Backend & Database Neon Sudah Siap:** Branch `feature/issue-23-frontend-hitl-resilience` berbasis `main` (`018d70e`, PR #22) dengan `docs/api/openapi.json` (`24 paths, 31 operasi, 31 schemas`) dan `alembic_version = 0002_add_agent_runs` terverifikasi aktif di Neon via MCP PostgreSQL.
- **Kontrak Endpoint Pemasok Riil ([`backend/app/routers/master_data.py`](../../backend/app/routers/master_data.py#L185-L196) & [`master_data_service.py`](../../backend/app/services/master_data_service.py#L604-L658)):** `GET /api/suppliers?ingredient_id=...` mengembalikan `list[SupplierResponse]` dengan harga efektif per bahan dihitung server langsung ke field **`unit_price_idr`** (serta sudah memiliki proteksi error database `503`).
- **Kontrak Error `409` Backend ([`backend/app/services/hitl_service.py`](../../backend/app/services/hitl_service.py)):**
  - `PREFLIGHT_STALE_REPLAN_REQUIRED` (`L422-L433`): `detail = { draft_id, status: "STALE_REPLAN_REQUIRED", reasons: string[] }`.
  - `OVERRIDE_CONFIRMATION_REQUIRED` (`L956-L971`): `detail = { draft_id, risk_reasons: Array<{ code, message }>, original_total_cost_idr, new_total_cost_idr, max_consumable_qty }`.
  - `INSUFFICIENT_DONOR_BATCH_STOCK` (`L911-L925`): `detail = { draft_id, locked_batch_id, requested_qty, available_qty }`.
  - `AGENT_RUN_NOT_RETRYABLE` ([`backend/app/agent.py`](../../backend/app/agent.py#L446-L455)): dikembalikan `409` oleh `POST /api/agent/runs/{run_id}/retry` apabila status run bukan `FAILED`.
- **Celah Klien API ([`frontend/src/types/api.ts`](../../frontend/src/types/api.ts#L45-L53) & [`frontend/src/lib/api.ts`](../../frontend/src/lib/api.ts#L168-L214)):** `ErrorResponsePayload`, `ApiError`, dan `ApiResult<T>` belum meneruskan objek `detail`, serta belum memiliki pembungkus `fetchSuppliers`, `replanHitlDraft`, `editAndApproveHitlDraft`, `rejectHitlDraft`, `fetchAgentRunStatus`, dan `retryAgentRun`.
- **Celah Komponen, Skrip, & Token CSS:**
  - [`frontend/src/components/command/HitlDecisionCard.tsx`](../../frontend/src/components/command/HitlDecisionCard.tsx) (`485` baris) hanya memiliki 3 tab (`Semua`, `Menunggu`, `Disetujui`) dan 1 tombol *Approve* dasar dengan catatan placeholder Epik 1.
  - [`frontend/src/pages/CommandPage.tsx`](../../frontend/src/pages/CommandPage.tsx) (`419` baris) belum menyimpan `activeRunId` / `checkpointStep`, selalu mengosongkan `stepsByIndex` saat membuka stream baru, dan [`frontend/src/components/command/AgentThoughtTracePanel.tsx`](../../frontend/src/components/command/AgentThoughtTracePanel.tsx) (`187` baris) belum merender info *checkpoint* maupun tombol *Retry*.
  - [`frontend/src/index.css`](../../frontend/src/index.css#L20-L56) belum mendaftarkan `--color-amber-100`, `--color-amber-600`, `--color-terracotta-600` pada `@theme inline` maupun aturan cursor `input[type="checkbox"]` / `input:disabled`.
  - [`frontend/package.json`](../../frontend/package.json#L6-L12) memiliki skrip `dev`, `build`, `preview`, `test`, `test:watch` (tidak ada skrip `lint`; pemeriksaan statis Tier 1 menggunakan `npx tsc -p tsconfig.app.json --noEmit` dengan `strict`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch`).
  - [`frontend/src/__tests__/CommandCenter.test.tsx`](../../frontend/src/__tests__/CommandCenter.test.tsx#L318-L320) (`700` baris) memuat 2 assertion lama Epik 1 (*Edit & Approve* / *Reject* belum ada dan label tab `Disetujui`) yang secara sadar berevolusi pada Issue #23.
- **Zero Dependensi Eksternal Baru:** Tidak ada perubahan pada `frontend/package.json` (menggunakan pola dialog *focus trap* + `Escape` native seperti [`WhatIfSimulatorPanel.tsx`](../../frontend/src/components/command/WhatIfSimulatorPanel.tsx#L78-L117)).

---

## 2. Konsensus Arsitektur Terkunci (Dari `/feature-spec`, `/design-review #23`, & CS50 Plan Review)
1. **Keputusan UX Fase 1 (`1A + 2A` & `1A + 2A`):**
   - Form *Edit & Approve* dan *Reject* tampil ***inline* bergantian** di dalam Kartu HITL (hanya 1 mode aktif: `'VIEW' | 'EDIT' | 'REJECT'`).
   - Pelanggaran risiko `409 OVERRIDE_CONFIRMATION_REQUIRED` membuka **dialog merah tegas** (`ManualOverrideDialog.tsx`, `role="alertdialog"`, `aria-modal="true"`, *focus trap*, `Esc`, kembalikan fokus via `submitBtnRef` eksplisit dengan cek `isConnected`) berisi alasan risiko & perbandingan biaya awal vs baru.
   - Form *Reject* memuat input alasan wajib (`3-500` huruf + penghitung), info sisa kesempatan (`Sisa 2/2`, `Sisa 1/2`, atau batas habis), **3 pilihan cepat koreksi opsional** (hindari pemasok ini, hindari cabang donor ini, utamakan pengiriman tercepat), dan pada **penolakan ke-3** otomatis membuka mode `'EDIT'` (atau menutup permanen jika mencentang *"Tutup Draf Permanen"*). Klik *"Tutup Draf Permanen"* di `HitlEditForm` selalu beralih ke `HitlRejectForm` dengan centang `close_permanently` aktif otomatis.
   - Kondisi `STALE_REPLAN_REQUIRED` menampilkan **banner terracotta** + daftar alasan basi + tombol 1-klik **"Hitung Ulang Agen Sekarang"** (dan otomatis mengalihkan `statusFilter` dari `'PENDING_APPROVAL'` ke `'STALE_REPLAN_REQUIRED'` agar kartu tidak lenyap!).
   - Tab antrean menjadi **4 tab ringkas**: `Semua`, `Menunggu` (`PENDING_APPROVAL`), `Hitung Ulang` (`STALE_REPLAN_REQUIRED`), dan `Selesai` (`APPROVED` + `MANUAL_OVERRIDE` + `REJECTED`).
   - Kotak error SSE menampilkan **info langkah *checkpoint* terakhir** (mis. *"Langkah 1-2 tersimpan, lanjut dari langkah 3"*) + tombol **"Lanjutkan dari Checkpoint (Retry)"**.
2. **Keputusan Teknis Fase 2, `/design-review #23`, & Perapian CS50:**
   - **Struktur Komponen & State Ramping:** Pecah 3 sub-komponen modular (`HitlEditForm.tsx`, `ManualOverrideDialog.tsx`, `HitlRejectForm.tsx`) di `frontend/src/components/command/`, sementara orkestrasi SSE & HITL tetap linear di `CommandPage.tsx` memakai 1 state `activeHitlAction: 'APPROVE' | 'EDIT' | 'REJECT' | 'REPLAN' | null` (menggantikan 4 boolean loading) dan 1 state `hitlActionError` yang tampil pada permukaan aktif. Banner mode manual penolakan ke-3 diturunkan langsung dari `activeDraft.reject_count >= 3`.
   - **Masalah 1 (`Opsi 1`):** Perluas `ErrorResponsePayload`, `ApiError`, dan `ApiResult<T>` dengan `detail?: Record<string, unknown> | null` + 2 helper *runtime type guard* defensif (`extractPreflightStaleDetail` & `extractOverrideConfirmationDetail`).
   - **Masalah 2 (`Opsi 1` + Guard 4 Status SSE):** 1 helper SSE bersama di `CommandPage.tsx` (`startAgentStream`) yang melacak `activeRunId` & `checkpointStep`; saat `EventSource.onerror`, sinkronkan seluruh 4 kemungkinan status (`INTERRUPTED_HITL`, `FAILED`, `RUNNING`/`PENDING`, atau fetch gagal) via `GET /api/agent/runs/{run_id}` *sebelum* menonaktifkan `isStreaming` (dijaga `activeRunIdRef` + `isMountedRef`); saat *Retry*, panggil `POST /api/agent/runs/{run_id}/retry` dengan `preservePreviousSteps = true` agar langkah `1..K` tetap hijau (dan bila membalas `409 AGENT_RUN_NOT_RETRYABLE`, panggil ulang `fetchAgentRunStatus` agar pulih otomatis).
   - **Masalah 3 (`Opsi 1` + Opsi A Pemasok):** *Fresh fetch* `GET /api/suppliers?ingredient_id=...` -> `SupplierResponse[]` (harga dari **`unit_price_idr`**) langsung di dalam `HitlEditForm.tsx` tiap form dibuka (+ *cancellation guard*, opsi eksplisit `<option value="">Pilih pemasok PO...</option>`, cadangan pemasok bawaan & tombol *"Muat Ulang Daftar Pemasok"*), `key={activeDraft.draft_id}`, serta reset mode ke `'VIEW'` saat pindah draf.
   - **Masalah 4 (`Opsi 1`):** Lengkapi `@theme inline` (`--color-amber-100`, `--color-amber-600`, `--color-terracotta-600`) & cursor checkbox di `frontend/src/index.css`; perbarui 2 assertion evolusi Epik 1 di `CommandCenter.test.tsx`; ekstrak fixture mock bersama ke `frontend/src/__tests__/helpers/commandMock.ts`; buat suite baru `frontend/src/__tests__/HitlResilience.test.tsx`.

---

## 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & *Visual Contract Gate*)

> **Kalibrasi `antislop` (Mode `DURING` - Session Override):**
> *Design Read:* Layar Komando Operasional & Gerbang Keputusan HITL untuk Manajer Operasional & Juri Lomba, gaya *Warm Culinary Ledger* (Light Mode tunggal sesuai `.agents/rules/DESIGN.md` §2 sebagai *override* resmi `R-21/R-37`), dial **`ENERGY 1 / RHYTHM 2 / MOTION 1`**. Seluruh copy UI wajib bebas karakter em dash (`R-02`), memakai label tombol spesifik (`R-15`), kontras teks WCAG AA `>= 4.5:1` (`R-25`), tap target mobile `>= 44px` (`R-03`), keyboard + focus trap + `Esc` (`R-32`), dan `cursor: pointer`/`not-allowed` (`R-39`).

### 1. Daftar Field Data yang Sah Tampil
- **Tab Filter Kartu HITL (`HitlDecisionCard`):** `Semua (N)`, `Menunggu (N)` (`PENDING_APPROVAL`), `Hitung Ulang (N)` (`STALE_REPLAN_REQUIRED`), `Selesai (N)` (`APPROVED` | `MANUAL_OVERRIDE` | `REJECTED`).
- **Banner *Pre-Flight Stale* (`HitlDecisionCard`):** Pesan ringkas server (`message`), daftar poin `reasons[]` (mis. transaksi POS baru pasca-snapshot atau sisa umur simpan donor `<= 12` jam), serta `snapshot_timestamp` monospace pada kartu.
- **Footer Aksi Kartu `PENDING_APPROVAL` (`HitlDecisionCard`):** Info sisa kesempatan *re-plan* (`Sisa hitung ulang agen: X/2` atau `Batas hitung ulang agen 2/2 habis`), ditambah 3 tombol aksi (`Sahkan Keputusan (Approve)`, `Edit & Approve`, `Reject`).
- **Form *Edit & Approve* Inline (`HitlEditForm`):**
  - Input angka `Kuantitas Transfer FEFO` (`proposed_transfer_qty`, satuan `draft.ingredient_unit`, terkunci `0` + catatan bantuan bila `locked_batch_id === null`, batas referensi `locked_batch_id` & `source_branch_name`).
  - Input angka `Kuantitas PO Pemasok` (`proposed_po_qty`, satuan `draft.ingredient_unit`).
  - Dropdown `Pemasok PO` (`proposed_supplier_id`), selalu diawali opsi `<option value="">Pilih pemasok PO...</option>`, diisi dari `SupplierResponse[]` (`GET /api/suppliers?ingredient_id=...`): `name`, `tier`, **`unit_price_idr`** (`.ledger-tabular`), `moq_qty`, dan `lead_time_hours` jam; fallback ke pemasok bawaan draf bila fetch gagal.
  - Banner pemberitahuan otomatis diturunkan dari `draft.reject_count >= 3` (*"Batas 2x hitung ulang agen telah habis. Sesuaikan angka pengadaan secara manual di bawah ini, atau pilih Tutup Draf Permanen."*).
- **Dialog Konfirmasi Merah `MANUAL_OVERRIDE` (`ManualOverrideDialog`):**
  - Lencana `KONFIRMASI MANUAL OVERRIDE` (`badge-override`), judul tegas *"Angka ubahan melewati batas risiko pengadaan"*.
  - Daftar poin `risk_reasons[]` (`code` + `message` dari backend: `WASTE_SHELF_LIFE_EXCEEDED`, `PO_BELOW_MOQ`, `BUDGET_EXCEEDED`).
  - Ringkasan perbandingan angka (`.ledger-tabular`): **Estimasi Biaya Awal** (`original_total_cost_idr`), **Estimasi Biaya Baru** (`new_total_cost_idr`), selisih biaya (`+Rp ...`), serta **Batas Konsumsi Aman** (`max_consumable_qty`, bila `> 0`).
  - Catatan kepatuhan: *"Jika dilanjutkan, keputusan akan disahkan dengan cap `MANUAL_OVERRIDE` di Audit Log."*
- **Form *Reject* Inline (`HitlRejectForm`):**
  - Indikator kesempatan penolakan (`Penolakan ke-1 dari 2 hitung ulang`, `Penolakan ke-2 dari 2 hitung ulang`, atau `Penolakan ke-3: batas hitung ulang agen habis`).
  - Textarea `Alasan Koreksi (Wajib)` (`reject_reason`, `3-500` huruf) + penghitung karakter `.ledger-tabular` (`N/500`).
  - Pada penolakan ke-1 & ke-2 (`draft.reject_count < 2`): 3 centang pilihan cepat opsional:
    1. *"Hindari pemasok ini (`proposed_supplier_name`)"* *(tampil hanya jika `draft.proposed_supplier_id` ada)*.
    2. *"Hindari cabang donor ini (`source_branch_name`)"* *(tampil hanya jika `draft.source_branch_id` ada)*.
    3. *"Utamakan pemasok dengan pengiriman tercepat"* (`prefer_fastest_lead_time`).
  - Pada penolakan ke-3+ (`draft.reject_count >= 2`): 1 centang opsional *"Tutup draf ini secara permanen (tanpa membuat pesanan/transfer)"* (`close_permanently`).
- **Kotak Pemulihan *Retry* di *Agent Thought Trace* (`AgentThoughtTracePanel`):**
  - Pesan gagal manusiawi (`streamError`), label status *checkpoint* tersimpan (`.ledger-tabular`, mis. *"Checkpoint tersimpan: langkah 1-2 aman, siap lanjut dari langkah 3"* atau *"Belum ada langkah selesai, siap mulai ulang dari langkah 1"*), dan tombol **"Lanjutkan dari Checkpoint (Retry)"**.

### 2. Daftar Tombol Aksi & Handler / Endpoint Tujuan
| Tombol Aksi | Komponen | Handler / Endpoint Tujuan | Kondisi `disabled` |
| :--- | :--- | :--- | :--- |
| **Tab Filter (`Semua` / `Menunggu` / `Hitung Ulang` / `Selesai`)** | `HitlDecisionCard` | `onFilterChange` -> state `statusFilter` (client-side) | Tidak pernah |
| **Sahkan Keputusan (Approve)** | `HitlDecisionCard` | `POST /api/hitl/{draft_id}/approve` (200 atau 409 Stale -> pindah tab `Hitung Ulang`) | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Edit & Approve** *(buka form)* | `HitlDecisionCard` | Set `cardMode = 'EDIT'` & bersihkan `hitlActionError` | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Reject** *(buka form)* | `HitlDecisionCard` | Set `cardMode = 'REJECT'` & bersihkan `hitlActionError` | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Hitung Ulang Agen Sekarang** *(banner Stale)* | `HitlDecisionCard` | `POST /api/hitl/{draft_id}/replan` -> buka SSE stream baru | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Simpan & Sahkan Perubahan** *(form Edit)* | `HitlEditForm` | Validasi klien -> `POST /api/hitl/{draft_id}/edit-approve` (`confirm_override: false`) | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Muat Ulang Daftar Pemasok** *(saat fetch katalog gagal)* | `HitlEditForm` | Ulang `GET /api/suppliers?ingredient_id=...` | `isLoadingSuppliers` |
| **Batal** *(form Edit / Reject)* | `HitlEditForm` / `HitlRejectForm` | Set `cardMode = 'VIEW'` & bersihkan `hitlActionError` | `isBusy` |
| **Tetap Sahkan (Manual Override)** *(dialog merah)* | `ManualOverrideDialog` | `POST /api/hitl/{draft_id}/edit-approve` (`confirm_override: true`) | `isBusy` |
| **Batal** *(dialog merah / tombol `Esc`)* | `ManualOverrideDialog` | Tutup dialog tanpa mutasi & kembalikan fokus ke `submitBtnRef` (bila `isConnected`) | `isBusy` |
| **Kirim Penolakan & Hitung Ulang** *(atau **Lanjut ke Penyesuaian Manual** / **Tutup Draf Permanen**)* | `HitlRejectForm` | Validasi klien (`3-500` huruf) -> `POST /api/hitl/{draft_id}/reject` -> SSE baru (ke-1/2), auto-buka `'EDIT'` (ke-3), atau `REJECTED` + pindah tab `Semua` (`close_permanently`) | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Tutup Draf Permanen** *(pada mode manual `reject_count >= 3` di `HitlEditForm`)* | `HitlEditForm` | Selalu alihkan `cardMode = 'REJECT'` dengan `initialClosePermanently = true` agar Manajer mengisi/mengonfirmasi alasan penutupan (`3-500` huruf) | `!canMutate \|\| isBusy \|\| isStreaming` |
| **Lanjutkan dari Checkpoint (Retry)** | `AgentThoughtTracePanel` | `POST /api/agent/runs/{run_id}/retry` -> buka SSE (`preservePreviousSteps: true`); jika `409 AGENT_RUN_NOT_RETRYABLE`, sinkronkan via `GET /api/agent/runs/{run_id}` | `!canMutate \|\| isStreaming \|\| isRetrying \|\| !failedRunId` |

*(Keterangan: `canMutate = demoStatus.session_active && role === 'MANAGER'`; `isBusy = activeHitlAction !== null`.)*

### 3. Spesifikasi 5 State Wajib (`DESIGN.md` §7)
1. **Default:** Kartu HITL menampilkan 4 tab ringkas dengan jumlah akurat, blok perbandingan Transfer FEFO vs PO, dan 3 tombol aksi sejajar (stacked vertikal rapi di mobile `375px`). Form Edit & Reject tertutup sampai diklik.
2. **Loading:**
   - Saat memuat daftar pemasok di `HitlEditForm`: teks inline *"Memuat daftar pemasok..."* sementara pemasok bawaan tetap terpilih.
   - Saat `activeHitlAction !== null` atau `isRetrying`: tombol aktif menampilkan label progres eksplisit (*"Mengesahkan..."*, *"Menyimpan perubahan..."*, *"Mengesahkan Override..."*, *"Mengirim penolakan..."*, *"Memulai hitung ulang..."*, *"Melanjutkan dari checkpoint..."*) dan seluruh aksi lain terkunci.
3. **Empty:**
   - Tab `Hitung Ulang` kosong: *"Tidak ada draf yang memerlukan hitung ulang Pre-Flight."*
   - Tab `Selesai` kosong: *"Belum ada keputusan HITL yang selesai diproses pada sesi ini."*
   - Draf tanpa `locked_batch_id`: input transfer terkunci `0` dengan keterangan konkret *"Tidak ada batch donor terkunci pada draf ini; penyesuaian berlaku pada PO pemasok."*
4. **Error / Timeout:**
   - Validasi form klien (inline `role="alert"`): menolak `transfer + po <= 0`, angka negatif, pemasok kosong saat `po > 0`, atau alasan Reject `< 3` huruf tanpa memanggil API.
   - Error `409 PREFLIGHT_STALE_REPLAN_REQUIRED`: alihkan tab bila sebelumnya `Menunggu` ke `Hitung Ulang`, tampilkan banner terracotta (`bg-terracotta-50 border-terracotta-200 text-terracotta-700`) berisi alasan basi + tombol **"Hitung Ulang Agen Sekarang"**.
   - Error `409 OVERRIDE_CONFIRMATION_REQUIRED`: membuka `ManualOverrideDialog` crimson (`role="alertdialog"`).
   - Error `409 INSUFFICIENT_DONOR_BATCH_STOCK` / `401` / `503`: kotak crimson lembut (`bg-danger-50 border-danger-200 text-danger-700`) tampil hanya pada permukaan aktif (di dalam dialog jika dialog terbuka, jika tidak pada form aktif atau kartu).
   - Error / Putus SSE: kotak crimson di `AgentThoughtTracePanel` berisi info *checkpoint* tersimpan + tombol **"Lanjutkan dari Checkpoint (Retry)"** (atau pulih otomatis memuat Kartu HITL bila `GET /api/agent/runs/{run_id}` mendeteksi `INTERRUPTED_HITL`).
5. **Focus / Disabled:**
   - Seluruh kontrol memakai `.ledger-focus-ring`, `cursor: pointer` saat aktif, dan `cursor: not-allowed` saat `disabled`.
   - `ManualOverrideDialog` wajib menerapkan *focus trap* (`Tab`/`Shift+Tab`), penutupan `Escape`, dan pengembalian fokus ke `submitBtnRef` eksplisit (`if (el?.isConnected && !el.disabled) el.focus()`).
   - Saat *read-only preview* atau *Kepala Dapur*: tombol **Approve**, **Edit & Approve**, **Reject**, **Hitung Ulang Agen Sekarang**, dan **Retry** tampil `disabled` dengan keterangan ramah.

### 4. *Visual Scope Lock* (Larangan Penambahan Sepihak di `/prototype` maupun `/execute`)
- **DILARANG** menambahkan kontrol/indikator pembatas kuota `Q1` baru (5 run/sesi, cooldown 10s, 40 run/hari) di luar yang sudah ada di topbar (masuk tiket `E3-S1`).
- **DILARANG** menambahkan form *What-If Kustom* atau mengubah 3 tombol preset *What-If* eksisting di `WhatIfSimulatorPanel.tsx`.
- **DILARANG** menambahkan *Dark Mode toggle*, library modal/komponen eksternal baru, emoji dekoratif di copy UI, atau warna hex di luar `design-tokens.css`.
- **DILARANG** menyentuh berkas `backend/`, `docs/api/openapi.json`, `frontend/package.json`, `AppShell.tsx`, `InventoryPage.tsx`, `LogisticsPage.tsx`, atau `AuditLogsPage.tsx`.

### 5. Prototype Manifest (*Anti-Orphaned Prototype* - Fase 4 `/prototype`)
- **Status Visual Contract Gate:** `✅ VISUAL CONTRACT: PASS` *(diverifikasi live Penpot MCP 2026-12-30)*
- **File & Halaman Penpot:** `DerwiGo` -> `E2-S1b - Gerbang HITL Lanjutan & Retry SSE` ([Tautan Penpot](https://design.penpot.app/?screen=workspace&team-id=51f2d744-23b9-8138-8008-f14c1806283c&file-id=af0d4999-2a12-80e9-8009-2bdb0027ee25&page-id=62e3730e-29a3-800e-8009-2cea19de828d))
- **Daftar 7 Board / Frame (`Satu Frame = Satu State`):**
  1. `01 - Desktop Kartu HITL 3 Aksi` (`1280 x 1025`, ID `62e3730e-29a3-800e-8009-2cea1a0f1d1d`)
  2. `02 - Desktop Edit & Approve Inline` (`1280 x 1058`, ID `62e3730e-29a3-800e-8009-2cea252682ba`)
  3. `03 - Desktop Dialog MANUAL_OVERRIDE` (`1280 x 900`, ID `62e3730e-29a3-800e-8009-2cea34ae3743`)
  4. `04 - Desktop Reject & 3 Filter Cepat` (`1280 x 1148`, ID `62e3730e-29a3-800e-8009-2cea6120f294`)
  5. `05 - Desktop Penolakan ke-3 (Mode Manual)` (`1280 x 1137`, ID `62e3730e-29a3-800e-8009-2cea75be792f`)
  6. `06 - Desktop Stale Banner & Retry SSE` (`1280 x 1173`, ID `62e3730e-29a3-800e-8009-2cea9129105e`)
  7. `07 - Mobile Responsive Stack (375px)` (`375 x 2237`, ID `62e3730e-29a3-800e-8009-2ceaace428fd`)
- **Daftar Play Flow Aktif (`2` Flow):**
  1. `Demo HITL Lanjutan & Ketahanan (Desktop)` -> mulai dari Frame `01`
  2. `Mobile HITL Responsive (375px)` -> mulai dari Frame `07`
- **Cakupan Interaksi & Reachability (`🟢 Verified`):** `23 wired, 0 missing`, `0 broken edges`, `0 unreachable boards` (`7/7` frame terjangkau), `0 containment violations`, `0 rogue hex colors`.
- **Rekonsiliasi Konstanta Backend (`🟢 Verified`):** `12/12` konstanta cocok verbatim dengan `backend/app/seed.py`, `backend/app/services/hitl_service.py`, dan `backend/app/tools.py` (`Rp 218.300/kg`, `Rp 1.116.500`, `Rp 2.208.000`, `BATCH-B-SLM-01`, ambang `12 jam`, `3-500 huruf`, `2/2`, serta 5 nama resmi `TOOL_SEQUENCE`).
- **Pengecualian `[PROTOTYPE-ONLY]`:** Tidak ada (`0` kontrol dummy non-kontrak; seluruh elemen visual 100% bagian dari kontrak produksi Issue #23).
- **Kalibrasi `antislop` (Mode `DURING`):** `0` em dash (`R-02`), `0` copy leak, `0` state mixing, palet 100% token `design-tokens.css`, dial `ENERGY 1 / RHYTHM 2 / MOTION 1`, tap target mobile `>= 44px` (`R-03`).

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* & Kompromi)
- **Zero Dependensi Eksternal Baru (`0 KB` Tambahan Paket):** Fokus dialog merah ditulis native seperti `WhatIfSimulatorPanel.tsx`; hemat bundle, namun kita harus menggunakan `submitBtnRef` eksplisit (bukan sekadar `document.activeElement`) agar pemulihan fokus tetap bekerja setelah tombol submit sempat `disabled`.
- **Panjang `CommandPage.tsx` Bertambah (~510-540 Baris):** Sengaja tidak mengekstrak *custom hook* prematur (profil `academic` KISS) karena alur HITL + SSE hanya dipakai oleh `/`, namun penyatuan `activeHitlAction` + `hitlActionError` menjaga jumlah *state* & *props* tetap ramping.
- **Fresh Fetch Daftar Pemasok Per Buka Form:** Menjamin daftar pemasok & `unit_price_idr` selalu sinkron setelah CRUD `/inventory` atau *Demo Reset* tanpa kode cache, dengan biaya 1 panggilan `GET /api/suppliers?ingredient_id=...` ringan tiap kali form Edit dibuka ulang.
- **Ekspansi Terkendali Blast Radius (+3 Berkas Pendukung dari `/design-review #23`):** Menambah `frontend/src/index.css`, `frontend/src/__tests__/helpers/commandMock.ts`, dan `frontend/src/__tests__/HitlResilience.test.tsx` agar `CommandCenter.test.tsx` tidak membengkak ke 1.300+ baris.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi (7 Berkas)
- `frontend/src/index.css` - daftarkan `--color-amber-100`, `--color-amber-600`, `--color-terracotta-600` di `@theme inline` dan aturan cursor `input[type="checkbox"]:not(:disabled)`, `label[for]`, `input:disabled`.
- `frontend/src/types/api.ts` - tambahkan `detail?: Record<string, unknown> | null` di `ErrorResponsePayload` & `ApiResult<T>`, ditambah tipe `SupplierTier`, `SupplierResponse`, `AgentRunStatus`, `AgentRunStatusResponse`, `HitlEditApproveRequest`, `HitlRejectRequest`, `HitlRejectResponse`, `OverrideRiskReason`, `OverrideConfirmationDetail`, `PreflightStaleDetail`.
- `frontend/src/lib/api.ts` - perluas `ApiError`, `parseErrorResponse`, & `parseErrorResult` membawa `detail`; tambahkan 2 *type guard* (`extractPreflightStaleDetail`, `extractOverrideConfirmationDetail`) dan 6 fungsi API (`fetchSuppliers`, `replanHitlDraft`, `editAndApproveHitlDraft`, `rejectHitlDraft`, `fetchAgentRunStatus`, `retryAgentRun`).
- `frontend/src/components/command/HitlDecisionCard.tsx` - ubah ke 4 tab ringkas (`ALL`, `PENDING_APPROVAL`, `STALE_REPLAN_REQUIRED`, `COMPLETED`), tampilkan banner terracotta *Pre-Flight Stale* + tombol *"Hitung Ulang Agen Sekarang"*, 3 tombol footer aksi bergantian (`Approve`, `Edit & Approve`, `Reject`), integrasi `HitlEditForm` / `HitlRejectForm` / `ManualOverrideDialog` (meneruskan `submitBtnRef`), turunkan banner manual ke-3 dari `activeDraft.reject_count >= 3`, serta reset mode `'VIEW'` saat pindah draf.
- `frontend/src/components/command/AgentThoughtTracePanel.tsx` - tampilkan informasi langkah *checkpoint* terakhir pada kotak error crimson serta tombol **"Lanjutkan dari Checkpoint (Retry)"** (terkunci saat `!canMutate`, `isStreaming`, `isRetrying`, atau `!canRetry`).
- `frontend/src/pages/CommandPage.tsx` - simpan `activeRunId` & `checkpointStep` (+ `activeRunIdRef`), 1 state union `activeHitlAction`, 1 state `hitlActionError`, 1 helper SSE `startAgentStream(start, { preservePreviousSteps })`, sinkronkan 4 status pada `EventSource.onerror` via `fetchAgentRunStatus`, alihkan `statusFilter` otomatis saat `STALE` / `REJECTED` dari tab `Menunggu`, dan sambungkan handler `handleReplanDraft`, `handleEditApproveDraft`, `handleRejectDraft`, `handleRetryRun`.
- `frontend/src/__tests__/CommandCenter.test.tsx` - pindahkan helper mock ke `helpers/commandMock.ts` dan perbarui tepat 2 assertion yang berevolusi dari Epik 1 (tombol Edit/Reject kini muncul; 4 tab `Semua`, `Menunggu`, `Hitung Ulang`, `Selesai`) sambil mempertahankan 100% uji regresi Epik 1.

### Berkas Baru yang Dibuat (5 Berkas)
- `frontend/src/components/command/HitlEditForm.tsx` - form *inline* *Edit & Approve* dengan *fresh fetch* `fetchSuppliers(ingredientId)` (`SupplierResponse.unit_price_idr`), `<option value="">Pilih pemasok PO...</option>`, *cancellation guard*, fallback pemasok bawaan, validasi sisi klien, `submitBtnRef`, dan tombol *"Tutup Draf Permanen"* saat `draft.reject_count >= 3`.
- `frontend/src/components/command/ManualOverrideDialog.tsx` - dialog konfirmasi merah aksesibel (`role="alertdialog"`, `aria-modal="true"`, *focus trap*, `Esc`, kembalikan fokus ke `returnFocusRef` bila `isConnected`) merinci risiko & selisih biaya.
- `frontend/src/components/command/HitlRejectForm.tsx` - form *inline* *Reject* dengan penghitung 3-500 huruf, indikator `X/2`, 3 pilihan cepat koreksi kondisional, dan centang *Tutup Draf Permanen* pada `draft.reject_count >= 2` (dapat diinisialisasi via `initialClosePermanently`).
- `frontend/src/__tests__/helpers/commandMock.ts` - fixture bersama (`MockEventSource`, `makeBranches`, `makeHitlDraft`, `makeSuppliers`, `createCommandFetchMock` diperluas untuk seluruh rute `E2-S1a` dengan format `SupplierResponse.unit_price_idr` yang 100% identik dengan FastAPI).
- `frontend/src/__tests__/HitlResilience.test.tsx` - suite uji `Vitest` + RTL khusus Issue #23 (seluruh 4 *Invariant* & edge case).

### Scope OUT (Dilarang Disentuh pada Issue #23)
- Seluruh `backend/`, `docs/api/openapi.json`, `frontend/package.json`, `frontend/src/App.tsx`, `frontend/src/context/DemoSessionContext.tsx`, `frontend/src/components/AppShell.tsx`, `frontend/src/components/ReadOnlyBanner.tsx`, `frontend/src/components/command/BranchHealthGrid.tsx`, `frontend/src/components/command/WhatIfSimulatorPanel.tsx`, serta halaman `/inventory`, `/logistics`, dan `/audit-logs`.

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita lengkapi dulu **stempel warna & kamus tipe + kabel API `detail`** (`index.css`, `types/api.ts`, `lib/api.ts`), rakit **3 meja kerja modular** (`HitlEditForm`, `ManualOverrideDialog`, `HitlRejectForm`), pasangkan ke **papan Kartu HITL & panel *Thought Trace***, sambungkan ke **orkestrator linear `CommandPage.tsx`**, lalu kunci dengan **suite `Vitest` & uji visual Playwright Tier 4**.

### Langkah 1 - Token CSS, Kontrak Tipe, & Klien API (`index.css`, `types/api.ts`, `lib/api.ts`)
1. **`frontend/src/index.css`:** Daftarkan `--color-amber-100`, `--color-amber-600`, dan `--color-terracotta-600` pada `@theme inline`, lalu tambahkan `input[type="checkbox"]:not(:disabled)` dan `label[for]` ke `cursor: pointer` serta `input:disabled` ke `cursor: not-allowed`.
2. **`frontend/src/types/api.ts`:**
   - Tambahkan `detail?: Record<string, unknown> | null` pada `ErrorResponsePayload` dan cabang error `ApiResult<T>`.
   - Tambahkan tipe 100% selaras `backend/app/schemas.py` & `docs/api/openapi.json`: `SupplierTier`, `SupplierResponse`, `AgentRunStatus`, `AgentRunStatusResponse`, `HitlEditApproveRequest`, `HitlRejectRequest`, `HitlRejectResponse`, `OverrideRiskReason`, `OverrideConfirmationDetail`, `PreflightStaleDetail`.
3. **`frontend/src/lib/api.ts`:**
   - Perluas `ApiError` menyimpan `readonly detail?: Record<string, unknown> | null`, perbarui `parseErrorResponse` untuk meneruskan `payload.detail` bila berbentuk objek non-null non-array, dan perbarui `parseErrorResult` agar menyertakan `detail: err.detail`.
   - Tulis 2 helper *runtime type guard* defensif:
     - `extractPreflightStaleDetail(detail, fallbackDraftId)` -> memvalidasi `reasons: string[]` secara aman.
     - `extractOverrideConfirmationDetail(detail, fallbackDraftId)` -> memvalidasi `risk_reasons: OverrideRiskReason[]`, `original_total_cost_idr`, `new_total_cost_idr`, dan `max_consumable_qty`.
   - Implementasikan 6 fungsi klien dengan `ACTION_TIMEOUT_MS` / `HEALTH_TIMEOUT_MS` & `buildAuthHeaders`:
     - `fetchSuppliers(ingredientId?, baseUrl?)` -> `GET /api/suppliers?ingredient_id=...` (mengembalikan `ApiResult<SupplierResponse[]>`)
     - `replanHitlDraft(draftId, sessionToken, baseUrl?)` -> `POST /api/hitl/{draft_id}/replan`
     - `editAndApproveHitlDraft(draftId, payload, sessionToken, baseUrl?)` -> `POST /api/hitl/{draft_id}/edit-approve`
     - `rejectHitlDraft(draftId, payload, sessionToken, baseUrl?)` -> `POST /api/hitl/{draft_id}/reject`
     - `fetchAgentRunStatus(runId, baseUrl?)` -> `GET /api/agent/runs/{run_id}`
     - `retryAgentRun(runId, sessionToken, baseUrl?)` -> `POST /api/agent/runs/{run_id}/retry`

### Langkah 2 - 3 Sub-Komponen Modular (`HitlEditForm.tsx`, `ManualOverrideDialog.tsx`, `HitlRejectForm.tsx`)
1. **`frontend/src/components/command/HitlEditForm.tsx`:**
   - Menerima `draft`, `canMutate`, `isBusy`, `isSubmitting`, `serverError`, `submitBtnRef`, `onSubmitEdit(payload)`, `onOpenClosePermanently`, `onCancel`.
   - State lokal: `transferQtyInput`, `poQtyInput`, `selectedSupplierId`, `validationError`, `suppliers: SupplierResponse[]`, `suppliersStatus` (`'loading' | 'ready' | 'error'`), `suppliersError`, dan `reloadNonce` untuk tombol *"Muat Ulang Daftar Pemasok"*.
   - `useEffect` memanggil `fetchSuppliers(draft.ingredient_id)` dengan flag `let cancelled = false`; dropdown selalu diawali `<option value="">Pilih pemasok PO...</option>`, menampilkan `supplier.name`, `supplier.tier`, `formatIdr(supplier.unit_price_idr)`, `moq_qty`, dan `lead_time_hours` jam, serta menyertakan pemasok bawaan draf (`draft.proposed_supplier_id`) sebagai cadangan selama loading atau bila gagal.
   - Validasi klien sebelum submit: non-negatif, `transfer + po > 0`, `po > 0 => selectedSupplierId !== ''`, dan bila `!draft.locked_batch_id` input transfer dikunci `0` (`disabled`) disertai catatan penjelasan.
   - Jika `draft.reject_count >= 3`: tampilkan kotak info amber singkat + tombol sekunder **"Tutup Draf Permanen"** yang memanggil `onOpenClosePermanently()` (beralih ke `HitlRejectForm` dengan centang `close_permanently` aktif otomatis).
2. **`frontend/src/components/command/ManualOverrideDialog.tsx`:**
   - Mengadopsi pola aksesibilitas terbukti di `WhatIfSimulatorPanel.tsx`: `role="alertdialog"`, `aria-modal="true"`, `aria-labelledby`, *focus trap* `Tab`/`Shift+Tab` di antara tombol Batal & Konfirmasi, penutupan via `Escape` (jika `!isSubmitting`), dan pemulihan fokus ke `returnFocusRef.current` (dengan cek `isConnected && !disabled` setelah 1 tick).
   - Menampilkan daftar `risk_reasons[]`, blok perbandingan 2 kolom **Biaya Awal** vs **Biaya Baru** + delta (`formatIdr`, `.ledger-tabular`), batas konsumsi aman (`formatQty`, bila `> 0`), error server bila percobaan ulang gagal, serta 2 tombol: **Batal** dan **Tetap Sahkan (Manual Override)** (`bg-danger-600 text-white`).
3. **`frontend/src/components/command/HitlRejectForm.tsx`:**
   - Menerima `draft`, `canMutate`, `isBusy`, `isSubmitting`, `serverError`, `initialClosePermanently`, `onSubmitReject(payload)`, `onCancel`.
   - State lokal: `rejectReason`, `avoidSupplier`, `avoidSourceBranch`, `preferFastestLeadTime`, `closePermanently` (diinisialisasi dari `initialClosePermanently`), `validationError`.
   - Menampilkan indikator sisa kesempatan (`draft.reject_count === 0` -> *"Sisa 2/2 kesempatan hitung ulang agen"*, `=== 1` -> *"Sisa 1/2 kesempatan hitung ulang agen"*, `>= 2` -> *"Batas 2/2 hitung ulang agen habis"*).
   - Validasi klien: `rejectReason.trim().length < 3` atau `> 500` menampilkan `role="alert"` inline tanpa memanggil server.
   - Saat `draft.reject_count < 2`: tampilkan 3 checkbox pilihan cepat koreksi (hanya merender opsi pemasok bila `draft.proposed_supplier_id` ada dan opsi cabang donor bila `draft.source_branch_id` ada).
   - Saat `draft.reject_count >= 2`: sembunyikan 3 filter *re-plan* dan tampilkan checkbox *"Tutup draf ini secara permanen (tanpa membuat pesanan/transfer)"*; label tombol kirim menyesuaikan (*"Tutup Draf Permanen"* vs *"Lanjut ke Penyesuaian Manual"*).

### Langkah 3 - Pembaruan `HitlDecisionCard.tsx` & `AgentThoughtTracePanel.tsx`
1. **`frontend/src/components/command/HitlDecisionCard.tsx`:**
   - Perluas `HitlStatusFilter` menjadi `'ALL' | 'PENDING_APPROVAL' | 'STALE_REPLAN_REQUIRED' | 'COMPLETED'` dengan 4 tab ringkas: `Semua (N)`, `Menunggu (N)`, `Hitung Ulang (N)`, dan `Selesai (N)` (mencakup `APPROVED`, `MANUAL_OVERRIDE`, `REJECTED`).
   - Terima `activeHitlAction` (`'APPROVE' | 'EDIT' | 'REJECT' | 'REPLAN' | null`) dan `hitlActionError` tunggal dari `CommandPage` (`isBusy = activeHitlAction !== null`), serta kelola state lokal ringkas `cardMode: 'VIEW' | 'EDIT' | 'REJECT'`, `initialRejectClosePermanently`, dan `editSubmitBtnRef` (diteruskan ke `HitlEditForm` & `ManualOverrideDialog`). Reset `cardMode` ke `'VIEW'` setiap `activeDraft?.draft_id` berubah atau saat status bukan `PENDING_APPROVAL`.
   - Saat `activeDraft.status === 'STALE_REPLAN_REQUIRED'`: tampilkan **banner terracotta** berisi daftar `staleReasons` (atau keterangan standar draf basi bila dimuat dari antrean) + tombol 1-klik **"Hitung Ulang Agen Sekarang"** (memanggil `onReplanDraft(activeDraft.draft_id)`).
   - Saat `activeDraft.status === 'PENDING_APPROVAL'`:
     - Pada mode `'VIEW'`: tampilkan 3 tombol aksi (`Sahkan Keputusan (Approve)` emerald, `Edit & Approve` amber outline/tinted, `Reject` crimson/neutral outline) + keterangan sisa hitung ulang agen (`Sisa X/2`) menggantikan catatan placeholder Epik 1.
     - Pada mode `'EDIT'`: render `<HitlEditForm key={activeDraft.draft_id} ... />` (tombol *"Tutup Draf Permanen"* di dalamnya mengalihkan `cardMode = 'REJECT'` & `initialRejectClosePermanently = true`).
     - Pada mode `'REJECT'`: render `<HitlRejectForm key={activeDraft.draft_id} ... />`.
   - Render `ManualOverrideDialog` ketika `pendingOverride` cocok dengan `activeDraft.draft_id` (tampilkan `hitlActionError` di dalam dialog saat dialog terbuka; di luar dialog tampilkan di form aktif atau kartu).
   - Tambahkan dukungan banner sukses khusus untuk `MANUAL_OVERRIDE` (menampilkan `audit_log_id`, `transfer_ticket_id`, `purchase_order_id`, `idempotency_key`) serta banner info bila draf baru ditutup permanen (`REJECTED`).
2. **`frontend/src/components/command/AgentThoughtTracePanel.tsx`:**
   - Tambahkan props opsional `canMutate`, `canRetry`, `isRetrying`, `checkpointStep`, dan `onRetryRun`.
   - Pada blok `streamError`: tampilkan ringkasan posisi *checkpoint* tersimpan (jika `checkpointStep > 0`: *"Langkah 1-{checkpointStep} sudah tersimpan di database, siap lanjut dari langkah {checkpointStep + 1}."*; jika `0`: *"Belum ada langkah selesai; tombol Retry akan melanjutkan dari langkah 1."*) serta tombol **"Lanjutkan dari Checkpoint (Retry)"** (`disabled` saat `!canMutate || isStreaming || isRetrying || !canRetry`).

### Langkah 4 - Orkestrasi Linear di `CommandPage.tsx`
1. Tambahkan state terarah & ramping:
   - `activeRunId`, `failedRunId`, `checkpointStep`, `isRetryingRun` + `activeRunIdRef`.
   - `activeHitlAction: 'APPROVE' | 'EDIT' | 'REJECT' | 'REPLAN' | null`, `hitlActionError: string | null`, `staleReasonsByDraftId: Record<string, string[]>`, `pendingOverride: { draftId: string; payload: HitlEditApproveRequest; detail: OverrideConfirmationDetail } | null`, `rejectNotice: string | null`.
2. Ekstrak 1 helper internal `startAgentStream(startData: AgentRunStartResponse, options?: { preservePreviousSteps?: boolean; scenarioCode?: WhatIfScenarioCode | null })`:
   - Menutup stream lama, memperbarui `activeRunId` & `activeRunIdRef`, mereset `streamError` & `failedRunId`.
   - Jika `preservePreviousSteps` bernilai `true` (khusus **Retry**): pertahankan entri `stepsByIndex` untuk `step_index <= startData.checkpoint_step` dan hapus hanya entri gagal di `step_index > startData.checkpoint_step`; jika `false`: kosongkan `stepsByIndex` ke `{}`.
   - Di `onEvent`: perbarui `stepsByIndex` dan naikkan `checkpointStep` setiap menerima `COMPLETED` / `REPLAYED`.
   - Di `onTerminal`: jika `FAILED`, set `failedRunId = startData.run_id`, hitung `checkpointStep` tertinggi yang selesai, dan set `streamError`; jika `INTERRUPTED_HITL`, bersihkan `failedRunId`, alihkan filter dari `'COMPLETED'` / `'STALE_REPLAN_REQUIRED'` ke `'ALL'` bila perlu, dan panggil `loadHitlQueue(event.draft_id)`.
   - Di `onError` (putus jaringan SSE): jalankan sinkronisasi `await fetchAgentRunStatus(startData.run_id)` **sebelum** menurunkan `setIsStreaming(false)` & `setActiveScenario(null)` (selalu cek `isMountedRef.current && activeRunIdRef.current === startData.run_id`):
     - `status === 'INTERRUPTED_HITL'`: pulihkan `events` ke `stepsByIndex`, bersihkan error & `failedRunId`, lalu muat `loadHitlQueue(draft_id)`.
     - `status === 'FAILED'`: sinkronkan `events` & `checkpoint_step`, set `failedRunId = startData.run_id`, dan tampilkan `error_message` + tombol **Retry**.
     - `status === 'RUNNING' | 'PENDING'` (cabang `else`): sinkronkan `events` & `checkpoint_step`, set `failedRunId = startData.run_id`, dan tampilkan pesan ramah bahwa aliran terputus saat agen masih memproses (siap coba lanjut/cek via *Retry*).
     - Fetch status gagal (jaringan mati / mock lama 404): tampilkan pesan `onError` aman dan tetap aktifkan `failedRunId` memakai `checkpointStep` terakhir.
3. Implementasikan handler aksi HITL & Retry:
   - `handleApproveDraft`: bila `409 PREFLIGHT_STALE_REPLAN_REQUIRED`, simpan `extractPreflightStaleDetail` ke `staleReasonsByDraftId`, alihkan `statusFilter` dari `'PENDING_APPROVAL'` ke `'STALE_REPLAN_REQUIRED'`, perbarui status draf lokal & muat ulang antrean agar banner terracotta langsung tampak.
   - `handleReplanDraft`: panggil `replanHitlDraft`, bersihkan `staleReasonsByDraftId`, dan langsung jalankan `startAgentStream(res.data)`.
   - `handleEditApproveDraft(draftId, payload)`: panggil `editAndApproveHitlDraft`; jika `409 OVERRIDE_CONFIRMATION_REQUIRED`, buka `pendingOverride`; jika `409 PREFLIGHT_STALE_REPLAN_REQUIRED`, simpan `staleReasonsByDraftId`, tutup dialog, alihkan `statusFilter` ke `'STALE_REPLAN_REQUIRED'` bila sebelumnya `'PENDING_APPROVAL'`, dan muat ulang antrean; jika `200`, tutup dialog, perbarui draf & `approveResult`, alihkan filter bila sebelumnya `'PENDING_APPROVAL'`, dan panggil `retryBranches()`.
   - `handleRejectDraft(draftId, payload)`: panggil `rejectHitlDraft`; jika `replan_run_id && stream_url` (ke-1/2), perbarui draf lama jadi `REJECTED`, tampilkan `rejectNotice`, dan jalankan `startAgentStream`; jika `manual_adjustment_required` (ke-3), perbarui draf (`reject_count: 3`) dan kembalikan sinyal ke `HitlDecisionCard` agar otomatis membuka `'EDIT'`; jika `close_permanently`, perbarui draf jadi `REJECTED`, alihkan `statusFilter` dari `'PENDING_APPROVAL'` ke `'ALL'`, dan tampilkan `rejectNotice`.
   - `handleRetryRun`: panggil `retryAgentRun(failedRunId)`; jika `409 AGENT_RUN_NOT_RETRYABLE`, panggil `fetchAgentRunStatus(failedRunId)` agar otomatis pulih bila ternyata sudah `INTERRUPTED_HITL`; jika `202`, jalankan `startAgentStream(res.data, { preservePreviousSteps: true })`.
   - `handleConfirmReset`: bersihkan juga seluruh state baru (`activeRunId`, `failedRunId`, `checkpointStep`, `activeHitlAction`, `hitlActionError`, `pendingOverride`, `staleReasonsByDraftId`, `rejectNotice`).

### Langkah 5 - Tes Otomatis `Vitest` & Uji Visual Tier 4
1. Ekstrak `frontend/src/__tests__/helpers/commandMock.ts` (memakai `SupplierResponse.unit_price_idr` yang cocok 100% dengan `GET /api/suppliers`) dan perbarui 2 assertion evolusi Epik 1 di `CommandCenter.test.tsx`.
2. Tulis `frontend/src/__tests__/HitlResilience.test.tsx` (TDD Strict Red di `/project-tdd` sebelum `/project-execute`) yang menguji seluruh 4 *Invariant*:
   - **Tes 1 (Edit & Approve Aman + Validasi Klien + `<option value="">` + Fallback Pemasok):** Buka form Edit, verifikasi harga `unit_price_idr` tampil benar (bukan `Rp 0`), uji draf dengan `proposed_po_qty = 0` & `proposed_supplier_id = null` memilih placeholder kosong lalu validasi wajib pemasok bekerja, uji fallback saat `GET /api/suppliers` gagal -> *"Muat Ulang Daftar Pemasok"*, uji draf tanpa `locked_batch_id` mengunci transfer `0`, lalu simpan ubahan aman -> `APPROVED` + refresh cabang.
   - **Tes 2 (2-Langkah `MANUAL_OVERRIDE` & Pemulihan Fokus Dialog via Ref):** Submit angka berisiko -> `409 OVERRIDE_CONFIRMATION_REQUIRED` -> `role="alertdialog"` (`aria-modal="true"`) menampilkan `risk_reasons` & biaya awal vs baru -> tekan `Escape` menutup tanpa `POST` kedua dan mengembalikan fokus ke tombol *"Simpan & Sahkan Perubahan"* -> submit lagi lalu klik *"Tetap Sahkan (Manual Override)"* -> `POST` dengan `confirm_override: true` -> status `MANUAL_OVERRIDE` tampil di tab `Selesai`.
   - **Tes 3 (*Reject* ke-1/ke-2 + 3 Pilihan Cepat -> SSE *Re-Plan*):** Uji validasi alasan `< 3` huruf (0 API call), pilih filter cepat koreksi, kirim -> `POST /reject` mengirim payload filter akurat & membuka stream SSE baru yang memuat draf hasil *re-plan*.
   - **Tes 4 (*Reject* ke-3 -> Auto-Buka Edit Manual & Alur Tunggal *Tutup Draf Permanen*):** Pada draf `reject_count = 2`, kirim reject tanpa centang tutup -> 0 stream SSE baru & `HitlEditForm` otomatis terbuka dengan banner `reject_count >= 3`; klik *"Tutup Draf Permanen"* di form Edit selalu membuka `HitlRejectForm` dengan checkbox `close_permanently` sudah aktif, lalu kirim alasan -> status `REJECTED` dan tab `Menunggu` beralih otomatis ke `Semua` agar konfirmasi tetap terlihat.
   - **Tes 5 (*Pre-Flight Stale* `409` dari Tab `Menunggu` -> Banner Terracotta -> 1-Klik `/replan`):** Saat berada di tab `Menunggu` lalu `Approve` atau `Edit & Approve` membalas `409 PREFLIGHT_STALE_REPLAN_REQUIRED`, tab otomatis berpindah ke `Hitung Ulang` menampilkan draf dengan banner terracotta & alasan basi; klik *"Hitung Ulang Agen Sekarang"* memanggil `/replan` dan mengalirkan SSE baru.
   - **Tes 6 (*Retry* Checkpoint SSE + `onerror` 4-Status Sync `GET /runs/{id}` + `409` Auto-Sync):** Simulasikan langkah 1-2 `COMPLETED` dan langkah 3 `FAILED` -> panel SSE menampilkan info langkah 1-2 tersimpan + tombol *"Lanjutkan dari Checkpoint (Retry)"* -> klik *Retry* memanggil `/retry`, mempertahankan langkah 1-2 tetap `Selesai`, dan meneruskan langkah 3-5 hingga `INTERRUPTED_HITL`. Uji juga `onerror` jaringan yang pulih otomatis saat `GET /runs/{id}` membalas `INTERRUPTED_HITL` maupun status `RUNNING`.
   - **Tes 7 (Pagar Akses Read-Only & Kepala Dapur + Anti *Stale Form State*):** Verifikasi tombol *Edit & Approve*, *Reject*, *Hitung Ulang Agen Sekarang*, dan *Retry* `disabled` pada mode *read-only* & *Kepala Dapur* (0 `POST`), serta verifikasi berpindah dari Draf A ke Draf B mereset mode form kembali ke `'VIEW'` tanpa bocor input.

---

## 6. Checklist Verifikasi Akhir (DoD)
- [ ] **Tier 1 (Type-Check & Static Analysis):** `npx tsc -p tsconfig.app.json --noEmit` di `frontend/` lulus `0` error dan `0` warning (`strict`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch`).
- [ ] **Tier 2 (Automated Tests `Vitest`):** `npm test` di `frontend/` lulus 100% (`App.test.tsx`, `NavigationAndDemo.test.tsx`, `sse.test.ts`, `CommandCenter.test.tsx`, & `HitlResilience.test.tsx`).
- [ ] **Tier 3 (Production Build):** `npm run build` (`vite build`) lulus Exit Code `0`.
- [ ] **Tier 4 (Visual Regression & A11y Gate - Jalur 3):** Verifikasi Penpot (`/prototype`) + tangkapan layar penuh Playwright di `1280x680`, `768x680`, dan `375x667` (0 horizontal overflow, 4 tab + form *inline* + dialog merah + kotak *Retry* patuh token `DESIGN.md`, tombol mobile `>= 44px`, 0 em dash, dan `antislop` Delivery Gate PASS).
- [ ] **Hygiene & Scope Guard:** 0 perubahan pada `backend/`, `docs/api/openapi.json`, `frontend/package.json`, `AppShell.tsx`, maupun file root `package.json`/`package-lock.json` yang tidak di-stage.
