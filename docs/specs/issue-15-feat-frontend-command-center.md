# [TECH SPEC] [FEAT] Issue #15: Frontend Layar Komando Terpadu (/), SSE Thought Trace, Kartu HITL Dasar, & Dialog Reset (E1-S4b)
- **Target GitHub Issue:** #15
- **Branch Terkait:** `feature/issue-15-frontend-command-center`
- **Traceability (`PRD.md`):** `[Covers: FR-03, FR-04, FR-05, FR-07, RULE-02, RULE-06, RULE-12]`
- **Arsip Permanen:** `docs/specs/issue-15-feat-frontend-command-center.md`
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 5 temuan CS50 Pedagogy Review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Membangun antarmuka **Layar Komando Terpadu (`/`)** bertema *Warm Culinary Ledger* untuk menuntaskan **Fase 2 Epik `E1-S4`** ([`docs/epics/e1-s4-command-center.md`](../epics/e1-s4-command-center.md)) dan menutup **Checkpoint Demo Epik 1**: pengunjung/juri mendarat dalam mode *read-only preview*, mengaktifkan Demo 1-Klik, memicu 1 dari 3 preset **What-If Simulator**, menyaksikan 5 langkah penalaran agen mengalir *real-time* via SSE `EventSource`, mengesahkan keputusan pada **Kartu Keputusan HITL**, serta memulihkan panggung demo melalui dialog konfirmasi **Reset Data Simulasi**.

- **Fakta Audit Fisik (🟢 Verified):**
  - **Backend & OpenAPI Siap di `main` (`47b0e83`):** [`docs/api/openapi.json`](../api/openapi.json) dan [`backend/app/schemas.py`](../../backend/app/schemas.py) telah memuat 6 endpoint aktif (`POST /api/agent/what-if`, SSE `GET /api/agent/runs/{run_id}/stream`, `GET /api/hitl/queue`, `GET /api/hitl/{draft_id}`, `POST /api/hitl/{draft_id}/approve`, `POST /api/demo/reset`), termasuk bidang hilir dari PR #14 (`E2-S2`) pada `HitlApproveResponse` (`transfer_ticket_id`, `purchase_order_id`, `idempotency_key`, `duplicate_prevented`).
  - **Kondisi `CommandPage.tsx` Eksisting:** [`frontend/src/pages/CommandPage.tsx`](../../frontend/src/pages/CommandPage.tsx) (`286` baris) masih menampilkan kartu `/api/health` berukuran 5 kolom, tombol simulasi dummy (`handleSimulationPreviewClick`), serta bug `badge-safe` statis di baris `266` untuk seluruh `branch.health_status`.
  - **Celah CSS Badge:** [`frontend/src/styles/design-tokens.css`](../../frontend/src/styles/design-tokens.css) sudah memiliki 8 set variabel `--badge-*` (termasuk `--badge-waste-*`), tetapi [`frontend/src/index.css`](../../frontend/src/index.css) baru mendaftarkan 7 class dan belum memiliki `.badge-waste`.
  - **Context & Tes Eksisting:** [`frontend/src/context/DemoSessionContext.tsx`](../../frontend/src/context/DemoSessionContext.tsx) sudah menyediakan `sessionToken`, `demoStatus`, `role`, `branchesState`, dan `retryBranches()`. [`frontend/src/__tests__/App.test.tsx`](../../frontend/src/__tests__/App.test.tsx) (tes 1–4, baris 40–137) dan [`frontend/src/__tests__/NavigationAndDemo.test.tsx`](../../frontend/src/__tests__/NavigationAndDemo.test.tsx) (baris 110, 140–166, 225–229) perlu cabang mock `/api/hitl/queue` dengan `Response` baru tiap panggilan (`mockImplementation`) agar tetap 100% hijau saat `CommandPage` memuat antrean HITL paralel saat *mount*.
  - **Stack Frontend (`frontend/package.json`):** React `19.1.0`, React Router `7.18.8`, Tailwind CSS v4 (`@tailwindcss/vite`), TypeScript `5.8.3`, Vitest `3.1.2` + Testing Library — **0 paket npm baru dibutuhkan**.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/feature-spec` & `/design-review #15`)
1. **Desain UX (`1A`, `2A`, `3A`):**
   - **`1A`:** 3 tombol preset *What-If* 1-klik murni (`DEMAND_SPIKE_DELAY` berlabel *"Jalankan Simulasi Lonjakan"*, `EXPIRY_SURPLUS_RESCUE`, `MOQ_WASTE_TRAP`) + tombol **Reset Data Simulasi** dengan dialog konfirmasi aksesibel (`role="dialog"`, `aria-modal="true"`, tutup `Escape`).
   - **`2A`:** Status `/api/health` diringkas menjadi **pita status kompak** (tetap memuat badge `CONNECTED`/`DEGRADED`/`OFFLINE`, pesan status, & tombol *"Coba Hubungkan Ulang"*); panggung utama mengikuti *One-Take Demo Split View* ([`DESIGN.md`](../../.agents/rules/DESIGN.md) §4): 3 Kartu Kesehatan Cabang sejajar di atas (`grid-cols-3`) ➔ Split-View `5/7` kolom (Kiri: Simulator + 5 Langkah *SSE Thought Trace* | Kanan: 1 Kartu Sorotan HITL aktif + tab filter `Semua`/`Menunggu`/`Disetujui` + daftar ringkas).
   - **`3A`:** *Zero Dead Buttons* — Kartu Keputusan HITL hanya merender tombol aksi aktif **Approve** (emerald), menampilkan `response.message` + ID tiket transfer/PO/idempotency bila terisi dari PR #14 (plus catatan jujur bahwa *Edit & Approve* / *Reject* dibuka di `E2-S1`).
