# [TECH SPEC] [FEAT] Issue #35: Frontend CRUD Master Data di `/inventory` & Dialog Konflik 409 (E2-S5b)
- **Target GitHub Issue:** #35
- **Branch Terkait:** `feature/issue-35-frontend-master-data-crud`
- **Traceability (`PRD.md`):** `[Covers: FR-15, RULE-02, RULE-11]`
- **Arsip Permanen:** `docs/specs/issue-35-feat-frontend-master-data-crud.md`

---

## 1. Tujuan & Konsensus Desain
Menutup **Epik `E2-S3 & E2-S5`** dengan menambahkan tab ke-4 **`Master Data`** di `/inventory`:
1. **3 Sub-Tab:** `Cabang` | `Bahan Baku` | `Pemasok`.
2. **Form Inline Tambah / Edit:** Satu form sederhana per entitas selaras Pydantic `BranchCreate`, `IngredientCreate`, dan `SupplierCreate`.
3. **Proteksi Hapus & Dialog Konflik `409` (`RULE-11`):** Klik **Hapus** → dialog konfirmasi → `DELETE` → bila `409 Conflict`, tampilkan dialog peringatan konflik (`role="alertdialog"`) berisi pesan alasan spesifik dari server.
4. **Refresh Lintas Tab:** Setelah mutasi `POST`/`PUT`/`DELETE` sukses (`200`/`201`), panggil `loadInventoryData()` + `retryBranches()`.
5. **Mode *Read-Only Preview* (`RULE-02`):** Daftar tetap tampil publik; tombol Tambah, Edit, dan Hapus `disabled` saat `session_active = false`.

---

## 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & Visual Contract Gate)
1. **Field Data yang Sah Tampil:**
   - **Cabang:** `code`, `name`, `location`, `transfer_cost_base_idr`.
   - **Bahan Baku:** `sku`, `name`, `unit`, `default_shelf_life_hours`, `safety_stock_qty`, `unit_cost_idr`.
   - **Pemasok:** `name`, `tier` (`PRIMARY`/`BACKUP`/`EMERGENCY`), `ingredient_id` (opsional), `unit_price_idr`, `price_multiplier`, `moq_qty`, `lead_time_hours`.
2. **Tombol Aksi & Endpoint:**
   - Header **Tambah Data Master** → pindah ke tab `Master Data`.
   - Sub-tab `Cabang` | `Bahan Baku` | `Pemasok`.
   - **Tambah / Simpan** → `POST /api/{branches|ingredients|suppliers}` atau `PUT /api/{...}/{id}` (`X-Demo-Session`).
   - **Edit** → buka form terisi data baris terpilih.
   - **Hapus** → dialog konfirmasi → `DELETE /api/{...}/{id}` (`X-Demo-Session`).
   - **Tutup** pada dialog konflik `409` (`role="alertdialog"`).
3. **5 State Wajib:** *Default*, *Loading*, *Empty*, *Error / 409 Conflict Dialog*, *Focus/Disabled*.
4. **Visual Scope Lock:** Tidak mengubah skema Backend maupun halaman `/logistics` & `/audit-logs`.

---

## 2. Blast Radius & Urutan Implementasi *Bottom-Up*

### Berkas Lama yang Dimodifikasi
1. `frontend/src/types/api.ts` — Tambah `BranchCreate`, `IngredientCreate`, `SupplierCreate`, `MessageResponse`.
2. `frontend/src/lib/api.ts` — Tambah 9 helper CRUD (`createBranch`, `updateBranch`, `deleteBranch`, `createIngredient`, `updateIngredient`, `deleteIngredient`, `createSupplier`, `updateSupplier`, `deleteSupplier`).
3. `frontend/src/pages/InventoryPage.tsx` — Tambah tab ke-4 `Master Data`, arahkan tombol `Tambah Data Master` ke tab tersebut, serta fetch `fetchSuppliers()`.

### Berkas Baru yang Dibuat
4. `frontend/src/components/inventory/MasterDataPanel.tsx` — 3 sub-tab (`Cabang`, `Bahan Baku`, `Pemasok`), form inline Tambah/Edit, dialog konfirmasi Hapus, dan dialog peringatan konflik `409` (`RULE-11`).
5. `frontend/src/__tests__/MasterDataPanel.test.tsx` — Uji Vitest + RTL:
   - Render tab `Master Data` & 3 sub-tab (`Cabang`, `Bahan Baku`, `Pemasok`).
   - Guard *read-only preview* menonaktifkan tombol Tambah/Edit/Hapus.
   - Create cabang `201 Created` memanggil `POST /api/branches` & menampilkan pesan sukses.
   - Delete yang dibalas `409 Conflict` membuka dialog `role="alertdialog"` berisi alasan dari server.

---

## 3. Verifikasi Tier 1–3
- Static UI Lint: `python .agents/skills/project-review/scripts/finish_lint.py frontend/src/components/inventory/MasterDataPanel.tsx frontend/src/pages/InventoryPage.tsx`
- Unit & Component Tests: `npm --prefix frontend test -- --run`
- Production Build & Typecheck: `npm --prefix frontend run build`
