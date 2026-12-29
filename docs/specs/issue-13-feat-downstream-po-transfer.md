# [TECH SPEC] [FEAT] Issue #13: Eksekusi Hilir PO Idempoten (Mock Webhook UUID) & Tiket Transfer FEFO IN_TRANSIT (E2-S2)
- **Target GitHub Issue:** #13
- **Branch Terkait:** `feature/issue-13-e2-s2-downstream-po-transfer`
- **Traceability (`PRD.md`):** `[Covers: FR-09, RULE-10]` *(berelasi dengan `UJ-2`, `RULE-02`, `RULE-06`, `RULE-12`)*
- **Arsip Permanen:** `docs/specs/issue-13-feat-downstream-po-transfer.md`
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 4 temuan CS50 Pedagogy Review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Menghubungkan gerbang pengesahan **Human-in-the-Loop (HITL)** dasar (`E1-S4a`) dengan **eksekusi hilir atomik** untuk pengiriman Purchase Order (PO) idempoten ke *Mock Webhook* pemasok dan penerbitan tiket transfer internal FEFO berstatus `IN_TRANSIT` (`E2-S2`):
1. **`POST /api/hitl/{draft_id}/approve`** *(diperluas secara backward-compatible)* — mengeksekusi transisi `PENDING_APPROVAL → APPROVED`, pemotongan stok donor `Batch.remaining_qty` secara atomik (`1A`), penerbitan `TransferTicket` (`IN_TRANSIT`, terkunci `locked_batch_id`), pengiriman `PurchaseOrder` (`SENT_TO_MOCK_WEBHOOK`) memakai `Idempotency Key` UUID (`Opsi 1`), serta pencatatan `AuditLog` dalam **1 transaksi DB atomik**.
2. **`POST /api/mock-suppliers/webhook/po`** *(endpoint REST baru)* — loket penerima PO simulasi pemasok yang berbagi fungsi *service* inti dengan `/approve`, menerapkan *Idempotent Replay* (`201 Created` perdana / `200 OK` replay dengan `duplicate_prevented=true` + `AuditLog` `PO_DUPLICATE_PREVENTED`, `2A`) dan *Strict Fingerprint Check* (`409 IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`, `3A`).

- **Fakta Audit Fisik (🟢 Verified):**
  - **Live PostgreSQL Neon (via MCP `postgres`) & ORM ([`backend/app/models.py`](../../backend/app/models.py)):** Seluruh 5 tabel yang disentuh (`batches`, `hitl_queue`, `transfer_tickets`, `purchase_orders`, `audit_logs`) 100% sinkron dengan ORM, termasuk constraint live `purchase_orders_idempotency_key_key (UNIQUE)` pada `purchase_orders.idempotency_key`, `ck_batches_qty_non_negative (remaining_qty >= 0)`, `ck_transfer_tickets_valid_status ('IN_TRANSIT', 'RECEIVED')`, dan `ck_audit_logs_valid_actor_role ('MANAGER', 'KITCHEN_HEAD', 'AI_AGENT', 'SYSTEM')`. **0 migrasi Alembic baru diperlukan.**
  - **Titik Sambung Kode Eksisting:**
    - [`backend/app/services/hitl_service.py`](../../backend/app/services/hitl_service.py) (L217–L307): `approve_hitl_draft()` memakai Conditional Atomic `UPDATE` (`WHERE draft_id = :id AND status = 'PENDING_APPROVAL'`), menulis 1 `AuditLog` (`metadata_json` 13 kunci), dan mengembalikan `transfer_ticket_id=None`, `purchase_order_id=None`.
    - [`backend/app/routers/hitl.py`](../../backend/app/routers/hitl.py) (L53–L77): `POST /api/hitl/{draft_id}/approve` sudah dilindungi `Depends(require_demo_session)` (`401 DEMO_SESSION_REQUIRED`).
    - [`backend/app/routers/mock_suppliers.py`](../../backend/app/routers/mock_suppliers.py) (L1–L28): saat ini baru mengekspos `GET /api/mock-suppliers/catalog`.
    - [`backend/app/services/inventory_service.py`](../../backend/app/services/inventory_service.py) (L268–L277): memuat rumus harga efektif pemasok (`unit_price_idr > 0` atau `ingredient.unit_cost_idr * supplier.price_multiplier`, dibulatkan `TWO_DECIMAL_PLACES`, `ROUND_HALF_UP`).
    - [`backend/app/main.py`](../../backend/app/main.py) (L50–L81): merender `ApiError`, `RequestValidationError` (`422`), dan fallback `IntegrityError` (`409`) secara seragam ke `ErrorResponse`.
    - [`backend/tests/conftest.py`](../../backend/tests/conftest.py) (L194–L200): `isolated_db_session` memakai `join_transaction_mode="create_savepoint"`, sehingga `with db.begin_nested():` bekerja mulus di SQLite in-memory maupun Neon PostgreSQL.
    - [`backend/tests/test_hitl_and_reset_api.py`](../../backend/tests/test_hitl_and_reset_api.py) (L313–L373): `test_approve_hitl_draft_atomic_updates_status_and_creates_forensic_audit_log` saat ini masih mengunci `transfer_ticket_id is None`, `purchase_order_id is None`, `audit.idempotency_key is None`, dan tepat 13 kunci `metadata_json` era `E1-S4a` (wajib diselaraskan secara sadar).
  - **Lingkungan Runtime:** `backend/.venv/bin/python` adalah **Python 3.12.3** (tetap memakai `datetime.now(timezone.utc)` + `# noqa: UP017` agar kompatibel dengan rekan tim di Python 3.10).

