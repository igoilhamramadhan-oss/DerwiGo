# [TECH SPEC] [FEAT] Issue #16: E1-S4 Layar Komando Terpadu / (3 Cabang, What-If Simulator, SSE Thought Trace, & Kartu HITL Dasar)
- **Target GitHub Issue:** #16
- **Branch Terkait:** `feature/issue-16-command-center`
- **Traceability (`PRD.md`):** [Covers: FR-04, FR-05, FR-07, RULE-06, RULE-12] *(selaras `RULE-02` untuk state read-only preview)*
- **Arsip Permanen:** `docs/specs/issue-16-feat-command-center.md`

---

## 1. Tujuan & Pijakan Fakta Repositori
Membangun **Layar Komando Terpadu (`/`)** di sisi frontend React (`frontend/`) bertema ***Warm Culinary Ledger*** berdasarkan kontrak resmi [`docs/api/openapi.json`](../api/openapi.json). Fitur ini memungkinkan pengunjung publik maupun juri melihat kesehatan stok 3 cabang, menjalankan 3 skenario preset *What-If*, mereset simulasi secara aman (dengan dialog konfirmasi), menyaksikan 5 langkah *Agent Thought Trace* secara *real-time* via SSE, dan menekan **Approve** pada **Kartu Keputusan HITL** dalam satu layar demo *one-take* 90 detik.

- **Fakta Audit Fisik (🟢 Verified):**
  - [`frontend/src/App.tsx`](../../frontend/src/App.tsx) masih berupa *shell* tunggal cek `GET /api/health` (`E1-S1b`).
  - [`frontend/src/__tests__/App.test.tsx`](../../frontend/src/__tests__/App.test.tsx) (baris 39–130) menguji langsung `<App />` agar menampilkan teks `memeriksa koneksi backend`, badge `CONNECTED`/`DEGRADED`/`OFFLINE`, pesan `database belum terhubung`, dan tombol `Coba Hubungkan Ulang`.
  - [`frontend/src/index.css`](../../frontend/src/index.css) (baris 4–55) baru mendaftarkan sebagian token warna dan 3 kelas badge (`badge-safe`, `badge-pending`, `badge-override`); token `terracotta-*`, `info-*`, `amber-100/600`, `emerald-800`, serta 5 kelas badge tersisa sudah ada di [`frontend/src/styles/design-tokens.css`](../../frontend/src/styles/design-tokens.css) (baris 45–101) tetapi belum di-wire di `index.css`.
  - [`docs/api/openapi.json`](../api/openapi.json) sudah mendefinisikan seluruh kontrak endpoint yang dibutuhkan (`GET /api/branches`, `GET /api/ingredients`, `GET /api/suppliers`, `POST /api/demo/reset`, `POST /api/agent/what-if`, `GET /api/agent/runs/{run_id}/stream`, `GET /api/hitl/queue`, `GET /api/hitl/queue/{draft_id}`, dan `POST /api/hitl/queue/{draft_id}/approve`).
  - `HitlDraft` di `openapi.json` hanya memuat ID slug (`target_branch_id`, `source_branch_id`, `ingredient_id`, `proposed_supplier_id`); `StockHealthBadge` memuat nilai `CRITICAL` yang belum punya alias CSS khusus di `design-tokens.css`.
  - Prasyarat `E1-S2` (Issue `#5`) masih `open` dan `E1-S3` belum dimulai di `main`, sehingga `E1-S4` berjalan *Contract-First* di `frontend/` tanpa menyentuh `backend/`.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/feature-spec` & `/design-review #16`)