2. **Isu 1 — Lengkapi `.badge-waste` di `index.css` (`Opsi 1`):** Tambahkan 5 baris `.badge-waste` di `frontend/src/index.css` (ekspansi resmi Blast Radius +1 berkas CSS) memakai `--badge-waste-*`, dan petakan status cabang dinamis (`SAFE` ➔ `badge-safe`, `EXPIRING_SOON` ➔ `badge-expiring`, `CRITICAL` ➔ `badge-override`).
3. **Isu 2 — Wrapper SSE Lintas-Origin & *Fixed 5-Step Progress Ledger* (`Opsi 1`):** `openAgentRunStream()` di `frontend/src/lib/api.ts` menggabungkan `getApiBaseUrl()` + `stream_url` relatif backend, memakai `settled` guard + `eventSource.close()` pada `INTERRUPTED_HITL`/`FAILED`/error/unmount; `AgentThoughtTracePanel.tsx` selalu merender 5 slot langkah tetap (`1..5`) yang diperbarui *in-place* (*zero CLS*).
4. **Isu 3 — 1× Fetch Penuh + Filter *Client-Side* & Sinkronisasi Pasca-PR #14 (`Opsi 1`):** `CommandPage.tsx` memanggil `fetchHitlQueue()` sekali saat *mount* & tiap selesai SSE / *Approve* / *Reset*, menyaring 3 tab di client lengkap dengan counter jumlah tiap tab (fungsi `fetchHitlQueue(status?)` tetap menerima parameter opsional `status`). Pasca-*Approve*, selain memperbarui draf & menampilkan ID tiket/PO, panggil `retryBranches()` agar 3 kartu cabang langsung mutakhir.
5. **Isu 4 — Penyelarasan Mock Minimal pada Tes Eksisting (`Opsi 1`):** Tambahkan cabang rute `/api/hitl/queue` (~4 baris) pada `App.test.tsx` & `NavigationAndDemo.test.tsx` tanpa melemahkan satu pun *assertion* lama.

---

## 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & *Visual Contract Gate*)

### 1. Daftar Field Data yang Sah Tampil
- **Pita Status Koneksi (`/api/health`):** `status` (`CONNECTED`/`DEGRADED`/`TIMEOUT`/`OFFLINE`), `message`, `checkedAt` (`tabular-nums`), `data.database` (`connected`/`unavailable`).
- **Kartu Kesehatan Cabang (`BranchHealthGrid` — dari `BranchSummary[]`):** `code` (monospace), `name`, `location`, `health_status` (`SAFE` | `EXPIRING_SOON` | `CRITICAL`), `expiring_batch_count`, `critical_ingredient_count`, `transfer_cost_base_idr` (`Rp` + `.ledger-tabular`), tautan ke `/inventory?branch_id={id}`.
- **Panel *What-If Simulator* (`WhatIfSimulatorPanel`):** 3 preset skenario (`DEMAND_SPIKE_DELAY`, `EXPIRY_SURPLUS_RESCUE`, `MOQ_WASTE_TRAP` dengan judul & deskripsi ringkas 1 baris), status sesi aktif / peran, serta ringkasan dampak di modal konfirmasi Reset (`3 cabang, 6 bahan, 3 pemasok` dipulihkan; antrean HITL & Audit Log dibersihkan).
- **Panel *SSE Agent Thought Trace* (`AgentThoughtTracePanel` — dari `AgentTraceEvent`):** Mode aktif (`LIVE_GEMINI` / `REPLAY_MODE`), 5 slot tetap (`step_index 1..5`, label bahasa Indonesia + `tool_name` monospace, `status` pill, `summary`, `timestamp` lokal).
- **Kartu Keputusan HITL (`HitlDecisionCard` — dari `HitlDraftResponse` & `HitlApproveResponse`):** Tab filter (`Semua (N)`, `Menunggu (N)`, `Disetujui (N)`), daftar ringkas draf (cabang + bahan + status), dan pada kartu sorotan utama: `status`, `badges` (`PENDING_APPROVAL`, `EXPIRING_SOON`, `WASTE_RISK_WARNING`, `REPLAY_MODE`), `target_branch_name`, `ingredient_name`, `ingredient_unit`, `net_deficit_qty`, rencana **Transfer FEFO** (`source_branch_name`, `locked_batch_id`, `proposed_transfer_qty`, `estimated_transfer_cost_idr`, `saved_waste_value_idr`), rencana **PO Pemasok** (`proposed_supplier_name`, `proposed_po_qty`, `estimated_po_cost_idr`), `snapshot_timestamp` (monospace), `reasoning_summary`, serta hasil sukses pasca-*Approve* (`message`, `audit_log_id`, dan opsional `transfer_ticket_id`, `purchase_order_id`, `idempotency_key`).