---

## 2. Konsensus Arsitektur Terkunci (Dari `/design-review #13`)
1. **Isu 1 — Pemotongan Stok Donor via *Conditional Atomic UPDATE* (`Opsi 1`):**
   - Kuantisasi `transfer_qty = draft.proposed_transfer_qty.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)`.
   - Jalankan 1 kueri SQLAlchemy Core: `update(Batch).where(Batch.batch_id == draft.locked_batch_id, Batch.branch_id == draft.source_branch_id, Batch.ingredient_id == draft.ingredient_id, Batch.remaining_qty >= transfer_qty).values(remaining_qty=Batch.remaining_qty - transfer_qty)`.
   - Jika `(result.rowcount or 0) != 1`: baca `db.get(Batch, draft.locked_batch_id)` untuk menyusun pesan error informatif (`available_qty` / mismatch cabang atau bahan), lalu lempar `ApiError(409, "INSUFFICIENT_DONOR_BATCH_STOCK", ...)` yang memicu `db.rollback()` penuh di `approve_hitl_draft()`.
   - Jika `1`: buat `TransferTicket(source_branch_id=..., target_branch_id=..., locked_batch_id=..., ingredient_id=..., qty=transfer_qty, status="IN_TRANSIT")` dan `db.flush()` untuk mendapatkan `ticket_id` dalam transaksi yang sama.
2. **Isu 2 — *Pre-Lookup* + Savepoint `begin_nested()` Recovery pada `UNIQUE(idempotency_key)` (`Opsi 1`):**
   - `dispatch_mock_supplier_po(db, payload, *, commit=True)` terlebih dahulu melakukan `SELECT PurchaseOrder WHERE idempotency_key = :key`.
   - Jika sudah ada → jalankan *Strict Fingerprint Check* (`3A`): cocok → set `duplicate_prevented = True`, sisipkan 1 `AuditLog(event_type="PO_DUPLICATE_PREVENTED", actor_role="SYSTEM", idempotency_key=...)`, kembalikan `(existing_po, True)`; beda → lempar `409 IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`.
   - Jika belum ada → validasi eksistensi `Supplier`, `Branch`, `Ingredient` (`404` bila hilang), hitung/normalisasi `total_cost_idr`, lalu bungkus `db.add(po)` + `db.flush()` di dalam `with db.begin_nested():`. Bila terjadi `IntegrityError` paralel, savepoint otomatis *rollback* tanpa merusak transaksi induk; baca ulang `PurchaseOrder` berdasarkan `idempotency_key` (jika ditemukan, terapkan *Strict Fingerprint Check* `3A` yang sama; jika `None` berarti constraint lain, *re-raise*).