1. **Produk (`1B` & `2B`):** 3 tombol skenario preset *What-If* instan tanpa form kustom (`DEMAND_SPIKE_DELAY`, `EXPIRY_SURPLUS_RESCUE`, `MOQ_WASTE_TRAP`), dan dialog konfirmasi singkat sebelum **Reset Data Simulasi** dijalankan.
2. **Transisi `App.tsx` & Regresi `E1-S1b` (Opsi 1):** Pertahankan pita status koneksi ringkas (1 baris tenang memuat status `CONNECTED`/`DEGRADED`/`OFFLINE`, waktu cek, & tombol `Coba Hubungkan Ulang`) bersama `CommandCenterPage`, sehingga 6 tes lama di `App.test.tsx` tetap hijau.
3. **Token Tailwind v4 & Badge `CRITICAL` (Opsi 1):** Lengkapi `@theme inline` (`terracotta-*`, `info-*`, `amber-100/600`, `emerald-800`) dan 5 kelas badge tersisa (`.badge-expiring`, `.badge-transit`, `.badge-received`, `.badge-waste`, `.badge-replay`) di `frontend/src/index.css`. Petakan `CRITICAL` ke alias crimson resmi `--badge-override-*` lewat komponen `<StatusBadge />` (*zero* perubahan di luar `frontend/`, tanpa DDR baru).
4. **Pagar Pengaman *Mock Adapter* & `demoSessionActive` (Opsi 1):** *Fail-closed guard* — `isMockApiEnabled()` hanya bernilai `true` jika **`import.meta.env.DEV && import.meta.env.VITE_USE_MOCK_API === 'true'`**. `CommandCenterPage` memiliki default aman `demoSessionActive = false` (*read-only preview*). Khusus saat mode mock dev lokal aktif, `App.tsx` menampilkan banner tipis & sakelar uji lokal `demoSessionActive` sementara sampai `E1-S2` masuk `main`.
5. **Resolusi Nama Tampil Kartu HITL (Opsi 1):** Lookup paralel `Promise.allSettled` dari `GET /api/branches`, `GET /api/ingredients`, dan `GET /api/suppliers` membentuk peta nama lokal (`Map<id, entity>`) untuk menampilkan nama cabang, nama bahan baku, satuan (`unit`), dan nama pemasok di **Kartu Keputusan HITL** dengan *fallback* aman menampilkan ID slug asli bila salah satu lookup gagal.
6. **Stream SSE `fetch()` + `ReadableStream` (`2.2B`) & `ApiError` Aman Non-JSON (Opsi 1):**
   - Helper `parseErrorResponse(response)` membaca `response.text()` lebih dulu dan `JSON.parse` dalam `try/catch` (tahan HTML `502` *cold-start*), memetakan status `401`, `404`, `409` (`PreFlightStaleError`), `429` (`QuotaExceededError`), dan `5xx` ke pesan Bahasa Indonesia jelas.
   - Stream SSE memakai `fetch()` + `ReadableStream` + `AbortController` (tanpa *auto-reconnect* diam-diam): `INTERRUPTED_HITL` menutup stream bersih & memuat `draft_id`, `FAILED`/putus menampilkan kotak crimson + tombol **Coba Lagi**, dan `AbortError` akibat *Reset*/*unmount* dibuang senyap.

---

## 3. 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & Visual Contract Gate)

### 1) Daftar Field Data yang Sah Tampil
- **Header Ringkas Layar Komando:** Judul *"DerwiGo — Layar Komando"*, label mode saat *read-only preview* aktif (atau banner tipis *"Mode Mock Lokal Aktif"* + sakelar uji dev bila `isMockApiEnabled()` benar).
- **3 Kartu Kesehatan Stok Cabang (`BranchHealthCards`):**
  - `name`, `code`, `location`, `health_status` (`SAFE` | `EXPIRING_SOON` | `CRITICAL`), `expiring_batch_count` (`.ledger-tabular`), `critical_ingredient_count` (`.ledger-tabular`, bila tersedia).
- **Panel *What-If Simulator* (`WhatIfSimulatorPanel`):**
  - 3 label skenario preset (`DEMAND_SPIKE_DELAY`: *Lonjakan Permintaan + Pemasok Telat*, `EXPIRY_SURPLUS_RESCUE`: *Penyelamatan Surplus Kedaluwarsa*, `MOQ_WASTE_TRAP`: *Jebakan MOQ Berlebih*), deskripsi 1 baris tiap skenario, dan status *stream* berjalan.
  - Modal konfirmasi *Reset*: pesan dampak reset (*"Kembalikan stok, antrean HITL, tiket transfer, PO, dan Audit Log ke kondisi awal?"*).
- **Panel *SSE Agent Thought Trace* (`AgentThoughtTrace`):**
  - 5 langkah berurutan (`audit_inventory_and_pos`, `evaluate_internal_transfer`, `compare_supplier_catalog`, `calculate_shelf_life_procurement`, `stage_operational_drafts`) dengan `step_index`, status (`MENUNGGU` / `RUNNING` / `COMPLETED` / `INTERRUPTED_HITL` / `REPLAYED` / `FAILED`), `summary`, `timestamp` (`.ledger-mono-num`), dan badge `REPLAY_MODE` bila `replay_mode === true`.
- **Kartu Keputusan HITL (`HitlDecisionCard` — *Approve* dasar):**
  - Status draf (`PENDING_APPROVAL` / `APPROVED`), daftar `badges` (mis. `WASTE_RISK_WARNING`), `snapshot_timestamp` (`.ledger-mono-num`).
  - Nama cabang tujuan & asal (fallback `target_branch_id` / `source_branch_id`), nama bahan & satuan (fallback `ingredient_id`), `locked_batch_id` (mono, bila ada).
  - Angka `.ledger-tabular`: `net_deficit_qty`, `proposed_transfer_qty`, `estimated_transfer_cost_idr`, `saved_waste_value_idr`, nama pemasok (fallback `proposed_supplier_id`), `proposed_po_qty`, `estimated_po_cost_idr`, serta `reasoning_summary`.
- **Pita Status Koneksi Ringkas (`App.tsx`):**
  - Alamat API aktif (`http://localhost:8000/api/health`), badge `MEMERIKSA`/`CONNECTED`/`DEGRADED`/`TIMEOUT`/`OFFLINE`, pesan status, waktu cek (`checkedAt`), dan `status`/`database` bila tersedia.

### 2) Daftar Tombol Aksi & Handler / Endpoint Tujuan
| Tombol | Handler Frontend | Endpoint Kontrak (`openapi.json`) | Syarat Aktif |
| :--- | :--- | :--- | :--- |
| **3 Tombol Skenario *What-If*** | `handleTriggerScenario(code)` | `POST /api/agent/what-if` → `GET /api/agent/runs/{run_id}/stream` | `demoSessionActive === true && !isStreaming && !isResetting` |
| **Reset Data Simulasi** | Buka modal konfirmasi (`2B`) | *(tidak langsung memanggil API)* | `demoSessionActive === true && !isResetting` |
| **Batal** *(di modal Reset)* | Tutup modal, kembalikan fokus ke tombol pemicu | — | Selalu aktif saat modal terbuka |
| **Ya, Reset Data** *(di modal Reset)* | Abort SSE aktif → `resetSimulation()` → muat ulang cabang & antrean HITL | `POST /api/demo/reset` → `GET /api/branches`, `GET /api/hitl/queue` | `!isResetting` |
| **Approve** *(Kartu HITL)* | `handleApproveDraft(draftId)` (anti-klik ganda) | `POST /api/hitl/queue/{draft_id}/approve` | `demoSessionActive === true && draft.status === 'PENDING_APPROVAL' && !isApproving` |
| **Coba Lagi** *(saat error muat/SSE)* | `loadInitialData()` atau ulangi trigger skenario terakhir | `GET` awal / `POST /api/agent/what-if` | `!isLoading && !isStreaming` |
| **Coba Hubungkan Ulang** *(pita status koneksi)* | `runHealthCheck()` | `GET /api/health` | `!isHealthLoading` |

### 3) Spesifikasi 5 State Wajib (`DESIGN.md`)
- **Default:** Desktop (`≥1024px`) menampilkan 3 kartu cabang sejajar di baris atas, lalu *split-view* 12 kolom (kiri 5 kolom = *What-If Simulator* + *Reset* + *SSE Thought Trace*; kanan 7 kolom = *Kartu Keputusan HITL* `sticky`). Mobile (`375px`) tumpuk vertikal tanpa *horizontal overflow*.
- **Loading:** *Skeleton* krem halus (`bg-bg-inset` `#ECE6DA`) pada kartu cabang & kartu HITL dengan tinggi minimum stabil (*zero CLS*).
- **Empty:** Pesan konkret Bahasa Indonesia — pada HITL: *"Belum ada rekomendasi yang menunggu keputusan. Jalankan salah satu skenario What-If untuk memulai evaluasi agen."*; pada Trace: daftar 5 langkah berstatus *Menunggu pemicu*.
- **Error / Timeout:** Kotak crimson lembut (`bg-danger-50 border-danger-200 text-danger-700`) berisi pesan ramah dari `ApiError` (mis. `401` sesi demo habis, `409` data snapshot basi, `429` cooldown kuota aktif, atau `502` server sibuk) + tombol **Coba Lagi** tanpa menutup konteks draf yang sedang dibuka.
- **Focus / Disabled:** Semua kontrol interaktif memiliki `.ledger-focus-ring` (`outline: 2px solid #1E6B4B`). Saat `demoSessionActive === false`, seluruh tombol mutasi berstatus `disabled` tegas dengan teks petunjuk *"Aktifkan Sesi Demo (1-Klik) untuk menjalankan simulasi dan persetujuan."*

### 4) Visual Scope Lock *(Dilarang Ditambah Tanpa Revisi `/plan`)*
- **Dilarang menambah:** navigasi 4 menu / *Role Switcher* / tombol Demo 1-Klik (`E1-S2`), form skenario *What-If* kustom, tombol *Edit & Approve* (`MANUAL_OVERRIDE`) / *Reject* / *Retry checkpoint* (`E2-S1`), panel kuota `Q1` numerik (`E3-S1`), toggle *Dark Mode*, atau hex warna di luar `design-tokens.css`.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi
- `frontend/src/types/api.ts` — tambah tipe kontrak `openapi.json` (`StockHealthBadge`, `HitlStatus`, `RiskBadge`, `AgentToolName`, `BranchSummary`, `Ingredient`, `Supplier`, `WhatIfScenarioCode`, `WhatIfRequest`, `AgentRunStartResponse`, `AgentTraceStatus`, `AgentTraceEvent`, `HitlDraft`, `HitlActionResponse`, `ApiErrorPayload`).
- `frontend/src/lib/api.ts` — tambah `ApiError`, `parseErrorResponse()`, `isMockApiEnabled()`, `fetchBranches()`, `fetchIngredients()`, `fetchSuppliers()`, `fetchHitlQueue()`, `fetchHitlDraft()`, `startWhatIfRun()`, `approveHitlDraft()`, dan `resetSimulation()`.
- `frontend/src/index.css` — lengkapi `@theme inline` (`terracotta-*`, `info-*`, `amber-100/600`, `emerald-800`) dan daftarkan 5 kelas badge tersisa (`.badge-expiring`, `.badge-transit`, `.badge-received`, `.badge-waste`, `.badge-replay`).
- `frontend/src/App.tsx` — pertahankan pita status koneksi ringkas (tes `App.test.tsx` tetap hijau) dan render `CommandCenterPage` (+ sakelar dev lokal sementara khusus saat `isMockApiEnabled()` aktif).
- `frontend/.env.example` — tambahkan dokumentasi `VITE_USE_MOCK_API=false`.

### Berkas Baru yang Dibuat
- `frontend/src/lib/sse.ts` — helper pembaca SSE (`fetch()` + `ReadableStream` + `AbortController`) dengan buffer `\n\n`, parsing `data:` aman untuk chunk JSON terpotong, dan penanganan `AbortError` senyap.
- `frontend/src/lib/commandMock.ts` — *mock adapter* terisolasi patuh skema `openapi.json` (3 cabang, 6 bahan, 3 pemasok, 3 skenario preset, generator event 5 tool, approve, dan reset).
- `frontend/src/lib/format.ts` — helper kecil pemformat rupiah (`Intl.NumberFormat('id-ID')`), timestamp ringkas, dan resolver nama lookup (`createReferenceMaps`).
- `frontend/src/components/StatusBadge.tsx` — komponen badge tunggal untuk 8 token resmi `DESIGN.md` + pemetaan semantik `CRITICAL` → `.badge-override`.
- `frontend/src/components/BranchHealthCards.tsx` — grid 3 kartu kesehatan cabang (5 state).
- `frontend/src/components/WhatIfSimulatorPanel.tsx` — 3 tombol skenario preset + tombol & dialog konfirmasi **Reset Data Simulasi** (`role="dialog"`, `aria-modal="true"`).
- `frontend/src/components/AgentThoughtTrace.tsx` — panel 5 langkah *real-time* (`aria-live="polite"`).
- `frontend/src/components/HitlDecisionCard.tsx` — kartu keputusan *Approve* dasar + ringkasan FEFO vs PO + badge `WASTE_RISK_WARNING` + `snapshot_timestamp`.
- `frontend/src/pages/CommandCenterPage.tsx` — orkestrasi state halaman `/`, lookup paralel `Promise.allSettled`, manajemen `AbortController` stream SSE, dan *split-view* responsif.
- `frontend/src/__tests__/sse.test.ts` — tes unit parser SSE (chunk JSON terpotong, multiple event dalam 1 chunk, error HTTP non-2xx, `AbortError`, stream putus sebelum `INTERRUPTED_HITL`).
- `frontend/src/__tests__/CommandCenterPage.test.tsx` — tes interaksi RTL (`read-only` 0 mutasi, 3 skenario preset, konfirmasi *Reset* batal & lanjut + abort stream, aliran 5 tool berhenti wajib di `PENDING_APPROVAL`, *Approve* sukses/gagal `409`/anti-klik ganda, fallback ID slug saat lookup gagal, dan `ApiError` HTML non-JSON).

---

## 5. Rencana Implementasi *Bottom-Up*

1. **Langkah 1 — Kontrak Tipe, Token CSS, & Env Example:**
   - Perbarui `frontend/src/types/api.ts` mengikuti `docs/api/openapi.json` secara persis.
   - Lengkapi `@theme inline` dan 5 kelas badge tersisa di `frontend/src/index.css` (*tanpa* mengubah nilai hex `design-tokens.css`).
   - Tambahkan komentar & flag `VITE_USE_MOCK_API=false` di `frontend/.env.example`.

2. **Langkah 2 — Utility Client, `ApiError`, SSE Helper, & Mock Adapter:**
   - Buat `frontend/src/lib/format.ts` (format rupiah IDR, waktu lokal, & resolver lookup master data).
   - Buat `frontend/src/lib/sse.ts`: `streamAgentEvents({ url, sessionToken, signal, onEvent })` memakai `fetch()` + `TextDecoder({ stream: true })`, split blok `\n\n`, abaikan baris komentar `:`, parse baris `data:`, throw `ApiError` untuk HTTP non-2xx, dan biarkan `AbortError` lewat bersih.
   - Buat `frontend/src/lib/commandMock.ts` yang mereplikasi data sintetis 3 cabang + 6 bahan + 3 pemasok dan alur 3 skenario preset (`DEMAND_SPIKE_DELAY`, `EXPIRY_SURPLUS_RESCUE`, `MOQ_WASTE_TRAP`).
   - Perbarui `frontend/src/lib/api.ts` dengan `ApiError`, `parseErrorResponse()` (baca `response.text()` → `try/catch JSON.parse`), guard `isMockApiEnabled()`, dan 8 fungsi REST kontrak (meneruskan header `X-Demo-Session` bila token tersedia).

3. **Langkah 3 — Komponen UI Atomik (*Warm Culinary Ledger*):**
   - Buat `StatusBadge.tsx` (1 sumber kebenaran pemetaan badge + `CRITICAL` → `.badge-override`).
   - Buat `BranchHealthCards.tsx` (3 kolom desktop → 1 kolom mobile, `.ledger-tabular`, skeleton loading).
   - Buat `WhatIfSimulatorPanel.tsx` (3 tombol preset + dialog konfirmasi *Reset* dengan fokus kembali ke tombol pemicu saat batal/Escape).
   - Buat `AgentThoughtTrace.tsx` (5 langkah tetap sesuai `AgentToolName`, `aria-live="polite"`, banner error + Coba Lagi).
   - Buat `HitlDecisionCard.tsx` (menampilkan perbandingan Transfer FEFO vs PO Pemasok, `WASTE_RISK_WARNING`, `snapshot_timestamp`, & tombol **Approve** anti-klik ganda).

4. **Langkah 4 — Orkestrasi `CommandCenterPage` & Pita Koneksi `App.tsx`:**
   - Buat `frontend/src/pages/CommandCenterPage.tsx` dengan prop `{ demoSessionActive?: boolean; demoSessionToken?: string | null; baseUrl?: string }`, memuat data awal lewat `Promise.allSettled`, mengelola `AbortController` stream SSE (abort otomatis saat *Reset* dan *unmount*), dan menjaga draf tetap berhenti di `PENDING_APPROVAL` hingga pengguna mengklik **Approve**.
   - Perbarui `frontend/src/App.tsx`: render `CommandCenterPage` sebagai area utama dan ubah status koneksi `E1-S1b` menjadi pita tipis 1 baris di bawahnya agar seluruh 6 tes `App.test.tsx` tetap hijau.

5. **Langkah 5 — Pengujian Otomatis & Quality Gate:**
   - Tulis `frontend/src/__tests__/sse.test.ts` dan `frontend/src/__tests__/CommandCenterPage.test.tsx` (lebih baik ditulis lebih dulu saat `/tdd`!).
   - Jalankan verifikasi berurutan: `npm run test`, `npm run build` (`tsc --noEmit && vite build`), dan `python .agents/skills/project-prototype/scripts/finish_lint.py frontend/src/`.

---

## 6. Sisi Gelap & Biaya Laten (Trade-Off Arsitektural)
- **Parser SSE Manual (`sse.ts`):** Lebih tangguh dari `EventSource` karena mendukung header `X-Demo-Session`, status HTTP asli, dan pembatalan pasti — *biayanya* ada ±60–80 baris logika buffer teks yang wajib dijaga tes unit untuk kasus JSON terpotong.
- **Lookup Paralel 3 Master Data:** Membuat Kartu HITL selalu menampilkan nama manusiawi & satuan tanpa mengubah `backend/` — *biayanya* ada 2 request `GET` paralel kecil tambahan saat `/` dibuka.
- **Mock Adapter Terisolasi (`commandMock.ts`):** Memungkinkan kerja paralel hari ini tanpa menunggu `E1-S2`/`E1-S3`, *biayanya* harus tetap diselaraskan dengan `docs/api/openapi.json` dan tetap butuh 1× uji integrasi nyata setelah `E1-S2` & `E1-S3` ter-merge ke `main`.
- **Pita Status Koneksi Ringkas di `App.tsx`:** Menjaga tes regresi `E1-S1b` hijau & membantu deteksi *cold-start* Railway/Render, *biayanya* perlu dijaga sangat tipis secara visual dan dirapikan saat shell 4 menu `E1-S2` masuk `main`.

---

## 7. Checklist Verifikasi & DoD
- [ ] `cd frontend && npm run test` lulus 100% (termasuk 6 tes regresi `App.test.tsx`, `sse.test.ts`, dan `CommandCenterPage.test.tsx`).
- [ ] `cd frontend && npm run build` (`tsc --noEmit && vite build`) selesai dengan Exit Code `0`.
- [ ] `python .agents/skills/project-prototype/scripts/finish_lint.py frontend/src/` → **CLEAN** (`0 blocker`, `0 high`).
- [ ] Verifikasi Invariant: `0` request mutasi saat `demoSessionActive === false`; `Reset` selalu meminta konfirmasi sebelum memanggil API; stream SSE di-abort saat `Reset`/`unmount`; draf wajib berhenti di `PENDING_APPROVAL` (tanpa auto-approve).
- [ ] Bebas hex warna acak di komponen, seluruh angka kuantitas/jam/rupiah memakai `.ledger-tabular`, bebas secret (`GEMINI_API_KEY`, `DATABASE_URL`).
- [ ] Tidak ada perubahan pada `backend/`, `docs/api/openapi.json`, maupun `docs/design/design-tokens.css`.
