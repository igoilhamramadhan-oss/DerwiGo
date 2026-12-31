# [TECH SPEC] [FEAT] Issue #29: Frontend Halaman Logistik Dapur (/logistics) & Jejak Audit (/audit-logs) (E2-S4b)
- **Target GitHub Issue:** #29
- **Branch Terkait:** `feature/issue-29-e2-s4b-frontend-logistics-audit`
- **Traceability (`PRD.md`):** `[Covers: FR-02, FR-11, FR-12, RULE-02, RULE-12]` *(berelasi dengan `UJ-3`)*
- **Arsip Permanen:** `docs/specs/issue-29-feat-e2-s4b-frontend-logistics-audit.md`
- **Prasasti Epik:** `docs/epics/e2-s4-logistics-audit.md` (Fase 2 dari 2; lanjutan dari `E2-S4a` Issue #21)
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 3 temuan CS50 Pedagogy Plan Review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Menuntaskan **Fase 2 Epik `E2-S4`** ([`docs/epics/e2-s4-logistics-audit.md`](../epics/e2-s4-logistics-audit.md)) pada antarmuka React bertema *Warm Culinary Ledger* agar siklus distribusi logistik antar-cabang dan jejak kepatuhan audit terhubung penuh ke API nyata:
1. **Halaman `/logistics` (`LogisticsPage.tsx`):** Menampilkan daftar **Tiket Transfer Internal FEFO** (`IN_TRANSIT` teratas) dan daftar **Purchase Order (PO)** (*read-only* `SENT_TO_MOCK_WEBHOOK`). Saat *Role Switcher* berada pada **Kepala Dapur Cabang** (`KITCHEN_HEAD`), data otomatis difilter ke `?target_branch_id=<cabang_aktif>` dan tombol **"Konfirmasi Barang Diterima"** (`IN_TRANSIT -> RECEIVED`) diaktifkan; pasca konfirmasi sukses, muncul banner *emerald* *inline* memuat ID *batch* baru + tautan ke `/inventory` dan `/audit-logs`, disusul *refresh* daftar & status cabang.
2. **Halaman `/audit-logs` (`AuditLogsPage.tsx`):** Menampilkan tabel/kartu kronologis permanen per sesi dengan filter server `?actor_role=` & `?event_type=` serta baris lipat (*accordion* `aria-expanded`) yang merender rincian label–nilai (`snapshot_timestamp`, `Idempotency Key`, `reject_reason`, dan `metadata_json`) aman di desktop `1280px` maupun mobile `375px`.

### Fakta Audit Fisik (`🟢 Verified`)
- **Backend API `E2-S4a` Sudah Siap ([`backend/app/routers/logistics.py`](../../backend/app/routers/logistics.py), [`audit_logs.py`](../../backend/app/routers/audit_logs.py), [`schemas.py`](../../backend/app/schemas.py#L501-L566)):**
  - `GET /api/logistics/transfers` (`?target_branch_id=&status=`) ➔ `list[TransferTicketResponse]`
  - `GET /api/logistics/purchase-orders` (`?target_branch_id=`) ➔ `list[PurchaseOrderListItem]`
  - `POST /api/logistics/transfers/{ticket_id}/confirm` (`Depends(require_demo_session)`, body opsional `{"branch_id": ...}`) ➔ `TransferConfirmResponse` (`ticket`, `created_batch`, `audit_log_id`, `message`), dengan kemungkinan `401` (`DEMO_SESSION_REQUIRED`), `404` (`TRANSFER_TICKET_NOT_FOUND`), dan `409` (`TRANSFER_ALREADY_RECEIVED`, `TRANSFER_BRANCH_MISMATCH`, `BATCH_ALREADY_EXPIRED`).
  - `GET /api/audit-logs` (`?actor_role=&event_type=&limit=100`) ➔ `list[AuditLogResponse]`.
- **Utilitas & Token CSS Sudah Tersedia:**
  - [`frontend/src/lib/format.ts`](../../frontend/src/lib/format.ts) menyediakan `formatIdr`, `formatQty`, `formatTimestampShort`, dan `formatSnapshotTimestamp`.
  - [`frontend/src/index.css`](../../frontend/src/index.css#L69-L115) sudah mendefinisikan `.badge-transit`, `.badge-received`, `.badge-safe`, `.badge-expiring`, `.badge-override`, `.badge-pending`, dan `.ledger-tabular`.
  - [`frontend/src/context/DemoSessionContext.tsx`](../../frontend/src/context/DemoSessionContext.tsx) menyediakan `sessionToken`, `demoStatus`, `role`, `selectedBranch`, `branchesState`, `branches`, dan `retryBranches()`.
- **Kompatibilitas Tes `E1-S2` ([`NavigationAndDemo.test.tsx`](../../frontend/src/__tests__/NavigationAndDemo.test.tsx#L194-L215)):**
  - Tes eksisting memeriksa keberadaan teks `Fokus Cabang: CBG-B`, `Fokus Cabang: CBG-A`, pesan parameter `?branch=` tidak ditemukan, dan heading `Jejak Audit`.
  - Mock `createApiFetchMock()` di `NavigationAndDemo.test.tsx` saat ini mengembalikan `404` untuk URL yang belum terdaftar — perlu ditambahkan mock array kosong `[]` untuk `/api/logistics/transfers`, `/api/logistics/purchase-orders`, dan `/api/audit-logs` agar navigasi antar-route tetap bersih.
- **Zero Dependensi Eksternal Baru:** Tidak ada perubahan pada `frontend/package.json` maupun folder `backend/`.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/feature-spec` & `/design-review #29`)
1. **Struktur Komponen Modular:** Mengikuti pola `CommandPage.tsx` + `components/command/*`, logika fetch/state dikelola di `LogisticsPage.tsx` & `AuditLogsPage.tsx`, sedangkan tampilan dipecah ke 3 sub-komponen presentasional di `components/logistics/` (`TransferTicketList.tsx`, `PurchaseOrderList.tsx`) dan `components/audit/` (`AuditLogTable.tsx`).
2. **Isu 1 — Sinkronisasi Filter Cabang & Anti-*Stale Fetch* (`/logistics`):** Mode `KITCHEN_HEAD` memanggil API dengan `?target_branch_id=<cabang_aktif>`, mode `MANAGER` mengambil semua cabang tanpa filter `target_branch_id` (tetap menjaga `Fokus Cabang: <CODE>` untuk regresi `E1-S2`), dilindungi `requestSeqRef` + `isMountedRef`.
3. **Isu 2 — *Server-Confirmed Refresh* & Penanganan Error (`POST .../confirm`):** Sukses `200` menampilkan banner *emerald* *inline* (`created_batch.batch_id` + tautan `/inventory` & `/audit-logs`) lalu melakukan *silent refetch* daftar tiket & `retryBranches()`. Error `401` mengarahkan aktivasi ulang demo, dan error `409` menampilkan pesan `role="alert"` + me-refresh daftar tiket agar tidak basi.
4. **Isu 3 — Filter Server `/audit-logs`:** Dropdown filter mengirim query `?actor_role=` & `?event_type=` ke server memakai daftar konstanta 4 peran (`MANAGER`, `KITCHEN_HEAD`, `AI_AGENT`, `SYSTEM`) dan 7 jenis peristiwa berlabel Bahasa Indonesia, dilindungi `requestSeqRef`.
5. **Isu 4 — Detail Lipat Aman `375px` (`<dl>` + JSON Bersarang):** Detail baris `audit-logs` merender pasangan label–nilai (`<dl>`) dengan `font-mono` + `break-all` untuk ID/UUID agar bebas *overflow* di `375px`, serta blok JSON kecil (`whitespace-pre-wrap`) khusus nilai bersarang seperti `risk_reasons`.

---

## 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & *Visual Contract Gate*)

> **Kalibrasi `antislop`:** Gaya *Warm Culinary Ledger* (Light Mode tunggal sesuai `.agents/rules/DESIGN.md`, `0` em dash, kontras WCAG AA `>= 4.5:1`, target sentuh mobile `>= 44px`, dan `cursor: pointer`/`not-allowed`).

### 1. Daftar Field Data yang Sah Tampil
- **Halaman `/logistics` (`LogisticsPage.tsx`):**
  - Header peran & cabang fokus (`Fokus Cabang: <CODE> — <NAMA>`, badge peran `Mode Kepala Dapur` / `Mode Manajer Operasional`), peringatan `?branch=` tidak ditemukan bila ada, serta petunjuk pemindahan peran saat mode `MANAGER`.
  - **Banner Sukses Konfirmasi (`TransferConfirmResponse`):** Pesan konfirmasi server (`message`), `created_batch.batch_id` (`.font-mono`), kuantitas + satuan (`formatQty`), serta tautan cepat ke `/inventory` & `/audit-logs`.
  - **Daftar Tiket Transfer (`TransferTicketList.tsx`):** `ticket_id` singkat, `status` (`badge-transit` untuk `IN_TRANSIT`, `badge-received` untuk `RECEIVED`), `ingredient_name`, `qty` + `ingredient_unit` (`.ledger-tabular`), `source_branch_name` ➔ `target_branch_name`, `locked_batch_id` (`.font-mono`), `hours_to_expiry` + `expiry_badge` (`badge-safe` / `badge-expiring`), `created_at` / `received_at` (`formatSnapshotTimestamp`).
  - **Daftar Purchase Order (`PurchaseOrderList.tsx`):** `po_id` singkat, `supplier_name`, `target_branch_name`, `ingredient_name`, `qty` + `ingredient_unit`, `total_cost_idr` (`formatIdr`, `.ledger-tabular`), `idempotency_key` singkat (`.font-mono`), `status` (`SENT_TO_MOCK_WEBHOOK`), lencana `duplicate_prevented` bila `true`, dan `created_at`.
- **Halaman `/audit-logs` (`AuditLogsPage.tsx` & `AuditLogTable.tsx`):**
  - **Kontrol Filter:** Dropdown `Peran Aktor` (`Semua Peran`, `MANAGER`, `KITCHEN_HEAD`, `AI_AGENT`, `SYSTEM`) dan `Jenis Peristiwa` (`Semua Peristiwa`, `HITL_APPROVED`, `HITL_MANUAL_OVERRIDE`, `PREFLIGHT_STALE_BLOCKED`, `HITL_REJECTED`, `HITL_REJECT_LIMIT_REACHED`, `PO_DUPLICATE_PREVENTED`, `TRANSFER_RECEIVED`).
  - **Baris Log Kronologis:** `created_at` (`formatSnapshotTimestamp`), `actor_role`, `event_type` berlabel Bahasa Indonesia, lencana `MANUAL_OVERRIDE` (`badge-override`) bila `manual_override === true`, dan `summary`.
  - **Panel Detail Lipat (`<dl>`):** `id`, `snapshot_timestamp`, `idempotency_key` (`.font-mono break-all`), `reject_reason` (bila ada), serta seluruh kunci `metadata_json` (nilai datar sebagai teks/angka, nilai bersarang seperti `risk_reasons` dalam `<pre className="whitespace-pre-wrap break-words">`).

### 2. Daftar Tombol Aksi & Handler / Endpoint Tujuan
| Tombol Aksi | Komponen | Handler / Endpoint Tujuan | Kondisi `disabled` |
| :--- | :--- | :--- | :--- |
| **Konfirmasi Barang Diterima** | `TransferTicketList` | `POST /api/logistics/transfers/{ticket_id}/confirm` (`{"branch_id": focusedBranch.id}`) | `!demoStatus.session_active \|\| role !== 'KITCHEN_HEAD' \|\| ticket.status !== 'IN_TRANSIT' \|\| confirmingTicketId !== null` |
| **Segarkan Logistik** | `LogisticsPage` | Refetch paralel `GET /api/logistics/transfers` & `GET /api/logistics/purchase-orders` | `isLoading` |
| **Coba Lagi** *(saat error fetch)* | `LogisticsPage` / `AuditLogsPage` | Panggil ulang fungsi fetch halaman terkait | `isLoading` |
| **Lihat / Tutup Detail** *(per baris audit)* | `AuditLogTable` | Toggle `expandedIds` lokal (`aria-expanded`) | Tidak pernah |
| **Segarkan Jejak Audit** | `AuditLogsPage` | Refetch `GET /api/audit-logs?actor_role=...&event_type=...` | `isLoading` |

### 3. Spesifikasi 5 State Wajib
1. **Default:** Tiket transfer tampil (`IN_TRANSIT` teratas) beserta daftar PO dan baris audit log terbaru-di-atas memakai token `.ledger-card` & `.ledger-tabular`.
2. **Loading:** *Skeleton* krem (`bg-bg-inset`) tanpa lompatan layout.
3. **Empty:** Kotak info ramah menyebut belum ada tiket transfer / PO / catatan audit + tautan langsung ke `/` (*"Buka Layar Komando"*).
4. **Error:** Kotak `role="alert"` (`bg-danger-50 text-danger-700`) berisi pesan error ter-sanitasi + tombol **"Coba Lagi"**.
5. **Focus / Disabled:** `ledger-focus-ring` di semua tombol/select/link, tombol konfirmasi nonaktif jelas (`cursor-not-allowed`) saat mode *Read-Only Preview* atau `MANAGER`, dan label `Sedang mengonfirmasi…` saat *in-flight*.

### 4. *Visual Scope Lock*
Dilarang menambah tab/modal pop-up baru, grafik chart eksternal, form edit PO, atau tombol hapus/edit pada `/audit-logs` (harus tetap *append-only*).

### 5. Prototype Manifest (*Visual Contract Gate*)
- **Mode Prototyping:** Jalur Fallback Terstruktur (`DESIGN.md` *Warm Culinary Ledger*, Light Mode tunggal, `1280px` & `375px`).
- **Daftar Frame State Terverifikasi:** Frame 1 (`/logistics` Default & Read-Only/Manajer), Frame 2 (`/logistics` Banner Sukses Emerald + `RECEIVED`), Frame 3 (`/logistics` & `/audit-logs` Empty & Error State), Frame 4 (`/audit-logs` Filter + Detail Lipat `<dl>`).
- **Pengecualian `[PROTOTYPE-ONLY]`:** `0` kontrol non-kontrak.
- **Status Gerbang:** `✅ VISUAL CONTRACT: PASS` *(disahkan 2026-12-31, siap masuk `/tdd` atau `/execute`)*.

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* & Kompromi)
- **Zero Dependensi Baru:** Tidak menambah paket di `frontend/package.json` (0 tambahan *bundle size*).
- **Daftar 7 Event Tetap di Frontend:** Dropdown `event_type` memakai konstanta berlabel ramah di frontend; jika backend menambah jenis peristiwa baru di masa depan, konstanta ini perlu ikut diperbarui.
- **Refetch Ganda Pasca Konfirmasi:** Memanggil ulang daftar transfer + `retryBranches()` pasca `POST .../confirm` menambah 2 request `GET` ringan demi menjamin status cabang di `/` selalu sinkron tanpa *reload* manual.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi (5 Berkas)
- `frontend/src/types/api.ts` — tambah tipe `InventoryBatchResponse`, `TransferTicketStatus`, `TransferTicketResponse`, `TransferConfirmRequest`, `TransferConfirmResponse`, `PurchaseOrderListItem`, `AuditActorRole`, dan `AuditLogResponse`.
- `frontend/src/lib/api.ts` — tambah `fetchLogisticsTransfers`, `fetchLogisticsPurchaseOrders`, `confirmLogisticsTransfer`, dan `fetchAuditLogs`.
- `frontend/src/pages/LogisticsPage.tsx` — implementasi penuh `/logistics` (sinkron `Role Switcher` & `?branch=`, `requestSeqRef`, banner sukses *inline*, `TransferTicketList`, `PurchaseOrderList`, *empty/error state*).
- `frontend/src/pages/AuditLogsPage.tsx` — implementasi penuh `/audit-logs` (filter server `actor_role` & `event_type`, `requestSeqRef`, `AuditLogTable`, *empty/error state*).
- `frontend/src/__tests__/NavigationAndDemo.test.tsx` — tambahkan mock `[]` untuk endpoint `/api/logistics/transfers`, `/api/logistics/purchase-orders`, dan `/api/audit-logs` agar `createApiFetchMock()` tidak mengembalikan `404` saat navigasi tes `E1-S2`.

### Berkas Baru yang Dibuat (4 Berkas)
- `frontend/src/components/logistics/TransferTicketList.tsx` — komponen kartu/daftar tiket transfer FEFO beserta tombol konfirmasi per tiket.
- `frontend/src/components/logistics/PurchaseOrderList.tsx` — komponen daftar Purchase Order *read-only* dengan format rupiah dan kunci idempotensi.
- `frontend/src/components/audit/AuditLogTable.tsx` — komponen tabel/kartu log kronologis dengan tombol lipat detail `<dl>` aman `375px`.
- `frontend/src/__tests__/LogisticsAndAudit.test.tsx` — suite uji `Vitest` lengkap untuk seluruh AC-1 s.d. AC-4.

### Scope OUT (Dilarang Disentuh)
- Seluruh direktori `backend/` dan `docs/api/openapi.json`.
- `frontend/src/pages/CommandPage.tsx`, `InventoryPage.tsx`, dan indikator kuota `E3-S1b`.

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita lengkapi **kamus tipe & saluran API** (`types/api.ts`, `lib/api.ts`) dulu, bangun **3 komponen tampilan** (`TransferTicketList`, `PurchaseOrderList`, `AuditLogTable`), rakit di **2 halaman** (`LogisticsPage`, `AuditLogsPage`), lalu kunci seluruh perilaku dengan **tes `Vitest`** dan **verifikasi visual Tier 4**.

### Langkah 1 — Lapisan Tipe & Klien API (`frontend/src/types/api.ts`, `frontend/src/lib/api.ts`)
1. **`frontend/src/types/api.ts`:** Tambahkan interface & union types yang persis cocok dengan `backend/app/schemas.py` (`E2-S4a` + `InventoryBatchResponse`).
2. **`frontend/src/lib/api.ts`:**
   - `fetchLogisticsTransfers(params?: { targetBranchId?: string | null; status?: TransferTicketStatus | null }, baseUrl?: string): Promise<ApiResult<TransferTicketResponse[]>>`
   - `fetchLogisticsPurchaseOrders(targetBranchId?: string | null, baseUrl?: string): Promise<ApiResult<PurchaseOrderListItem[]>>`
   - `confirmLogisticsTransfer(ticketId: string, branchId: string | null, sessionToken: string | null, baseUrl?: string): Promise<ApiResult<TransferConfirmResponse>>` (mengirim header `X-Demo-Session` dan body `{"branch_id": branchId}`).
   - `fetchAuditLogs(params?: { actorRole?: AuditActorRole | null; eventType?: string | null; limit?: number }, baseUrl?: string): Promise<ApiResult<AuditLogResponse[]>>`

### Langkah 2 — Lapisan Komponen Presentasional (`components/logistics/*`, `components/audit/*`)
1. **`TransferTicketList.tsx`:** Merender daftar tiket dengan status badge `.badge-transit` / `.badge-received`, badge kedaluwarsa donor, kuantitas `.ledger-tabular`, serta tombol **"Konfirmasi Barang Diterima"** (`min-h-11 lg:min-h-10`) yang menampilkan label `Sedang mengonfirmasi…` saat `confirmingTicketId === ticket.ticket_id`.
2. **`PurchaseOrderList.tsx`:** Merender daftar PO *read-only* lengkap dengan pemasok, cabang tujuan, kuantitas, biaya (`formatIdr`), `Idempotency Key` singkat + `title` penuh, serta lencana `DUPLIKAT DICEGAH` bila `duplicate_prevented === true`.
3. **`AuditLogTable.tsx`:** Menyimpan mapping label event & peran, merender baris log kronologis + lencana `MANUAL_OVERRIDE` bila `manual_override === true`, serta panel detail lipat (`<dl>` + `break-all` untuk UUID/ID + `<pre>` hanya untuk nilai bersarang seperti `risk_reasons`).

### Langkah 3 — Lapisan Halaman & Integrasi Konteks (`LogisticsPage.tsx`, `AuditLogsPage.tsx`)
1. **`LogisticsPage.tsx`:**
   - Pertahankan logika `queryMatchedBranch` & `hasInvalidQueryBranch` + heading `Fokus Cabang: <CODE>`.
   - Satukan 3 pemicu fetch (`useEffect`, tombol **Segarkan Logistik**, dan *silent refetch* pasca konfirmasi) ke 1 helper `loadLogisticsData({ silent })` yang menjalankan `Promise.all` (`fetchLogisticsTransfers` + `fetchLogisticsPurchaseOrders`) dengan `requestSeqRef` + `isMountedRef`.
   - Pada mode `KITCHEN_HEAD`, tunda pemanggilan `loadLogisticsData` hingga `branchesState.status === 'ready'` dan `focusedBranch !== null` (cegah request nyasar tanpa `?target_branch_id=` saat `branchesState` masih `loading` atau `error`).
   - Handler `handleConfirmTicket(ticketId)` mengunci `confirmingTicketId`, memanggil `confirmLogisticsTransfer(...)`, menampilkan banner sukses *emerald* (atau `role="alert"` berpola `formatAuthAwareError` pada `401` yang mengarahkan klik **Aktifkan Sesi Demo (1-Klik)** di bilah atas, serta pesan server + *silent refetch* pada `409`), lalu menjalankan `loadLogisticsData({ silent: true })` & `retryBranches()`.
2. **`AuditLogsPage.tsx`:**
   - Sediakan kontrol filter `actor_role` & `event_type` + tombol **"Segarkan Jejak Audit"**.
   - Muat `fetchAuditLogs` via `requestSeqRef` + `isMountedRef`, dan render `AuditLogTable` lengkap dengan state *Loading / Empty / Error*.

### Langkah 4 — Lapisan Pengujian (`NavigationAndDemo.test.tsx`, `LogisticsAndAudit.test.tsx`)
1. Perbarui `createApiFetchMock()` di `NavigationAndDemo.test.tsx` untuk mengembalikan `[]` pada rute baru.
2. Buat `LogisticsAndAudit.test.tsx` menguji:
   - Mode *Read-Only Preview* (`GET` tampil, tombol konfirmasi `disabled`).
   - Mode `MANAGER` (lintas cabang tanpa `?target_branch_id=`, petunjuk pindah peran).
   - Mode `KITCHEN_HEAD` (filter `?target_branch_id=CBG-B`, klik **"Konfirmasi Barang Diterima"** ➔ kirim `branch_id: "CBG-B"` + `X-Demo-Session`, banner *batch* baru, refetch daftar menjadi `RECEIVED`).
   - Error `409` & error jaringan `503` + tombol **"Coba Lagi"**, serta *Empty state* dengan tautan ke `/`.
   - `/audit-logs`: filter `?actor_role=` & `?event_type=`, lencana `MANUAL_OVERRIDE`, serta tombol detail `aria-expanded` merender `created_batch_id` datar dan `risk_reasons` bersarang dengan aman.

---

## 6. Matriks Verifikasi & Kriteria Kelayakan (*Four-Tier Quality Gate*)
- **Tier 1 (Typecheck):** `npx tsc -p tsconfig.app.json --noEmit` (di `frontend/`) ➔ `0` error.
- **Tier 2 (Automated Tests):** `npm test` (`Vitest` di `frontend/`) ➔ 100% lulus seluruh suite.
- **Tier 3 (Production Build):** `npm run build` (di `frontend/`) ➔ Exit Code `0`.
- **Tier 4 (Visual & Responsive Gate):** Pemeriksaan di desktop `1280px` & mobile `375px` (`0` *horizontal overflow*, kontras WCAG AA, konsisten *Warm Culinary Ledger*).