3. **Isu 3 — Guard Defensif Kolom `nullable` & *Quoted-Price Pass-Through + Server Fallback* (`Opsi 1`):**
   - Guard defensif sebelum eksekusi draf: jika `proposed_transfer_qty > 0` namun `source_branch_id is None` atau `locked_batch_id is None`, atau `proposed_po_qty > 0` namun `proposed_supplier_id is None` → lempar `409 INVALID_HITL_DRAFT_STATE` (memicu *full rollback*).
   - Ekstrak fungsi murni `compute_effective_unit_price(supplier: Supplier, ingredient: Ingredient | None) -> Decimal | None` di `backend/app/services/inventory_service.py` agar dipakai bersama oleh `get_mock_supplier_catalog()` dan `execution_service.py` (0 duplikasi rumus harga).
   - Pada `MockSupplierPoRequest`, `total_cost_idr: Decimal | None = None` bersifat opsional (`ge=0` bila dikirim): jalur `/approve` meneruskan `draft.estimated_po_cost_idr` (100% dari DB server), sedangkan jalur langsung `/webhook/po` menghitung otomatis `(effective_unit_price * qty).quantize(TWO_DECIMAL_PLACES)` jika `total_cost_idr is None`. *Fingerprint* `3A` membandingkan tepat **4 field inti**: `supplier_id`, `target_branch_id`, `ingredient_id`, dan `qty` (terkuantisasi 2 desimal).
4. **Isu 4 — Perilaku Idempoten Seragam, `HitlApproveResponse` Ekstensibel, & 17 Kunci `AuditLog` (`Opsi 1`):**
   - `approve_hitl_draft(db, draft_id, idempotency_key=None)` memanggil `dispatch_mock_supplier_po(..., commit=False)` tanpa percabangan mode: alur normal (UUID baru / deterministik `uuid5(NAMESPACE_URL, f"derwigo:po:{draft_id}")`) menghasilkan tepat **1 `AuditLog`** (`HITL_APPROVED`, `actor_role="MANAGER"`, `idempotency_key` terisi bila ada PO); kasus langka header `Idempotency-Key` lama dengan payload identik memakai ulang PO lama (`duplicate_prevented=True`) + mencatat `PO_DUPLICATE_PREVENTED` & `HITL_APPROVED`; payload beda → rollback penuh `409 IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`.
   - `HitlApproveResponse` mempertahankan seluruh field `E1-S4a` + menambah field opsional ber-default aman: `idempotency_key: uuid.UUID | None = None` dan `duplicate_prevented: bool = False`, serta `message` dinamis sesuai dokumen yang diterbitkan.
   - `AuditLog.metadata_json` mempertahankan seluruh 13 kunci forensik `E1-S4a` + menambah 4 kunci hilir: `transfer_ticket_id`, `purchase_order_id`, `idempotency_key`, `duplicate_prevented` (total 17 kunci JSON-safe).

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* & Kompromi)
- **Zero Dependensi Baru:** `backend/requirements.txt` tidak berubah (0 tambahan ukuran image maupun risiko kompatibilitas).
- **Pemanggilan *In-Process* vs HTTP Loopback:** Jalur `/approve` memanggil fungsi `dispatch_mock_supplier_po()` secara *in-process* demi transaksi tunggal *all-or-nothing* dan 0% risiko *self-HTTP deadlock* di hosting 1-worker; jalur HTTP penuhnya tetap diuji & didemokan langsung melalui `POST /api/mock-suppliers/webhook/po`.
- **Biaya Savepoint `begin_nested()`:** Menambah ~12 baris penanganan `IntegrityError` di `execution_service.py` serta 1 skenario uji simulasi *race condition* di `pytest` agar cabang *recovery* tidak menjadi *dead code*.
- **Penyelarasan Tes `E1-S4a`:** 1 tes di `backend/tests/test_hitl_and_reset_api.py` wajib diperbarui secara sadar karena `POST /api/hitl/{draft_id}/approve` kini benar-benar menerbitkan tiket `IN_TRANSIT`, memotong `BATCH-B-SLM-01` (`14.00 → 6.50 kg`), membuat PO, dan mengisi `AuditLog.idempotency_key`.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Baru yang Dibuat (2 Berkas)
- `backend/app/services/execution_service.py` — fungsi linear konkret untuk derivasi UUID v5, pemotongan stok donor atomik + penerbitan `TransferTicket` (`IN_TRANSIT`), pemrosesan *Mock Webhook* PO idempoten (`2A` + `3A` + savepoint `IntegrityError`), dan serialisasi `PurchaseOrderResponse`.
- `backend/tests/test_downstream_execution_api.py` — rangkaian tes `pytest` lengkap mencakup AC-1 s.d. AC-6, 3 Invariant, 3 Rejection Criteria, dan simulasi *fallback* `IntegrityError`.