### 2. Daftar Tombol Aksi & Handler / Endpoint Tujuan
| Tombol Aksi | Komponen | Handler / Endpoint Tujuan | Kondisi `disabled` |
| :--- | :--- | :--- | :--- |
| **Coba Hubungkan Ulang** | `CommandPage` (pita koneksi) | `GET /api/health` (`fetchHealth`) | `isLoadingHealth` |
| **Coba Lagi** *(cabang)* | `BranchHealthGrid` | `retryBranches()` ➔ `GET /api/branches` | Tidak ada (tampil saat error) |
| **Lihat stok** *(link)* | `BranchHealthGrid` | React Router `<Link to="/inventory?branch_id=...">` | Tidak pernah |
| **Jalankan Simulasi Lonjakan** *(preset 1)* | `WhatIfSimulatorPanel` | `POST /api/agent/what-if` (`DEMAND_SPIKE_DELAY`) ➔ `EventSource` | `!canMutate \|\| isStreaming \|\| isResetting` |
| **Simulasi Penyelamatan FEFO** *(preset 2)* | `WhatIfSimulatorPanel` | `POST /api/agent/what-if` (`EXPIRY_SURPLUS_RESCUE`) ➔ `EventSource` | `!canMutate \|\| isStreaming \|\| isResetting` |
| **Simulasi Jebakan MOQ** *(preset 3)* | `WhatIfSimulatorPanel` | `POST /api/agent/what-if` (`MOQ_WASTE_TRAP`) ➔ `EventSource` | `!canMutate \|\| isStreaming \|\| isResetting` |
| **Reset Data Simulasi** | `WhatIfSimulatorPanel` | Buka modal konfirmasi lokal (`role="dialog"`) | `!canMutate \|\| isStreaming \|\| isResetting` |
| **Ya, Reset Semua Data** *(di modal)* | `WhatIfSimulatorPanel` | `POST /api/demo/reset` ➔ refresh `hitlQueue` + `retryBranches()` | `isResetting` |
| **Batal** *(di modal)* | `WhatIfSimulatorPanel` | Tutup modal konfirmasi (juga via `Escape`) | `isResetting` |
| **Tab Filter (`Semua`/`Menunggu`/`Disetujui`)** | `HitlDecisionCard` | Callback `onFilterChange` ➔ state `statusFilter` di `CommandPage` | Tidak pernah |
| **Muat Ulang Antrean** *(saat error HITL)* | `HitlDecisionCard` | `GET /api/hitl/queue` (`fetchHitlQueue`) | `hitlState.status === 'loading'` |
| **Approve (Sahkan Keputusan)** | `HitlDecisionCard` | `POST /api/hitl/{draft_id}/approve` ➔ update draf + `retryBranches()` | `!canMutate \|\| isApproving \|\| draft.status !== 'PENDING_APPROVAL'` |

*(Keterangan: `canMutate = demoStatus.session_active && role === 'MANAGER'`.)*

### 3. Spesifikasi 5 State Wajib (`DESIGN.md` §7)
1. **Default:** Pita status hijau/kompak, 3 Kartu Cabang dengan badge semantik dinamis & angka `.ledger-tabular`, panel Simulator + 5 slot *Thought Trace*, dan Kartu Sorotan HITL aktif di kolom kanan.
2. **Loading:** Skeleton krem (`bg-bg-inset`) pada 3 Kartu Cabang dan area Kartu HITL tanpa lonjakan tinggi (*zero CLS*), badge `MEMERIKSA` pada pita koneksi, serta indikator berjalan per langkah SSE (`RUNNING`) dan label `"Mengesahkan…"` / `"Mereset…"` saat mutasi.
3. **Empty:** Pesan informatif ramah bahasa Indonesia pada cabang kosong, trace kosong (*"Pilih salah satu skenario What-If di atas untuk menyaksikan 5 langkah penalaran agen AI secara langsung"*), dan antrean HITL kosong (*"Belum ada draf keputusan HITL. Jalankan skenario What-If untuk menghasilkan rekomendasi pengadaan"*).
4. **Error / Timeout:** Kotak crimson lembut (`bg-danger-50 border-danger-200 text-danger-700`, `role="alert"`) yang menampung error `/api/health`, `/api/branches`, `/api/hitl/queue`, error `401`/`409`/`503` pada What-If/Approve/Reset, serta kegagalan/putus SSE — selalu disertai tombol pemulihan tanpa membekukan UI.
5. **Focus / Disabled:** Seluruh kontrol interaktif memakai `.ledger-focus-ring`; tombol mutasi saat *read-only preview* atau *Kepala Dapur* tampil jelas `disabled` dengan banner pengingat ramah.

