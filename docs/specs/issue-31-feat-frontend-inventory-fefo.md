# [TECH SPEC] [FEAT] Issue #31: Frontend `/inventory` — Tabel Batch FEFO, POS Manual & Riwayat, serta Katalog Pemasok (E2-S3b)
- **Target GitHub Issue:** #31
- **Branch Terkait:** `feature/issue-31-frontend-inventory-fefo`
- **Traceability (`PRD.md`):** `[Covers: FR-03, FR-04, FR-14, RULE-02, RULE-11]`
- **Arsip Permanen:** `docs/specs/issue-31-feat-frontend-inventory-fefo.md`

---

## 1. Tujuan & Konsensus Desain
Mengubah halaman placeholder `/inventory` menjadi ruang kerja operasional 3 tab (*Warm Culinary Ledger*) yang terhubung penuh ke Backend API `E2-S3a` (Issue #6):
1. **3 Tab Navigasi:** `Batch FEFO` (default aktif) | `POS Manual & Riwayat` | `Katalog Pemasok`. Tombol placeholder *Tambah Data Master* dipertahankan sebagai penanda ruang untuk Fase 3 (`E2-S5b`).
2. **Eager Fetch Paralel (`Promise.all`):** Saat `/inventory` dibuka, ambil `batches`, `sales-logs`, `mock-suppliers/catalog`, dan `ingredients` secara paralel agar perpindahan tab instan (0 ms tunggu).
3. **Sinkronisasi Filter Cabang (`useSearchParams`):** Dropdown cabang terhubung dua arah dengan `?branch_id=...`; filter `ingredient_id` disimpan di `useState` lokal.
4. **Umpan Balik POS Manual (`201 Created`):** Tetap di tab `POS Manual & Riwayat`, tampilkan notifikasi sukses + tombol cepat *"Lihat di Tab Batch FEFO"*, lalu *refresh* otomatis `batches`, `sales-logs`, dan `branches`.
5. **Mode *Read-Only Preview* (`RULE-02`):** Seluruh `GET` bebas diakses tanpa login. Form POS tetap terlihat, tetapi tombol simpan `disabled` saat `session_active = false`.

---

## 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & Visual Contract Gate)
1. **Field Data yang Sah Tampil:**
   - **Tab `Batch FEFO`:** `batch_id`, `branch_name`, `ingredient_name`, `remaining_qty` + `unit`, `expires_at`, `hours_to_expiry`, `status_badge` (`SAFE` | `EXPIRING_SOON` | `CRITICAL`).
   - **Tab `POS Manual & Riwayat`:**
     - Form: `branch_id` (select), `ingredient_id` (select), `qty_used` (number `> 0`), `note` (text opsional).
     - Riwayat: `recorded_at`, nama cabang (`branch_id` fallback), nama bahan (`ingredient_id` fallback), `qty_used`, `note`.
   - **Tab `Katalog Pemasok`:** `name`, `tier` (`PRIMARY` | `BACKUP` | `EMERGENCY`), `target_ingredient_name` (atau umum), `effective_unit_price_idr` (atau `unit_price_idr`), `moq_qty`, `lead_time_hours`, `is_mock_api`.
2. **Tombol Aksi & Handler/Endpoint Tujuan:**
   - Tab switcher (`Batch FEFO` | `POS Manual & Riwayat` | `Katalog Pemasok`) → state lokal `activeTab`.
   - Dropdown filter cabang → update `useSearchParams` (`?branch_id=...`).
   - Dropdown filter bahan baku → update `selectedIngredientId` lokal.
   - Tombol **Catat Penjualan POS** → `POST /api/sales-logs` (dengan header `X-Demo-Session`).
   - Tombol **Lihat di Tab Batch FEFO** (pada alert sukses POS) → pindah `activeTab` ke `'batches'`.
   - Tombol **Coba Lagi** (pada alert error) → panggil ulang `loadInventoryData()`.
   - Tombol **Tambah Data Master** → tetap placeholder penanda `E2-S5b` (`disabled` saat *read-only*).
3. **5 State Wajib:**
   - **Default:** Tabel & form *Warm Culinary Ledger* (`ledger-card`, `ledger-panel`, badge `badge-safe`/`badge-expiring`/`badge-override`).
   - **Loading:** Indikator teks *"Memuat data inventaris…"* dan blok skeleton sederhana saat *eager fetch* awal.
   - **Empty:** Pesan ramah saat daftar *batch*, riwayat POS, atau katalog pemasok kosong untuk filter yang dipilih.
   - **Error:** Alert merah (`role="alert"`) + tombol **Coba Lagi**. Saat `POST /api/sales-logs` gagal (`409 Conflict` atau jaringan), input form tetap dipertahankan.
   - **Focus:** Seluruh tombol, tab, input, dan select menggunakan class `ledger-focus-ring`.
4. **Visual Scope Lock:** Dilarang menambah form Tambah/Edit/Hapus Master Data, modal konfirmasi hapus `409` (`RULE-11`), atau mengubah skema Backend (milik `E2-S5b`).

### Prototype Manifest (Penpot Live Canvas)
- **File / Page:** `DerwiGo` → `E2-S3b - Inventaris Batch FEFO, POS Manual, & Pemasok`
- **Acuan Token:** `.agents/rules/DESIGN.md` (*Warm Culinary Ledger*, Light Mode tunggal).
- **Boards / Frames:**
  1. `Inventory — Tab 1: Batch FEFO` (`1280×760`)
  2. `Inventory — Tab 2: POS Manual & Riwayat` (`1280×760`)
  3. `Inventory — Tab 3: Katalog Pemasok` (`1280×760`)
- **Interaction Wiring:** 6 kabel klik tab aktif (`batches ↔ pos ↔ suppliers`).
- **Status Gate:** `✅ VISUAL CONTRACT: PASS`

---

## 2. Blast Radius & Urutan Implementasi *Bottom-Up*

### Berkas Lama yang Dimodifikasi
1. `frontend/src/types/api.ts` — Tambah tipe `IngredientResponse`, `SupplierCatalogItem`, `InventoryBatchResponse`, `SalesLogCreate`, `SalesLogItem`, `SalesLogResponse` (100% selaras `backend/app/schemas.py`).
2. `frontend/src/lib/api.ts` — Tambah helper `fetchIngredients`, `fetchBatches`, `fetchSalesLogs`, `recordManualSale`, dan `fetchMockSupplierCatalog` memakai pola `ApiResult<T>`, `requestWithTimeout`, `buildAuthHeaders`, dan `parseErrorResponse`.
3. `frontend/src/pages/InventoryPage.tsx` — Integrasikan 3 tab navigasi, filter cabang/bahan tersinkron URL, *eager fetch* paralel `Promise.all`, refresh otomatis setelah POS `201`, serta state *Loading/Empty/Error*.

### Berkas Baru yang Dibuat
4. `frontend/src/components/inventory/BatchFefoTable.tsx` — Tabel *batch* FEFO responsif (`overflow-x-auto`) terurut `expires_at ASC` dari server.
5. `frontend/src/components/inventory/PosManualPanel.tsx` — Form simulasi POS manual (validasi `branch_id`, `ingredient_id`, `qty_used > 0`, preservasi input saat `409`, `disabled` saat *read-only*) + daftar riwayat penjualan POS.
6. `frontend/src/components/inventory/SupplierCatalogTable.tsx` — Tabel katalog 3 pemasok *Mock API* (`effective_unit_price_idr`, `price_multiplier`, `moq_qty`, `lead_time_hours`).
7. `frontend/src/__tests__/InventoryPage.test.tsx` — Uji komponen Vitest + RTL:
   - Render 3 tab dengan `Batch FEFO` aktif default & urutan FEFO terjaga.
   - Filter `?branch_id=...` tersinkron dengan dropdown & data.
   - Mode *read-only preview* menonaktifkan tombol submit POS.
   - Submit POS manual `201 Created` menampilkan banner sukses + tombol pindah ke tab `Batch FEFO` + refresh data.
   - Submit POS manual `409 Conflict` menampilkan pesan error merah & mempertahankan input form.
   - State *Loading*, *Empty*, dan *Error* + tombol **Coba Lagi**.

---

## 3. Sisi Gelap & Biaya Laten
- Tidak ada dependensi library eksternal baru (*bundle size* delta = 0).
- *Eager fetch* paralel menambah 2 request ringan (`sales-logs`, `mock-suppliers/catalog`) saat `/inventory` dibuka, namun sebanding dengan perpindahan tab instan untuk skala demo 3 cabang.

---

## 4. Verifikasi Tier 1–3
- TypeScript check & linter frontend: `npm run build` / `npm run lint` (dalam `frontend/`).
- Unit & Component test: `npm test -- --run` (Vitest).
- Tidak ada perubahan Backend (`pytest` / `openapi.json` tidak terpengaruh).