### Berkas Eksisting yang Dimodifikasi (7 Berkas)
- `backend/app/schemas.py` — tambahkan `MockSupplierPoRequest`, `PurchaseOrderResponse`, serta perluas `HitlApproveResponse` (`idempotency_key`, `duplicate_prevented`).
- `backend/app/services/inventory_service.py` — ekstrak fungsi murni `compute_effective_unit_price(supplier, ingredient)` dan pakai ulang di `get_mock_supplier_catalog()`.
- `backend/app/services/hitl_service.py` — sambungkan `approve_hitl_draft()` ke `execution_service` dalam 1 transaksi atomik (dengan `except ApiError: db.rollback(); raise`), perbarui `_build_approval_summary()`, `_build_approval_metadata()` (17 kunci), dan `message` dinamis.
- `backend/app/routers/hitl.py` — tambahkan parameter opsional `Idempotency-Key` header (`uuid.UUID | None`) pada `POST /api/hitl/{draft_id}/approve`.
- `backend/app/routers/mock_suppliers.py` — tambahkan endpoint `POST /api/mock-suppliers/webhook/po` (`require_demo_session`, `201 Created` perdana / `200 OK` *idempotent replay*).
- `backend/tests/test_hitl_and_reset_api.py` — selaraskan assertion `test_approve_hitl_draft_atomic_updates_status_and_creates_forensic_audit_log` terhadap hasil eksekusi hilir `E2-S2`.
- `docs/api/openapi.json` — diregenerasi melalui `backend/.venv/bin/python scripts/export_openapi.py`.

### Scope OUT (Dilarang Disentuh pada Issue #13)
- `backend/app/models.py`, `backend/migrations/*`, `backend/app/database.py`, `backend/app/demo_session.py`, `backend/tests/conftest.py`.
- Seluruh berkas di `frontend/` (`E1-S4b`, `E2-S3b`, `E2-S4`, `E2-S5b`).
- Logika *Pre-Flight State Check* 12 jam, *Edit & Approve* (`MANUAL_OVERRIDE`), *Reject* maks 2×, & *Retry* (`E2-S1`).
- Endpoint daftar & konfirmasi penerimaan `/logistics` (`IN_TRANSIT → RECEIVED`) serta `/audit-logs` (`E2-S4`).

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita siapkan **formulir kontrak PO & kalkulator harga bersama** dulu (`schemas.py`, `inventory_service.py`), bangun **mesin eksekusi gudang & webhook anti-ganda** (`execution_service.py`), sambungkan ke **loket Approve HITL & loket Mock Webhook** (`hitl_service.py`, `routers/hitl.py`, `routers/mock_suppliers.py`), perbarui **buku menu OpenAPI** (`openapi.json`), lalu kunci semuanya dengan **tes otomatis `pytest`**.

### Langkah 1 — Lapisan Skema & Helper Harga Bersama (`backend/app/schemas.py`, `backend/app/services/inventory_service.py`)
1. **`backend/app/schemas.py`:**
   - Perluas `HitlApproveResponse` secara *backward-compatible*:
     - Pertahankan `draft`, `audit_log_id`, `message`, `transfer_ticket_id: uuid.UUID | None = None`, `purchase_order_id: uuid.UUID | None = None`.
     - Tambahkan `idempotency_key: uuid.UUID | None = None` dan `duplicate_prevented: bool = False`.
   - Tambahkan `MockSupplierPoRequest` (`model_config = ConfigDict(str_strip_whitespace=True)`):
     - `idempotency_key: uuid.UUID`
     - `supplier_id: str = Field(min_length=1, max_length=64)`
     - `target_branch_id: str = Field(min_length=1, max_length=64)`
     - `ingredient_id: str = Field(min_length=1, max_length=64)`
     - `qty: Decimal = Field(ge=Decimal("0.01"), le=Decimal("99999999.99"), decimal_places=2)`
     - `total_cost_idr: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("9999999999.99"), decimal_places=2)`
   - Tambahkan `PurchaseOrderResponse`:
     - `po_id: uuid.UUID`, `supplier_id: str`, `target_branch_id: str`, `ingredient_id: str`, `qty: DecimalNumber`, `total_cost_idr: DecimalNumber`, `idempotency_key: uuid.UUID`, `duplicate_prevented: bool`, `status: str`, `created_at: datetime`.