### 4. *Visual Scope Lock* (Larangan Penambahan Sepihak di `/prototype` maupun `/execute`)
- **DILARANG** menambahkan form *Skenario Kustom* What-If (dropdown pilih cabang/bahan) pada layar `/` di tiket ini (terkunci `1A`).
- **DILARANG** menambahkan tombol **Edit & Approve** atau **Reject** (baik aktif maupun *disabled* palsu) di `HitlDecisionCard` pada tiket ini (terkunci `3A`; masuk `E2-S1`).
- **DILARANG** menambahkan *Dark Mode toggle*, grafik chart berat (Recharts/Chart.js), ikon library baru, atau hex warna di luar `design-tokens.css`.
- **DILARANG** memodifikasi bilah navigasi `AppShell.tsx` atau `ReadOnlyBanner.tsx`.

### 5. Prototype Manifest (*Anti-Orphaned Prototype* — Fase 4 `/prototype`)
- **Status Visual Contract Gate:** `✅ VISUAL CONTRACT: PASS` *(diverifikasi 2026-12-29)*
- **File & Halaman Penpot:** `DerwiGo` ➔ `E1-S4b — Layar Komando (/)` ([Tautan Penpot](https://design.penpot.app/?screen=workspace&team-id=51f2d744-23b9-8138-8008-f14c1806283c&file-id=af0d4999-2a12-80e9-8009-2bdb0027ee25&page-id=104db179-96b1-8050-8009-2bddb9c68da7))
- **Daftar 6 Board / Frame (`Satu Frame = Satu State`):**
  1. `01 — Desktop Read-Only Preview` (`1280 × 1412`, ID `104db179-96b1-8050-8009-2bddcc1f53f1`)
  2. `02 — Desktop SSE Streaming Aktif` (`1280 × 1348`, ID `104db179-96b1-8050-8009-2bddd83b0957`)
  3. `03 — Desktop Kartu HITL PENDING_APPROVAL` (`1280 × 1298`, ID `104db179-96b1-8050-8009-2bddeb8e94bc`)
  4. `04 — Desktop Pasca-Approve (APPROVED)` (`1280 × 1298`, ID `104db179-96b1-8050-8009-2be2f5300542`)
  5. `05 — Desktop Modal Konfirmasi Reset` (`1280 × 900`, ID `104db179-96b1-8050-8009-2be32c76704e`)
  6. `06 — Mobile Responsive Stack (375px)` (`375 × 2802`, ID `104db179-96b1-8050-8009-2be3439a5c09`)
- **Daftar Play Flow Aktif (`2` Flow):**
  1. `Demo One-Take Epik 1 (Desktop)` ➔ mulai dari Frame `01`
  2. `Mobile Command View (375px)` ➔ mulai dari Frame `06`
- **Cakupan Interaksi & Reachability:** `20 wired, 0 missing`, `0 broken edges`, `0 unreachable boards` (`6/6` frame terjangkau).
- **Rekonsiliasi Konstanta Backend (`🟢 Verified`):** Cocok 100% dengan `backend/app/demo_session.py` (`5 run/sesi`, `40 run/hari`, `demo-manager@derwigo.id`), `backend/app/seed.py` (`3 cabang, 6 bahan baku, 3 pemasok, 9 batch, 5 log penjualan`, ongkos `Rp 25.000`/`Rp 30.000`, `BATCH-B-SLM-01`, `PT Pangan Cepat Jakarta` MOQ `5,00 kg`), dan `backend/app/tools.py` (`DEMAND_SPIKE_DELAY` `2x`, `24 jam` lookback, `<12 jam` kritis, `>14 jam` transfer FEFO, serta 5 nama resmi `TOOL_SEQUENCE`: `audit_inventory_and_pos`, `evaluate_internal_transfer`, `compare_supplier_catalog`, `calculate_shelf_life_procurement`, `stage_operational_drafts`).
- **Pengecualian `[PROTOTYPE-ONLY]` (Non-Kontrak — Dilarang Masuk Kode Produksi):**
  - `[PROTOTYPE-ONLY] Lanjut ke Hasil HITL` pada Frame `02` *(hanya tombol bantu loncat demo di Penpot; di produksi SSE meluncur otomatis ke Frame `03` saat event `INTERRUPTED_HITL` tiba)*.
- **Catatan Kalibrasi `antislop` (Mode `DURING`):**
  - *Design Read:* `ENERGY 1 / RHYTHM 2 / MOTION 1` (*Warm Culinary Ledger*, Light Mode tunggal sesuai `DESIGN.md` §2 sebagai *override* resmi `R-21/R-37`).
  - *Audit Prototipe:* `0` *em dash* pada teks UI (`R-02`), `0` *copy leak*, `0` *state mixing*, `15/15` kontras teks WCAG AA `≥ 5,37:1` (`R-25`), *nested boxes* di `HitlDecisionCard` diratakan, dan elevasi bayangan dikhususkan untuk titik fokus `HitlDecisionCard` & modal dialog (`R-12`).
  - *Checklist Runtime untuk `/execute`:* pastikan *modal focus trap* + kembalikan fokus saat tutup (`R-32`), `cursor: pointer` pada tombol aktif & `cursor: not-allowed` saat *disabled* (`R-39`), `min-width: 0` & `flex-shrink: 0` pada baris flex teks panjang + responsivitas menengah `600–1024px` (`antislop-layoutmobile`), serta komentar kode bersih (`antislop-code`).

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* & Kompromi)
- **Zero Dependensi Eksternal Baru:** 0 perubahan `frontend/package.json` (ukuran bundle Vite tetap sangat ringan).
- **State Colocation di `CommandPage.tsx`:** Jika pengguna berpindah dari `/` ke `/inventory` di tengah streaming SSE, `EventSource` ditutup aman saat *unmount* sehingga jejak langkah sementara tidak tersimpan lintas rute (meski draf final yang sudah tersimpan di DB tetap muncul dari `GET /api/hitl/queue` saat kembali ke `/`).
- **Filter Client-Side Antrean HITL:** Instan 0 ms dengan counter tab akurat untuk puluhan draf demo, namun bila kelak pasca-lomba draf tumbuh hingga ribuan baris perlu ditingkatkan ke *server-side pagination*.
- **Ekspansi +1 Berkas CSS (`frontend/src/index.css`):** Menambah 5 baris aditif `.badge-waste` di luar daftar awal Issue #15 (sudah disetujui pada `/design-review #15` Isu 1) demi konsistensi 8/8 badge `DESIGN.md`.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi (6 Berkas)
- `frontend/src/index.css` — tambahkan 5 baris class `.badge-waste` dari variabel `--badge-waste-*`.
- `frontend/src/types/api.ts` — tambahkan tipe sinkron `docs/api/openapi.json` (`WhatIfScenarioCode`, `WhatIfRequest`, `AgentRunMode`, `AgentToolName`, `AgentTraceStatus`, `AgentRunStartResponse`, `AgentTraceEvent`, `HitlStatus`, `HitlDraftResponse`, `HitlApproveResponse`, `ResetCounts`, `DemoResetResponse`).
- `frontend/src/lib/api.ts` — tambahkan `triggerWhatIf`, `openAgentRunStream`, `fetchHitlQueue`, `approveHitlDraft`, `resetDemoSimulation` *(tanpa `fetchHitlDraft` YAGNI)*.
- `frontend/src/pages/CommandPage.tsx` — ubah menjadi *One-Take Demo Split View* (1 grid container tunggal untuk `order-*` mobile) dengan pita koneksi kompak, state lokal SSE + HITL + `statusFilter` + Reset, cleanup `EventSource`, dan komposisi 4 komponen modular.
- `frontend/src/__tests__/App.test.tsx` — perbarui stub `fetch` pada tes 1–4 memakai `mockImplementation` dengan instance `Response` segar per panggilan + cabang rute `/api/hitl/queue` tanpa mengubah *assertion* lama.
- `frontend/src/__tests__/NavigationAndDemo.test.tsx` — tambahkan cabang rute `/api/hitl/queue` (~3 baris) pada `createApiFetchMock()` tanpa mengubah *assertion* lama.

### Berkas Baru yang Dibuat (5 Berkas)
- `frontend/src/components/command/BranchHealthGrid.tsx` — 3 Kartu Kesehatan Cabang (`grid-cols-3`, badge semantik dinamis `SAFE`/`EXPIRING_SOON`/`CRITICAL`, `.ledger-tabular`, link `/inventory?branch_id=...`).
- `frontend/src/components/command/WhatIfSimulatorPanel.tsx` — 3 tombol preset 1-klik (`1A`) + tombol Reset + modal dialog konfirmasi aksesibel (`role="dialog"`, `Escape`).
- `frontend/src/components/command/AgentThoughtTracePanel.tsx` — 5-slot *Fixed Step Progress Ledger* (`1..5`) + badge `REPLAY_MODE` + state error `FAILED`.
- `frontend/src/components/command/HitlDecisionCard.tsx` — tab filter `Semua`/`Menunggu`/`Disetujui` + counter, kartu sorotan utama (Transfer FEFO vs PO, `snapshot_timestamp`, `WASTE_RISK_WARNING`, `reasoning_summary`, tombol tunggal **Approve** `3A`, feedback pasca-Approve termasuk ID tiket/PO PR #14), dan daftar ringkas pemilih draf.
- `frontend/src/__tests__/CommandCenter.test.tsx` — suite tes `Vitest` + React Testing Library memverifikasi 3 Invariant UI, 5 UI States, mock `EventSource` 5 langkah, *Approve* (`200`/`409`), dialog konfirmasi *Reset* (`200`/`409`), dan guard *read-only* / Kepala Dapur.

### Scope OUT (Dilarang Disentuh pada Issue #15)
- Seluruh `backend/`, `docs/api/openapi.json`, `frontend/package.json`, `frontend/src/App.tsx`, `frontend/src/context/DemoSessionContext.tsx`, `frontend/src/components/AppShell.tsx`, `frontend/src/components/ReadOnlyBanner.tsx`, `InventoryPage.tsx`, `LogisticsPage.tsx`, `AuditLogsPage.tsx`.

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita lengkapi dulu **stempel warna & kamus tipe data** (`index.css`, `types/api.ts`), pasang **kabel REST & penerima siaran langsung SSE** (`lib/api.ts`), bangun **4 papan panel modular** (`components/command/*`), rangkai di **ruang komando utama** (`CommandPage.tsx`), lalu kunci seluruh perilakunya dengan **pengujian `Vitest` & uji visual Tier 4**.

### Langkah 1 — Fondasi Token CSS, Tipe Kontrak, & Klien API/SSE (`index.css`, `types/api.ts`, `lib/api.ts`)
1. **`frontend/src/index.css`:** Tambahkan class `.badge-waste` menggunakan `--badge-waste-bg`, `--badge-waste-text`, `--badge-waste-border` tepat di antara `.badge-override` dan `.badge-replay`.
2. **`frontend/src/types/api.ts`:** Tambahkan seluruh kontrak TypeScript 100% cocok dengan `docs/api/openapi.json` (dan [`backend/app/schemas.py`](../../backend/app/schemas.py#L280-L289) khusus `AgentTraceEvent` karena endpoint SSE memakai `response_model=None`), termasuk 4 field opsional pasca-PR #14 di `HitlApproveResponse` (`transfer_ticket_id`, `purchase_order_id`, `idempotency_key`, `duplicate_prevented`) serta tipe `ApiResult<T>` (`{ ok: true; data: T } | { ok: false; code?: string; status?: number; message: string }`).
3. **`frontend/src/lib/api.ts`:**
   - Tambahkan konstanta `ACTION_TIMEOUT_MS = 15_000` dan helper internal `parseErrorMessage(response, fallback)` yang membaca `ErrorResponsePayload` secara aman tanpa crash jika respons bukan JSON.
   - Implementasikan `fetchHitlQueue(status?, baseUrl?)`, `triggerWhatIf(request, sessionToken, baseUrl?)`, `approveHitlDraft(draftId, sessionToken, baseUrl?)`, dan `resetDemoSimulation(sessionToken, baseUrl?)` *(tanpa `fetchHitlDraft` YAGNI)*.
   - Implementasikan `openAgentRunStream(streamUrl, handlers, baseUrl?)`: normalisasi `streamUrl` relatif maupun absolut (`https?://`) dengan `getApiBaseUrl(baseUrl)`, tambahkan guard `typeof EventSource === 'undefined'` (aman di `jsdom`), bungkus `JSON.parse(event.data)` dengan `try/catch` (agar frame non-JSON tidak membekukan `isStreaming`), jaga `settled` boolean flag agar saat menerima `INTERRUPTED_HITL` / `FAILED` langsung `settled = true; es.close()` dan mengabaikan `onerror` pasca-tutup, tangani `onerror` jaringan dengan `settled = true; es.close()` + pesan ramah, serta kembalikan fungsi cleanup `() => { settled = true; es.close(); }`.

### Langkah 2 — 4 Komponen Presentasional Modular (`frontend/src/components/command/*`)
1. **`BranchHealthGrid.tsx`:**
   - Petakan `health_status` secara eksplisit: `SAFE` ➔ `{ badgeClass: 'badge-safe', label: 'SAFE' }`, `EXPIRING_SOON` ➔ `{ badgeClass: 'badge-expiring', label: 'EXPIRING_SOON' }`, `CRITICAL` ➔ `{ badgeClass: 'badge-override', label: 'CRITICAL' }`.
   - Render 3 kartu sejajar (`grid grid-cols-1 gap-4 md:grid-cols-3`) lengkap dengan `code`, `name`, `location`, `expiring_batch_count`, `critical_ingredient_count`, `transfer_cost_base_idr` (`.ledger-tabular`), dan `<Link to="/inventory?branch_id=...">Lihat stok</Link>`. Kunci teks state `loading` (`"Memuat daftar cabang dan status stok…"` di atas 3 kartu skeleton krem), `empty` (`"Belum ada data cabang terdaftar. Jalankan seeder baseline untuk mengisi 3 cabang awal."`), dan `error` + tombol **`Coba Lagi`** agar 100% kompatibel dengan `NavigationAndDemo.test.tsx`.
2. **`WhatIfSimulatorPanel.tsx`:**
   - Render 3 tombol preset 1-klik (`DEMAND_SPIKE_DELAY` dengan teks tombol *"Jalankan Simulasi Lonjakan"*, `EXPIRY_SURPLUS_RESCUE`, `MOQ_WASTE_TRAP`) beserta deskripsi 1 baris tiap skenario, tombol **Reset Data Simulasi** (outline crimson/border strong), banner panduan saat *read-only* / Kepala Dapur, dan pesan error/sukses reset.
   - Render modal dialog konfirmasi Reset aksesibel (`role="dialog"`, `aria-modal="true"`, `aria-labelledby`, listener `keydown` `Escape`, tombol *"Batal"* & *"Ya, Reset Semua Data"*).
3. **`AgentThoughtTracePanel.tsx`:**
   - Definisikan konstanta `AGENT_STEPS` (5 langkah tetap sesuai `TOOL_SEQUENCE` backend).
   - Render header dengan badge `REPLAY_MODE` (`badge-replay`) bila mode replay aktif atau status `LIVE_GEMINI` (`badge-transit`), daftar 5 slot (`aria-live="polite"`) yang menampilkan status tiap langkah (`Menunggu`, `Berjalan`, `Selesai`, `Replay`, `Jeda HITL`, `Gagal`), `summary`, `tool_name` monospace, dan kotak error crimson bila `streamError` muncul.
4. **`HitlDecisionCard.tsx`:**
   - Terima `statusFilter` & `onFilterChange` dari `CommandPage` (1 sumber kebenaran state); render 3 tab filter (`Semua`, `Menunggu`, `Disetujui`) beserta counter jumlah masing-masing, skeleton saat `loading`, pesan ajakan What-If saat `empty`, dan kotak error + tombol **`Muat Ulang Antrean`** saat `error`.
   - Pada kartu sorotan utama (draf terpilih): tampilkan header cabang + bahan + status utama + badge sekunder hasil saringan `draft.badges.filter((b) => b !== draft.status)` (mencegah `PENDING_APPROVAL` tampil ganda; `PENDING_APPROVAL` ➔ `badge-pending`, `APPROVED` ➔ `badge-safe`, `EXPIRING_SOON` ➔ `badge-expiring`, `WASTE_RISK_WARNING` ➔ `badge-waste`, `REPLAY_MODE` ➔ `badge-replay`), 2 blok perbandingan berdampingan (**Rencana Transfer FEFO** dengan teks fallback bila `proposed_transfer_qty === 0` vs **Rencana PO Pemasok** dengan teks fallback bila `proposed_po_qty === 0`, semuanya memakai `.ledger-tabular`), `snapshot_timestamp` monospace, `reasoning_summary`, banner hasil *Approve* persisten (menampilkan `message`, `audit_log_id`, dan bila ada `transfer_ticket_id` / `purchase_order_id` / `idempotency_key`), tombol tunggal aktif **Approve** (`3A`, emerald, `disabled` bila `!canMutate || isApproving || draft.status !== 'PENDING_APPROVAL'`), catatan jujur ruang Epik 2 (*Edit & Reject tersedia di E2-S1*), serta daftar ringkas draf lain di bawah kartu untuk berpindah sorotan.

### Langkah 3 — Orkestrasi Layar Komando (`frontend/src/pages/CommandPage.tsx`)
1. Ringkas `/api/health` menjadi **pita status koneksi kompak** di bagian atas (tetap memuat teks `/memeriksa koneksi backend/i`, badge `CONNECTED`/`DEGRADED`/`TIMEOUT`/`OFFLINE`, pesan status, waktu cek, & tombol *"Coba Hubungkan Ulang"*).
2. Susun tata letak *One-Take Demo Split View* (`DESIGN.md` §4) di dalam **1 grid container tunggal (`grid grid-cols-1 gap-6 lg:grid-cols-12`)** agar CSS `order-*` mobile bekerja nyata:
   - `BranchHealthGrid`: `order-3 lg:order-1 lg:col-span-12` (mobile di bawah, desktop baris atas penuh).
   - Kolom kiri (`WhatIfSimulatorPanel` + `AgentThoughtTracePanel`): `order-2 lg:order-2 lg:col-span-5`.
   - Kolom kanan (`HitlDecisionCard` *sticky*): `order-1 lg:order-3 lg:col-span-7` (saat ada draf aktif tampil paling atas di mobile, sesuai `DESIGN.md` §4).
3. Kelola state lokal (`statusFilter`, `hitlState`, `selectedDraftId`, `approveResult`, trace 5 slot) dengan `useRef<(() => void) | null>(null)` untuk cleanup `EventSource` saat *unmount* maupun sebelum memulai run baru:
   - Mount: jalankan `runHealthCheck()` dan `loadHitlQueue()` secara paralel.
   - Klik Preset: panggil `triggerWhatIf()` (jika `401`, tampilkan pesan ramah aktivasi ulang Sesi Demo 1-Klik), simpan mode run, reset 5 slot trace, buka `openAgentRunStream()`, perbarui slot per `step_index`, dan pada `INTERRUPTED_HITL` panggil `loadHitlQueue(event.draft_id)` agar draf baru langsung tersorot (otomatis alihkan `statusFilter` ke `'ALL'` bila sebelumnya di `'APPROVED'`).
   - Klik Approve: panggil `approveHitlDraft()`. Jika `200`, perbarui draf & tampilkan banner `approveResult`, alihkan `statusFilter` ke `'ALL'` bila sebelumnya di `'PENDING_APPROVAL'` agar kartu & nomor tiket/PO yang baru disahkan tetap terlihat jelas oleh juri, lalu panggil `void retryBranches()`. Jika `409`, tampilkan error ramah & panggil `void loadHitlQueue()` untuk menyinkronkan status kartu; jika `401`, tampilkan pesan aktivasi ulang Sesi Demo 1-Klik.
   - Konfirmasi Reset: panggil `resetDemoSimulation()` (jika `401`/`409`/`503`, tampilkan pesan ramah di panel/dialog tanpa crash), tutup modal saat `200`, bersihkan trace SSE & `approveResult`, muat ulang `loadHitlQueue()` (`[]`), dan panggil `void retryBranches()`.

### Langkah 4 — Tes Otomatis `Vitest` & Verifikasi Visual Tier 4
1. **Penyelarasan Tes Eksisting (`App.test.tsx`, `NavigationAndDemo.test.tsx`):** Perbarui stub `fetch` pada tes 1–4 `App.test.tsx` menggunakan `mockImplementation` (membuat objek `Response` baru tiap panggilan agar bebas `Body has already been read`) + rute `/api/hitl/queue` ➔ `200 []`, serta tambahkan rute `/api/hitl/queue` ➔ `200 []` di `NavigationAndDemo.test.tsx` tanpa mengubah satu pun ekspektasi asli `E1-S1b`/`E1-S2`.
2. **Suite Tes Baru (`frontend/src/__tests__/CommandCenter.test.tsx`):**
   - **Invariant #1 (Badge Semantik Dinamis):** Render 3 cabang dengan status `CRITICAL`, `EXPIRING_SOON`, dan `SAFE` ➔ verifikasi class masing-masing (`badge-override`, `badge-expiring`, `badge-safe`, bukan `badge-safe` semua!) serta 0 duplikasi lencana `PENDING_APPROVAL` pada Kartu HITL.
   - **Invariant #2 (Guard Akses & Dialog Reset):**
     - Mode *read-only preview* (`!session_active`): seluruh tombol preset What-If, Reset, dan Approve `disabled`.
     - Mode *Kepala Dapur* (`KITCHEN_HEAD` saat sesi demo aktif): seluruh tombol mutasi `disabled` dengan banner pengingat peran.
     - Klik Reset ➔ dialog konfirmasi terbuka (`role="dialog"`), `POST /api/demo/reset` belum terpanggil sebelum klik *"Ya, Reset Semua Data"*; tekan `Escape` menutup dialog tanpa memanggil API.
   - **Alur End-to-End Mock SSE 5 Langkah (`EventSource` stub) ➔ Sorotan HITL ➔ Approve:**
     - Klik *"Jalankan Simulasi Lonjakan"* ➔ `POST /api/agent/what-if` dipanggil dengan `X-Demo-Session`, tombol Reset & preset terkunci saat streaming, 5 event SSE mengalir (termasuk `REPLAY_MODE` badge), `EventSource.close()` dipanggil saat `INTERRUPTED_HITL`, `GET /api/hitl/queue` terpanggil & draf baru (termasuk badge `WASTE_RISK_WARNING` memakai `.badge-waste`) tersorot.
     - Klik **Approve** (termasuk saat sedang di tab `Menunggu`) ➔ `POST /api/hitl/{draft_id}/approve` dipanggil, status berubah `APPROVED`, badge `PENDING_APPROVAL` hilang, kartu tetap tersorot dengan feedback `message` & `transfer_ticket_id`, dan `GET /api/branches` terpanggil ulang.
   - **Filter Client-Side & Error Handling (`401` / `409` / `503` / SSE `FAILED` & JSON Rusak):**
     - Perpindahan tab `Semua` / `Menunggu` / `Disetujui` menyaring akurat dengan counter tanpa memanggil `fetch` ulang.
     - Error `401` pada mutasi menampilkan pesan aktivasi ulang Sesi Demo 1-Klik; error `409` pada Approve memicu sinkronisasi ulang `GET /api/hitl/queue`; error `409` saat Reset, event `FAILED` / `onerror` SSE, maupun frame JSON rusak di `EventSource.onmessage` menampilkan kotak error crimson ramah dan membuka kembali tombol (tidak membekukan `isStreaming`).
     - *Unmount* komponen di tengah SSE memanggil `EventSource.close()`.

---

## 6. Checklist Verifikasi Akhir (DoD)
- [ ] **Tier 1 (Type-Check):** `npm run build` (`tsc -p tsconfig.app.json --noEmit`) di `frontend/` lulus `0` error.
- [ ] **Tier 2 (Automated Tests — `Vitest`):** `npm test` di `frontend/` lulus 100% (`App.test.tsx`, `NavigationAndDemo.test.tsx`, & `CommandCenter.test.tsx` seluruhnya hijau).
- [ ] **Tier 3 (Production Build):** `vite build` sukses Exit Code `0` tanpa warning aset/CSS rusak.
- [ ] **Tier 4 (Visual Gate — Jalur 3 Active Visual UI):** Verifikasi visual viewport utuh Light Mode *Warm Culinary Ledger* pada desktop (`1280px`) & mobile (`375px`) sesuai `DESIGN.md` (0 horizontal overflow, badge dinamis kontras, *One-Take Demo Split View* rapi).
- [ ] **Hygiene & Scope Guard:** 0 perubahan pada `backend/`, `docs/api/openapi.json`, `frontend/package.json`, `App.tsx`, `DemoSessionContext.tsx`, dan `AppShell.tsx`.
