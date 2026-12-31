# [TECH SPEC] [FEAT] Issue #33: Frontend `/logistics` & `/audit-logs` — Konfirmasi Transfer FEFO, Daftar PO, & Jejak Audit (E2-S4b)
- **Target GitHub Issue:** #33
- **Branch Terkait:** `feature/issue-33-frontend-logistics-audit`
- **Traceability (`PRD.md`):** `[Covers: FR-02, FR-11, FR-12, RULE-02, RULE-12]`
- **Arsip Permanen:** `docs/specs/issue-33-feat-frontend-logistics-audit.md`

---

## 1. Tujuan & Konsensus Desain
Mengubah halaman placeholder `/logistics` dan `/audit-logs` menjadi antarmuka *Warm Culinary Ledger* yang terhubung penuh ke Backend API `E2-S4a` (Issue #21):
1. **`/logistics` (2 Tab Navigasi):** `Tiket Transfer FEFO` (default aktif) | `Daftar PO Pemasok`, *eager fetch* paralel (`Promise.all`).
2. **Filter Otomatis *Role Switcher*:** Saat `role === 'KITCHEN_HEAD'`, kirim `?target_branch_id=<cabang_aktif>` ke endpoint transfer & PO, serta aktifkan tombol **Konfirmasi Barang Diterima** hanya pada tiket `IN_TRANSIT` milik cabang tersebut saat `session_active = true`.
3. **Konfirmasi Penerimaan (`200 OK`):** Kirim `POST /api/logistics/transfers/{ticket_id}/confirm` dengan body `{"branch_id": "<cabang_aktif>"}` dan header `X-Demo-Session`. Tampilkan banner sukses berisi `created_batch.batch_id` baru, lalu *refresh* daftar transfer & kesehatan cabang (`retryBranches()`).
4. **`/audit-logs` (Append-Only):** Tabel kronologis permanen dengan filter `actor_role` (`MANAGER` / `KITCHEN_HEAD` / `AGENT`), filter `event_type`, dan tombol **Segarkan Jejak Audit** yang selalu aktif (termasuk mode *read-only preview*). Menampilkan badge `MANUAL_OVERRIDE` dan `idempotency_key` bila tersedia.

---

## 🎨 Kontrak Antarmuka (Input Wajib untuk `/prototype` & Visual Contract Gate)
1. **Field Data yang Sah Tampil:**
   - **Tab `Tiket Transfer FEFO`:** `ticket_id`, `source_branch_name`, `target_branch_name`, `locked_batch_id`, `ingredient_name`, `qty` + `ingredient_unit`, `expires_at` / `hours_to_expiry`, `expiry_badge`, `status` (`IN_TRANSIT` | `RECEIVED`).
   - **Tab `Daftar PO Pemasok`:** `po_id`, `supplier_name`, `target_branch_name`, `ingredient_name`, `qty` + `ingredient_unit`, `total_cost_idr`, `idempotency_key`, `duplicate_prevented`, `status`, `created_at`.
   - **`/audit-logs`:** `created_at`, `event_type`, `actor_role`, `summary`, `manual_override` (badge `MANUAL_OVERRIDE`), `idempotency_key`, `reject_reason`.
2. **Tombol Aksi & Handler/Endpoint Tujuan:**
   - Tab switcher (`Tiket Transfer FEFO` | `Daftar PO Pemasok`) → state lokal `activeTab`.
   - Tombol **Konfirmasi Barang Diterima** → `POST /api/logistics/transfers/{ticket_id}/confirm`.
   - Select filter `actor_role` & input/select filter `event_type` → `GET /api/audit-logs?...`.
   - Tombol **Segarkan Jejak Audit** → panggil ulang `loadAuditLogs()`.
   - Tombol **Coba Lagi** (pada alert error) → panggil ulang fetch terkait.
3. **5 State Wajib:**
   - **Default:** Tabel *Warm Culinary Ledger* (`ledger-card`, `ledger-panel`, badge `badge-transit`/`badge-received`/`badge-override`).
   - **Loading:** Indikator *"Memuat data logistik…"* / *"Memuat jejak audit…"* + skeleton krem.
   - **Empty:** Pesan ramah saat tidak ada tiket transfer, PO, atau jejak audit untuk filter aktif.
   - **Error:** Alert merah (`role="alert"`) + tombol **Coba Lagi** (dan alert merah ramah untuk konflik `409`).
   - **Focus / Disabled:** Seluruh tombol, tab, select memakai `ledger-focus-ring`; tombol konfirmasi `disabled` saat *read-only preview* atau *Mode Manajer Operasional*.
4. **Visual Scope Lock:** Tidak menyentuh `/inventory` atau menambah form CRUD Master Data (milik `E2-S5b`).

### Prototype Manifest (Fallback Blueprint)
- **Mode:** Fallback Wireframe Terstruktur (Penpot MCP sedang offline).
- **Acuan Token:** `.agents/rules/DESIGN.md` (*Warm Culinary Ledger*, Light Mode tunggal).
- **Frame / State Tercakup:** `/logistics` (2 tab: `Tiket Transfer FEFO` & `Daftar PO Pemasok`) + `/audit-logs` (tabel kronologis + filter) × 5 State (`Default`, `Loading`, `Empty`, `Error`, `Focus/Disabled`).
- **Status Gate:** `✅ VISUAL CONTRACT: PASS`

---

## 2. Blast Radius & Urutan Implementasi *Bottom-Up*

### Berkas Lama yang Dimodifikasi
1. `frontend/src/types/api.ts` — Tambah `TransferTicketStatus`, `AuditActorRole`, `TransferTicketResponse`, `TransferConfirmRequest`, `TransferConfirmResponse`, `PurchaseOrderListItem`, `AuditLogResponse`.
2. `frontend/src/lib/api.ts` — Tambah `fetchTransferTickets`, `confirmTransferTicket`, `fetchPurchaseOrders`, `fetchAuditLogs`.
3. `frontend/src/pages/LogisticsPage.tsx` — Integrasikan 2 tab, sinkronisasi *Role Switcher* & `?branch=...`, *eager fetch*, banner sukses `created_batch`, serta state *Loading/Empty/Error*.
4. `frontend/src/pages/AuditLogsPage.tsx` — Integrasikan tabel kronologis, filter `actor_role` & `event_type`, tombol *Segarkan Jejak Audit* (selalu aktif), serta state *Loading/Empty/Error*.

### Berkas Baru yang Dibuat
5. `frontend/src/components/logistics/TransferTicketsTable.tsx` — Tabel tiket transfer FEFO + tombol **Konfirmasi Barang Diterima** per baris `IN_TRANSIT`.
6. `frontend/src/components/logistics/PurchaseOrdersTable.tsx` — Tabel daftar PO pemasok lengkap dengan `idempotency_key` & status anti-ganda.
7. `frontend/src/__tests__/LogisticsAndAudit.test.tsx` — Uji komponen Vitest + RTL:
   - Render 2 tab `/logistics` dengan `Tiket Transfer FEFO` aktif default & `GET` terbuka publik.
   - Tombol konfirmasi `disabled` saat *read-only preview* maupun *Mode Manajer Operasional*.
   - Konfirmasi `200 OK` saat *Kepala Dapur Cabang* aktif menampilkan `created_batch.batch_id` & memperbarui daftar.
   - Error `409` menampilkan alert merah (`role="alert"`).
   - `/audit-logs` merender baris kronologis, badge `MANUAL_OVERRIDE`, filter `actor_role`, serta tombol *Segarkan Jejak Audit* aktif saat *read-only*.
   - State *Loading*, *Empty*, dan *Error* + tombol **Coba Lagi**.

---

## 3. Sisi Gelap & Biaya Laten
- Nol dependensi eksternal baru (*bundle size* delta = 0).
- Filter cabang di `/logistics` otomatis mengikuti *Role Switcher* sehingga Manajer perlu beralih peran ke Kepala Dapur Cabang untuk mengonfirmasi barang tiba (sesuai aturan pemisahan peran `FR-02`).

---

## 4. Verifikasi Tier 1–3
- Static UI Lint: `python .agents/skills/project-review/scripts/finish_lint.py frontend/src/components/logistics frontend/src/pages/LogisticsPage.tsx frontend/src/pages/AuditLogsPage.tsx`
- Unit & Component Tests: `npm --prefix frontend test -- --run`
- Production Build & Typecheck: `npm --prefix frontend run build`