2. **`backend/app/services/inventory_service.py`:**
   - Ekstrak fungsi murni `compute_effective_unit_price(supplier: Supplier, ingredient: Ingredient | None) -> Decimal | None` (jika `supplier.unit_price_idr > 0` kembalikan kuantisasi 2 desimal; jika `ingredient is not None` kembalikan `(ingredient.unit_cost_idr * supplier.price_multiplier).quantize(TWO_DECIMAL_PLACES, ROUND_HALF_UP)`; selain itu `None`).
   - Panggil `compute_effective_unit_price()` dari dalam `get_mock_supplier_catalog()` agar 0 duplikasi logika.

### Langkah 2 — Lapisan Logika Bisnis Linear (`backend/app/services/execution_service.py`)
Buat modul baru dengan konstanta eksplisit (`TRANSFER_STATUS_IN_TRANSIT`, `PO_STATUS_SENT`, `PO_DUPLICATE_EVENT_TYPE`, `SYSTEM_ACTOR_ROLE`) dan fungsi datar tanpa abstraksi berlapis:
1. **`derive_po_idempotency_key(draft_id: uuid.UUID, override_key: uuid.UUID | None = None) -> uuid.UUID`:**
   - Jika `override_key is not None`, kembalikan `override_key`; selain itu kembalikan `uuid.uuid5(uuid.NAMESPACE_URL, f"derwigo:po:{draft_id}")`.
2. **`issue_transfer_ticket_for_draft(db: Session, draft: HitlQueue) -> TransferTicket`:**
   - Guard defensif kolom `nullable` (cadangan bila dipanggil langsung): jika `draft.source_branch_id is None` atau `draft.locked_batch_id is None` → lempar `ApiError(409, "INVALID_HITL_DRAFT_STATE", ...)`.
   - Kuantisasi `transfer_qty = draft.proposed_transfer_qty.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)`.
   - Jalankan Conditional Atomic `UPDATE` dengan opsi seragam **`execution_options(synchronize_session=False)`**:
     `update(Batch).where(Batch.batch_id == draft.locked_batch_id, Batch.branch_id == draft.source_branch_id, Batch.ingredient_id == draft.ingredient_id, Batch.remaining_qty >= transfer_qty).values(remaining_qty=Batch.remaining_qty - transfer_qty).execution_options(synchronize_session=False)`.
   - Jika `(result.rowcount or 0) != 1`: periksa `batch = db.get(Batch, draft.locked_batch_id)` untuk pesan error spesifik (batch tak ada / cabang-bahan tidak cocok / `remaining_qty` kurang dari `transfer_qty`) lalu lempar `ApiError(409, "INSUFFICIENT_DONOR_BATCH_STOCK", ..., detail={...})`.
   - Buat `ticket = TransferTicket(source_branch_id=draft.source_branch_id, target_branch_id=draft.target_branch_id, locked_batch_id=draft.locked_batch_id, ingredient_id=draft.ingredient_id, qty=transfer_qty, status=TRANSFER_STATUS_IN_TRANSIT)`, panggil `db.add(ticket)` dan `db.flush()` (tanpa `commit` sendiri agar atomik bersama `/approve`), lalu kembalikan `ticket`.
3. **Helper *Fingerprint* & Audit Duplikat:**
   - `_assert_po_fingerprint_matches(existing: PurchaseOrder, payload: MockSupplierPoRequest, normalized_qty: Decimal) -> None`: bandingkan `supplier_id`, `target_branch_id`, `ingredient_id`, dan `existing.qty.quantize(TWO_DECIMAL_PLACES) == normalized_qty`. Jika ada yang berbeda → lempar `ApiError(409, "IDEMPOTENCY_KEY_PAYLOAD_MISMATCH", ..., detail={"idempotency_key": str(payload.idempotency_key), "existing_po_id": str(existing.po_id)})`.
   - `_handle_duplicate_po(db: Session, existing: PurchaseOrder, payload: MockSupplierPoRequest, normalized_qty: Decimal) -> tuple[PurchaseOrder, bool]`: panggil `_assert_po_fingerprint_matches(...)`, set `existing.duplicate_prevented = True`, sisipkan 1 `AuditLog(event_type=PO_DUPLICATE_EVENT_TYPE, actor_role=SYSTEM_ACTOR_ROLE, summary=..., idempotency_key=existing.idempotency_key, manual_override=False, metadata_json={...})`, jalankan `db.flush()` saja (tanpa `commit`), lalu kembalikan `(existing, True)`.
4. **`dispatch_mock_supplier_po(db: Session, payload: MockSupplierPoRequest, *, commit: bool = True) -> tuple[PurchaseOrder, bool]`:**
   - Bungkus helper internal `_dispatch_mock_supplier_po_core(db, payload) -> tuple[PurchaseOrder, bool]` dengan manajemen transaksi tunggal: saat `commit=True`, jalankan di dalam **1 blok `try` menyeluruh** (mencakup Langkah A–D + `db.commit(); db.refresh(po)`) dengan urutan tangkap eksplisit: `except ApiError:` (`db.rollback(); raise`) → `except IntegrityError:` (`db.rollback(); raise`, agar non-idempotency `IntegrityError` tetap menuju `409 INTEGRITY_CONFLICT`) → `except SQLAlchemyError as exc:` (`db.rollback(); raise ApiError(503, "DATABASE_UNAVAILABLE", ...) from exc`). Saat `commit=False`, panggil `_dispatch_mock_supplier_po_core()` langsung agar transaksi & error dikelola secara atomik oleh `approve_hitl_draft()`.
   - Isi `_dispatch_mock_supplier_po_core(db, payload)`:
     - Normalisasi `normalized_qty = payload.qty.quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)`.
     - Langkah A (*Pre-Lookup*): cari `existing = db.scalar(select(PurchaseOrder).where(PurchaseOrder.idempotency_key == payload.idempotency_key))`. Jika ditemukan → kembalikan `_handle_duplicate_po(db, existing, payload, normalized_qty)`.
     - Langkah B (Validasi Master `404` & Kecocokan Bahan Pemasok `409`): pastikan `Supplier`, `Branch`, dan `Ingredient` ada di DB (`SUPPLIER_NOT_FOUND` / `BRANCH_NOT_FOUND` / `INGREDIENT_NOT_FOUND`); lalu cek bila `supplier.ingredient_id is not None and supplier.ingredient_id != ingredient.id` → lempar `ApiError(409, "SUPPLIER_INGREDIENT_MISMATCH", ...)`.
     - Langkah C (Penentuan `total_cost_idr` — `Opsi 1`): jika `payload.total_cost_idr is not None`, kuantisasi ke 2 desimal; jika `None`, hitung `effective_price = compute_effective_unit_price(supplier, ingredient) or Decimal("0.00")` lalu `(effective_price * normalized_qty).quantize(TWO_DECIMAL_PLACES, rounding=ROUND_HALF_UP)`.
     - Langkah D (Insert dilindungi Savepoint `begin_nested()`): bungkus `db.add(po)` + `db.flush()` di dalam `with db.begin_nested():`. Jika terjadi `IntegrityError`, baca ulang `existing` berdasarkan `idempotency_key`; jika ketemu → kembalikan `_handle_duplicate_po(db, existing, payload, normalized_qty)`, jika `None` → *re-raise* `IntegrityError`. Kembalikan `(po, False)`.
5. **`to_purchase_order_response(po: PurchaseOrder) -> PurchaseOrderResponse`:**
   - Serialisasi DTO dengan `ensure_utc(po.created_at)`.

### Langkah 3 — Integrasi Atomik & *Thin Routers* (`hitl_service.py`, `routers/hitl.py`, `routers/mock_suppliers.py`, `openapi.json`)
1. **`backend/app/services/hitl_service.py`:**
   - Perbarui signature `approve_hitl_draft(db: Session, draft_id: uuid.UUID, idempotency_key: uuid.UUID | None = None) -> HitlApproveResponse`.
   - Bungkus seluruh blok transaksi dengan urutan catch eksplisit: **`except ApiError: db.rollback(); raise`** → **`except IntegrityError: db.rollback(); raise`** → **`except SQLAlchemyError as exc: db.rollback(); raise ApiError(503, "DATABASE_UNAVAILABLE", ...) from exc`** (hapus `db.rollback()` duplikat pada cabang `rowcount != 1` karena sudah ditangani `except ApiError:`), sehingga kegagalan bisnis/DB di langkah mana pun **selalu me-rollback status `APPROVED` kembali ke `PENDING_APPROVAL`**.
   - Tepat setelah Conditional Atomic `UPDATE` `PENDING_APPROVAL → APPROVED` berhasil (`rowcount == 1`), jalankan **guard terpusat `INVALID_HITL_DRAFT_STATE`** (sebelum menyentuh tabel `batches`): tolak `409 INVALID_HITL_DRAFT_STATE` bila (`proposed_transfer_qty > 0` namun `source_branch_id is None` atau `locked_batch_id is None`) atau (`proposed_po_qty > 0` namun `proposed_supplier_id is None`).
   - Eksekusi hilir:
     - Jika `draft.proposed_transfer_qty > Decimal("0.00")`: panggil `transfer_ticket = issue_transfer_ticket_for_draft(db, draft)`.
     - Jika `draft.proposed_po_qty > Decimal("0.00")`: bangun `resolved_key = derive_po_idempotency_key(draft.draft_id, idempotency_key)`, lalu panggil `purchase_order, duplicate_prevented = dispatch_mock_supplier_po(db, MockSupplierPoRequest(...), commit=False)`.
   - Tangkap variabel lokal **sebelum `db.commit()`** (`transfer_ticket_id`, `purchase_order_id`, `resolved_idempotency_key`) agar tidak memicu *expired lazy SELECT* pasca-commit.
   - Perbarui `_build_approval_metadata()` menjadi 17 kunci (13 kunci `E1-S4a` + 4 kunci hilir JSON-safe: `transfer_ticket_id`, `purchase_order_id`, `idempotency_key` sebagai `str(...) if ... else None`, serta `duplicate_prevented: bool`) dan simpan `AuditLog.idempotency_key = resolved_idempotency_key`.
   - Eksekusi tepat **1 `db.commit()` atomik** di akhir, `db.refresh(audit_log)`, dan kembalikan `HitlApproveResponse` dengan `transfer_ticket_id`, `purchase_order_id`, `idempotency_key`, `duplicate_prevented`, serta `message` dinamis yang akurat.
2. **`backend/app/routers/hitl.py`:**
   - Tambahkan parameter opsional `idempotency_key: Annotated[uuid.UUID | None, Header(alias="Idempotency-Key")] = None` pada `approve_hitl_draft_endpoint()` dan teruskan ke `hitl_service.approve_hitl_draft(...)`.
3. **`backend/app/routers/mock_suppliers.py`:**
   - Tambahkan `POST /api/mock-suppliers/webhook/po` (`operation_id="receiveMockSupplierPoWebhook"`, `status_code=201`, `response_model=PurchaseOrderResponse`, `dependencies=[Depends(require_demo_session)]`, `responses={200: {"model": PurchaseOrderResponse}, 401/404/409/422/503: {"model": ErrorResponse}}`).
   - Panggil `po, is_duplicate = execution_service.dispatch_mock_supplier_po(db=db, payload=payload, commit=True)`. Jika `is_duplicate` bernilai `True`, set `response.status_code = 200`. Kembalikan `execution_service.to_purchase_order_response(po)`.
4. **Ekspor Kontrak OpenAPI:** Jalankan `backend/.venv/bin/python scripts/export_openapi.py` untuk memperbarui & memvalidasi `docs/api/openapi.json`.

### Langkah 4 — Lapisan Tes Backend (`backend/tests/test_downstream_execution_api.py`, `backend/tests/test_hitl_and_reset_api.py`)
1. **Suite Baru `backend/tests/test_downstream_execution_api.py` (T2 — Logika Bisnis Kritikal):**
   - `test_approve_draft_with_transfer_and_po_executes_atomically`: cek `200`, `transfer_ticket_id` & `purchase_order_id` & `idempotency_key` non-null, `Batch.remaining_qty` berkurang tepat `14.00 → 6.50`, `TransferTicket(status="IN_TRANSIT", locked_batch_id="BATCH-B-SLM-01")`, `PurchaseOrder(status="SENT_TO_MOCK_WEBHOOK", duplicate_prevented=False)`, dan tepat 1 `AuditLog` (`HITL_APPROVED`, `idempotency_key` cocok, 17 kunci `metadata_json`).
   - `test_approve_draft_transfer_only_and_po_only`: cek kombinasi parsial (Transfer saja → `purchase_order_id=None`, `idempotency_key=None`; PO saja → `transfer_ticket_id=None`, stok `batches` utuh).
   - `test_approve_insufficient_donor_stock_rolls_back_completely`: kurangi stok `BATCH-B-SLM-01` hingga `< proposed_transfer_qty` → `409 INSUFFICIENT_DONOR_BATCH_STOCK`, draf tetap `PENDING_APPROVAL`, 0 `TransferTicket`, 0 `PurchaseOrder`, 0 `AuditLog`.
   - `test_approve_invalid_nullable_draft_state_rolls_back`: draf dengan `proposed_transfer_qty > 0` & `locked_batch_id=None` (dan `proposed_po_qty > 0` & `proposed_supplier_id=None`) → `409 INVALID_HITL_DRAFT_STATE` + rollback penuh.
   - `test_approve_with_custom_idempotency_key_header_replay_and_mismatch`: header `Idempotency-Key` valid dipakai; jika sudah ada dengan payload identik → `200` reuse PO lama (`duplicate_prevented=True`, 2 `AuditLog`: `PO_DUPLICATE_PREVENTED` + `HITL_APPROVED`); jika payload berbeda → `409 IDEMPOTENCY_KEY_PAYLOAD_MISMATCH` + rollback penuh (stok donor utuh, draf tetap `PENDING_APPROVAL`); jika header bukan UUID → `422`.
   - `test_mock_webhook_po_first_call_201_and_idempotent_replay_200`: kirim perdana tanpa `total_cost_idr` → `201 Created`, `total_cost_idr` dihitung otomatis dari katalog resmi, `duplicate_prevented=False`; kirim ulang dengan UUID & isi inti sama → `200 OK`, `po_id` identik, `duplicate_prevented=True`, tetap tepat 1 baris `purchase_orders`, +1 `AuditLog` (`PO_DUPLICATE_PREVENTED`).
   - `test_mock_webhook_po_payload_mismatch_returns_409`: kirim ulang UUID sama dengan `qty`/`supplier_id`/`ingredient_id` berbeda → `409 IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`, PO asli tidak berubah.
   - `test_mock_webhook_po_savepoint_recovers_from_concurrent_integrity_error`: simulasikan `IntegrityError` saat `flush()` di dalam `begin_nested()` ketika baris PO dengan `idempotency_key` sama sudah tersimpan → pulih mulus mengembalikan replay `200`/`duplicate_prevented=True` (bukan `409 INTEGRITY_CONFLICT` atau `503`).
   - `test_mock_webhook_po_auth_401_not_found_404_validation_422_and_db_503`: verifikasi guard `401 DEMO_SESSION_REQUIRED`, `404` (`SUPPLIER_NOT_FOUND`/`BRANCH_NOT_FOUND`/`INGREDIENT_NOT_FOUND`), `409 SUPPLIER_INGREDIENT_MISMATCH` untuk pemasok khusus bahan lain, `422 VALIDATION_ERROR` (UUID buruk / `qty <= 0` / `total_cost_idr < 0`), dan `503 DATABASE_UNAVAILABLE` ter-sanitasi dengan `rollback()` sejak kueri pertama.
2. **Penyelarasan `backend/tests/test_hitl_and_reset_api.py`:**
   - Perbarui assertion `test_approve_hitl_draft_atomic_updates_status_and_creates_forensic_audit_log` agar memverifikasi `transfer_ticket_id` & `purchase_order_id` non-null, `audit.idempotency_key` terisi, `BATCH-B-SLM-01` berkurang `14.00 → 6.50`, dan 17 kunci `metadata_json`.

---

## 6. Matriks Verifikasi & Kriteria Kelayakan (*Four-Tier Quality Gate*)
- **Tier 1 (Lint & Static AST):** `backend/.venv/bin/ruff check backend` → 0 error, 0 warning.
- **Tier 2 (Automated Tests):** `backend/.venv/bin/pytest backend/tests` → 100% lulus (seluruh suite baru + seluruh suite regresi lama).
- **Tier 3 (Compile & OpenAPI Sanity):** `backend/.venv/bin/python -m compileall backend/app` (exit code 0) + `backend/.venv/bin/python scripts/export_openapi.py --validate` (`[OK]` memuat `POST /api/mock-suppliers/webhook/po` & field baru `HitlApproveResponse`).
- **Tier 4 (Visual Regression):** **BYPASS** (*Pure Backend — Zero UI Footprint*).
