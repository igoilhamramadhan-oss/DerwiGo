# [TECH SPEC] [FEAT] Issue #11: Backend API Antrean HITL, Approve Dasar & Audit Log, serta Reset Data Simulasi Penuh (E1-S4a)
- **Target GitHub Issue:** #11
- **Branch Terkait:** `feature/issue-11-backend-hitl-reset-api`
- **Traceability (`PRD.md`):** `[Covers: FR-03, FR-07, RULE-02, RULE-06, RULE-12]`
- **Arsip Permanen:** `docs/specs/issue-11-feat-backend-hitl-reset-api.md`
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 4 temuan CS50 Pedagogy Review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Menyediakan 4 operasi REST API backend **DerwiGo** untuk menutup gerbang **Human-in-the-Loop (HITL) dasar** dan pemulihan panggung demo (`E1-S4a`, Fase 1 dari [`docs/epics/e1-s4-command-center.md`](../epics/e1-s4-command-center.md)):
1. `GET /api/hitl/queue` *(opsional `?status=`)* — baca daftar antrean HITL *server-enriched* untuk mode *read-only preview* & layar komando (`/`).
2. `GET /api/hitl/{draft_id}` — baca detail 1 draf HITL *server-enriched*.
3. `POST /api/hitl/{draft_id}/approve` — pengesahan draf `PENDING_APPROVAL` → `APPROVED` + pencatatan tepat 1 baris `AuditLog` secara atomik.
4. `POST /api/demo/reset` — pembersihan & pemulihan penuh 9 tabel ke kondisi baseline sintetis bersih + `clear_agent_runs()` pasca-commit.

- **Fakta Audit Fisik (🟢 Verified):**
  - **Live PostgreSQL Neon (via MCP `postgres`) & ORM:** [`backend/app/models.py`](../../backend/app/models.py) mengonfirmasi seluruh 9 tabel aktif (`branches: 3`, `ingredients: 6`, `suppliers: 3`, `batches: 9`, `sales_logs: 5`, `hitl_queue: 0`, `transfer_tickets: 0`, `purchase_orders: 0`, `audit_logs: 0`). Seluruh *Foreign Key* memakai `ON DELETE RESTRICT`, `hitl_queue.status` dijaga `ck_hitl_queue_valid_status` (`PENDING_APPROVAL`, `APPROVED`, `MANUAL_OVERRIDE`, `REJECTED`, `STALE_REPLAN_REQUIRED`), dan tabel `audit_logs` **tidak memiliki kolom `draft_id` maupun `run_id`** (keterlacakan forensik disimpan di `metadata_json` bertipe `JSONB`).
  - **Pola Router, Guard, & Error Handling:** [`backend/app/routers/master_data.py`](../../backend/app/routers/master_data.py) dan [`backend/app/routers/inventory.py`](../../backend/app/routers/inventory.py) menggunakan pola *thin router* dengan `dependencies=[Depends(require_demo_session)]` dari [`backend/app/dependencies.py`](../../backend/app/dependencies.py) (`401 DEMO_SESSION_REQUIRED`) serta `ApiError` yang dirender seragam oleh handler [`backend/app/main.py`](../../backend/app/main.py). Normalisasi waktu lintas-dialek (SQLite `pytest` vs Neon) memakai `ensure_utc()` di [`backend/app/services/inventory_service.py`](../../backend/app/services/inventory_service.py).
  - **Kondisi `seed.py` & `agent.py`:** `seed_baseline(session)` di [`backend/app/seed.py`](../../backend/app/seed.py) saat ini selalu `session.commit()` dan hanya *insert* baris yang hilang (100% bebas dependensi HTTP/FastAPI). Sementara [`backend/app/agent.py`](../../backend/app/agent.py) menyimpan `_AGENT_RUNS` in-memory dengan *short-lived DB session* per langkah SSE dan belum memiliki helper pengecekan run aktif `RUNNING`.
  - **Lingkungan Python & Kontrak OpenAPI:** `backend/.venv` menggunakan **Python 3.10.6** (wajib `datetime.now(timezone.utc)` + `# noqa: UP017`, bukan `datetime.UTC`). [`docs/api/openapi.json`](../api/openapi.json) saat ini diekspor langsung dari FastAPI menggunakan [`scripts/export_openapi.py`](../../scripts/export_openapi.py).
  - **Catatan `conftest.py`:** `FailingSessionStub` di [`backend/tests/conftest.py`](../../backend/tests/conftest.py) belum mengimplementasikan method `rollback()`; oleh karena itu tes `503` pada `test_hitl_and_reset_api.py` akan memakai stub lokal `FailingRollbackSessionStub` agar `conftest.py` tetap 0 sentuhan dan pemanggilan `rollback()` dapat diverifikasi eksplisit.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/design-review #11`)
1. **Isu 1 — Conditional Atomic `UPDATE` pada *Approve* Dasar (`Opsi 1`):**
   - `approve_hitl_draft(db, draft_id)` memverifikasi keberadaan draf (`404 HITL_DRAFT_NOT_FOUND`), lalu mengeksekusi pernyataan lintas-dialek `update(HitlQueue).where(HitlQueue.draft_id == draft_id, HitlQueue.status == "PENDING_APPROVAL").values(status="APPROVED")`.
   - Bila `result.rowcount != 1`, simpan `current_status = draft.status` **sebelum** memanggil `db.rollback()`, lalu lempar `409 HITL_DRAFT_ALREADY_PROCESSED` (0 `AuditLog` baru). Bila `1`, panggil `db.refresh(draft)`, sisipkan tepat 1 baris `AuditLog` (`event_type="HITL_APPROVED"`, `actor_role="MANAGER"`, `manual_override=False`, `snapshot_timestamp=ensure_utc(draft.snapshot_timestamp)`), lalu lakukan **1 `db.commit()` atomik**; seluruh alur DB dibungkus 1 blok `try ... except SQLAlchemyError:` (`db.rollback()` + `503 DATABASE_UNAVAILABLE`) sembari membiarkan `ApiError` lewat.
   - *Anti-Spoofing:* Endpoint `POST /api/hitl/{draft_id}/approve` tidak menerima request body; seluruh nilai status, peran, dan `snapshot_timestamp` berasal dari server & DB.
2. **Isu 2 — *Fail-Fast Guard* `409 AGENT_RUN_IN_PROGRESS` saat Reset (`Opsi 1`):**
   - Tambahkan helper ringan `has_active_agent_run() -> bool` (~3 baris) di [`backend/app/agent.py`](../../backend/app/agent.py) tanpa menyentuh generator SSE `E1-S3`.
   - Sebelum `POST /api/demo/reset` menghapus data, jika `has_active_agent_run()` bernilai `True`, langsung tolak `409 AGENT_RUN_IN_PROGRESS` sehingga tidak mungkin terjadi *ghost draft write* ke `hitl_queue` yang baru direset.
3. **Isu 3 — Hybrid Read Model (5 Nama Master) & *Structured Audit Snapshot* (`Opsi 3`):**
   - `HitlDraftResponse` memuat seluruh 20 kolom `HitlQueue` (`DecimalNumber`, UTC via `ensure_utc()`) + persis **5 field *enrichment* master** (`target_branch_name`, `source_branch_name`, `ingredient_name`, `ingredient_unit`, `proposed_supplier_name`) melalui maksimal **3 kueri ringan `IN (...)`** (0 N+1), terurut deterministik `created_at DESC, draft_id DESC`.
   - `HitlApproveResponse` menyediakan slot opsional `transfer_ticket_id: uuid.UUID | None = None` dan `purchase_order_id: uuid.UUID | None = None` agar `docs/api/openapi.json` bebas *breaking change* saat `E2-S2` masuk.
   - `AuditLog.metadata_json` menyimpan *immutable snapshot* forensik lengkap (`draft_id`, `run_id`, `target_branch_id`, `source_branch_id`, `locked_batch_id`, `ingredient_id`, `proposed_transfer_qty`, `proposed_po_qty`, `proposed_supplier_id`, `estimated_transfer_cost_idr`, `estimated_po_cost_idr`, `saved_waste_value_idr`, `waste_risk_warning`) untuk kesiapan `/audit-logs` (`E2-S4`).
4. **Isu 4 — *Clean Layering* `seed.py` Murni DB + `execute_demo_reset()` + `ResetCounts` 9-Tabel (`Opsi 1`):**
   - [`backend/app/seed.py`](../../backend/app/seed.py) tetap 100% murni lapisan DB (0 import FastAPI/`ApiError`/`agent.py`): `seed_baseline(session, *, commit: bool = True)` tetap *backward-compatible*, dan `reset_simulation_data(session)` menghapus 9 tabel sesuai urutan aman `ON DELETE RESTRICT` (`AuditLog → PurchaseOrder → TransferTicket → HitlQueue → SalesLog → Batch → Supplier → Ingredient → Branch`), `session.expunge_all()` (menghindari jebakan `autoflush=False` & *stale identity map*), `flush()`, `seed_baseline(session, commit=False)`, lalu 1 `commit()` atomik (rollback & re-raise `SQLAlchemyError`).
   - `hitl_service.execute_demo_reset(db)` menjalankan guard `409`, memanggil `seed.reset_simulation_data(db)` (tangkap `SQLAlchemyError` → `503 DATABASE_UNAVAILABLE`), memanggil `clear_agent_runs()` **hanya pasca-commit**, menjaga `_ACTIVE_SESSIONS` ([`backend/app/demo_session.py`](../../backend/app/demo_session.py)) beserta counter kuota `RULE-03` tetap utuh, dan mengembalikan `DemoResetResponse` dengan `ResetCounts` seluruh 9 tabel (`branches: 3`, `ingredients: 6`, `suppliers: 3`, `batches: 9`, `sales_logs: 5`, `hitl_queue: 0`, `transfer_tickets: 0`, `purchase_orders: 0`, `audit_logs: 0`).
   - Route `POST /api/demo/reset` di [`backend/app/main.py`](../../backend/app/main.py) tetap *thin* dengan `dependencies=[Depends(require_demo_session)]` (`401 DEMO_SESSION_REQUIRED`).

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* & Kompromi)
- **Zero Dependensi Eksternal Baru:** Tidak ada penambahan paket di `backend/requirements.txt` (0 dampak ukuran build/image).
- **Sinkronisasi Identity Map pasca-`update()` Core:** Karena `approve_hitl_draft()` memakai SQLAlchemy Core `update(HitlQueue)...` setelah `db.get()`, wajib memanggil `db.refresh(draft)` sebelum merakit `HitlDraftResponse` agar status respons tidak menampilkan `"PENDING_APPROVAL"` yang basi.
- **Guard `409` Saat SSE `RUNNING`:** Pengguna tidak bisa memaksa reset selama 5–15 detik saat simulasi Gemini sedang berjalan; Frontend (`E1-S4b`) perlu ikut menonaktifkan tombol Reset saat stream SSE aktif dan menampilkan pesan ramah jika `409` diterima.
- **Batas Scope `E1-S4a` vs `E2-S1`/`E2-S2`:** *Approve* dasar pada tiket ini belum mengubah stok `batches`, belum menerbitkan `TransferTicket` (`IN_TRANSIT`), belum mengirim PO ke *Mock Webhook*, dan belum menjalankan *Pre-Flight State Check* 12 jam—seluruhnya sudah diberi slot respons (`transfer_ticket_id: null`, `purchase_order_id: null`) agar menempel mulus di Epik 2.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi (5 Berkas)
- `backend/app/schemas.py` — tambahkan `HitlStatus`, `HitlDraftResponse`, `HitlApproveResponse`, `ResetCounts`, dan `DemoResetResponse`.
- `backend/app/seed.py` — tambahkan konstanta `RESET_DELETE_ORDER`, parameter opsional `commit: bool = True` pada `seed_baseline()`, dan fungsi `reset_simulation_data(session)`.
- `backend/app/agent.py` — tambahkan helper aditif `has_active_agent_run() -> bool` (~3 baris, 0 perubahan pada generator SSE).
- `backend/app/main.py` — daftarkan `hitl.router` dan tambahkan endpoint *thin* `POST /api/demo/reset` dengan `Depends(require_demo_session)`.
- `docs/api/openapi.json` — diekspor ulang secara deterministik melalui `python scripts/export_openapi.py`.

### Berkas Baru yang Dibuat (3 Berkas)
- `backend/app/services/hitl_service.py` — fungsi linear konkret `list_hitl_queue()`, `get_hitl_draft()`, `approve_hitl_draft()`, helper `_enrich_drafts()`, dan `execute_demo_reset()`.
- `backend/app/routers/hitl.py` — router *thin* `/api/hitl` (`GET /queue`, `GET /{draft_id}`, `POST /{draft_id}/approve`).
- `backend/tests/test_hitl_and_reset_api.py` — rangkaian tes otomatis `pytest` (`T2`) untuk seluruh Happy Path, 3 Invariant, dan error paths (`401`, `404`, `409`, `422`, `503`).

### Scope OUT (Dilarang Disentuh pada Issue #11)
- Seluruh berkas di `frontend/` (dikerjakan di Fase 2 `E1-S4b`).
- `backend/migrations/`, `backend/app/models.py`, `backend/app/database.py`, `backend/app/demo_session.py`, dan `backend/tests/conftest.py`.
- Endpoint `post_agent_what_if` di `backend/app/main.py` (tetap utuh untuk 0 regresi `E1-S3`).
- Fitur Epik 2–3 (*Pre-Flight State Check*, *Edit & Approve* / `MANUAL_OVERRIDE`, *Reject Re-plan*, `TransferTicket`, `PurchaseOrder` + *Idempotency Key*, dan kuota harian DB `Q1`).

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita siapkan **formulir kontrak data & prosedur bersih-bersih gudang DB** dulu (`schemas.py`, `seed.py`, `agent.py`), lalu bangun **meja proses linear** (`hitl_service.py`), pasangkan **loket REST API** (`routers/hitl.py`, `main.py`), sinkronkan **buku menu OpenAPI** (`openapi.json`), dan uji seluruh skenario dengan **`pytest`**.

### Langkah 1 — Lapisan Skema & Data (`backend/app/schemas.py`, `backend/app/seed.py`, `backend/app/agent.py`)
1. **`backend/app/schemas.py`:**
   - Tambahkan `HitlStatus = Literal["PENDING_APPROVAL", "APPROVED", "MANUAL_OVERRIDE", "REJECTED", "STALE_REPLAN_REQUIRED"]` serta helper `OptionalHitlStatus = Annotated[HitlStatus | None, BeforeValidator(_empty_str_to_none)]` agar query `?status=` kosong/spasi ternormalisasi mulus ke `None` (*tanpa filter*, konsisten dengan `?branch_id=` & `SupplierCreate`) sementara enum OpenAPI tetap utuh dan nilai asing tetap ditolak `422`.
   - Tambahkan `HitlDraftResponse` (20 kolom `HitlQueue` memakai `DecimalNumber` untuk 6 angka `Decimal` + 5 field enrichment master: `target_branch_name`, `source_branch_name`, `ingredient_name`, `ingredient_unit`, `proposed_supplier_name`).
   - Tambahkan `HitlApproveResponse` (`draft: HitlDraftResponse`, `audit_log_id: uuid.UUID`, `message: str`, `transfer_ticket_id: uuid.UUID | None = None`, `purchase_order_id: uuid.UUID | None = None`).
   - Tambahkan `ResetCounts` (9 field `int`: `branches`, `ingredients`, `suppliers`, `batches`, `sales_logs`, `hitl_queue`, `transfer_tickets`, `purchase_orders`, `audit_logs`) dan `DemoResetResponse` (`message: str`, `reset_at: datetime`, `counts: ResetCounts`).
2. **`backend/app/seed.py`:**
   - Impor `delete` dari `sqlalchemy` serta 4 model transaksional tambahan (`AuditLog`, `HitlQueue`, `PurchaseOrder`, `TransferTicket`).
   - Definisikan `RESET_DELETE_ORDER = (AuditLog, PurchaseOrder, TransferTicket, HitlQueue, SalesLog, Batch, Supplier, Ingredient, Branch)`.
   - Perbarui signature `seed_baseline(session: Session, *, commit: bool = True) -> dict[str, int]`: jika `commit` bernilai `True` jalankan `session.commit()`, jika `False` jalankan `session.flush()`.
   - Tambahkan `reset_simulation_data(session: Session) -> dict[str, int]`: jalankan ordered `session.execute(delete(model))` untuk seluruh `RESET_DELETE_ORDER`, panggil `session.expunge_all()` (mengosongkan objek pending/expired di `identity_map` agar aman dengan `autoflush=False`), `session.flush()`, `seeded = seed_baseline(session, commit=False)`, lalu `session.commit()` tunggal. Jika terjadi `SQLAlchemyError`, jalankan `session.rollback()` lalu `raise`. Kembalikan dict lengkap 9 hitungan (`**seeded` + 4 tabel transaksional bernilai `0`).
3. **`backend/app/agent.py`:**
   - Tambahkan helper 3 baris `has_active_agent_run() -> bool` tepat di bawah `clear_agent_runs()` yang mengembalikan `any(run.status == "RUNNING" for run in _AGENT_RUNS.values())`.

### Langkah 2 — Lapisan Logika Bisnis Linear (`backend/app/services/hitl_service.py`)
1. Buat modul `backend/app/services/hitl_service.py` dengan 1 helper *batch lookup* dan 4 fungsi publik linear (memakai ulang `ensure_utc` dari `backend.app.services.inventory_service`):
   - **`_enrich_drafts(db: Session, drafts: list[HitlQueue]) -> list[HitlDraftResponse]`:** Bila `drafts` kosong langsung kembalikan `[]`. Kumpulkan set unik `branch_ids` (gabungan `target_branch_id` & `source_branch_id` non-`None`), `ingredient_ids`, dan `supplier_ids` (`proposed_supplier_id` non-`None`). Jalankan maksimal 3 kueri `IN (...)` ke `Branch`, `Ingredient`, dan `Supplier` (lewati kueri `Supplier` bila set kosong), lalu rakit `HitlDraftResponse` dengan `ensure_utc()` pada `snapshot_timestamp` & `created_at`.
   - **`list_hitl_queue(db: Session, status_filter: HitlStatus | None = None) -> list[HitlDraftResponse]`:** Kueri `select(HitlQueue)` dengan filter opsional `HitlQueue.status == status_filter`, urutkan `HitlQueue.created_at.desc(), HitlQueue.draft_id.desc()`, lalu perkaya via `_enrich_drafts()`. Tangkap `SQLAlchemyError` → `ApiError(503, "DATABASE_UNAVAILABLE", ...)`.
   - **`get_hitl_draft(db: Session, draft_id: uuid.UUID) -> HitlDraftResponse`:** Ambil `db.get(HitlQueue, draft_id)`; jika `None` lempar `ApiError(404, "HITL_DRAFT_NOT_FOUND", ...)`; jika ada kembalikan `_enrich_drafts(db, [draft])[0]`. Tangkap `SQLAlchemyError` → `503 DATABASE_UNAVAILABLE`.
   - **`approve_hitl_draft(db: Session, draft_id: uuid.UUID) -> HitlApproveResponse`:** Bungkus seluruh langkah 1–4 dalam 1 blok `try ... except SQLAlchemyError:` (`db.rollback()` + `ApiError(503, "DATABASE_UNAVAILABLE", ...)`) dengan membiarkan `ApiError` terlempar alami:
     1. Ambil `draft = db.get(HitlQueue, draft_id)` → jika `None`, lempar `ApiError(404, "HITL_DRAFT_NOT_FOUND", ...)`.
     2. Jalankan `update(HitlQueue).where(HitlQueue.draft_id == draft_id, HitlQueue.status == "PENDING_APPROVAL").values(status="APPROVED")`.
     3. Jika `(result.rowcount or 0) != 1`, simpan dulu `current_status = draft.status` **sebelum** memanggil `db.rollback()` (mencegah *expired attribute lazy-select* di SQLAlchemy 2.0), lalu lempar `ApiError(409, "HITL_DRAFT_ALREADY_PROCESSED", ...)` dengan detail `draft_id` & `current_status`.
     4. Panggil `db.refresh(draft)`, bentuk `enriched = _enrich_drafts(db, [draft])[0]`, susun `summary` bahasa Indonesia yang ringkas + `metadata_json` snapshot forensik 13 kunci bertipe JSON-safe (`str` untuk `draft_id`, `run_id`, `target_branch_id`, `ingredient_id`; `str | None` untuk `source_branch_id`, `locked_batch_id`, `proposed_supplier_id`; `float` untuk 5 nilai `Decimal`: `proposed_transfer_qty`, `proposed_po_qty`, `estimated_transfer_cost_idr`, `estimated_po_cost_idr`, `saved_waste_value_idr`; dan `bool` untuk `waste_risk_warning`), sisipkan 1 baris `AuditLog(event_type="HITL_APPROVED", actor_role="MANAGER", summary=..., snapshot_timestamp=ensure_utc(draft.snapshot_timestamp), idempotency_key=None, manual_override=False, reject_reason=None, metadata_json=...)`, lalu jalankan 1 `db.commit()` atomik & `db.refresh(audit_log)`.
     5. Kembalikan `HitlApproveResponse(draft=enriched, audit_log_id=audit_log.id, message=..., transfer_ticket_id=None, purchase_order_id=None)`.
   - **`execute_demo_reset(db: Session) -> DemoResetResponse`:** (dipisah komentar bagian jelas di bawah fungsi HITL)
     1. Jika `has_active_agent_run()` → lempar `ApiError(409, "AGENT_RUN_IN_PROGRESS", ...)`.
     2. Panggil `counts_dict = reset_simulation_data(db)` dalam `try/except SQLAlchemyError` → `ApiError(503, "DATABASE_UNAVAILABLE", ...)` (tanpa memanggil `clear_agent_runs()`).
     3. Panggil `clear_agent_runs()` **hanya setelah commit sukses** (tidak menyentuh `demo_session._ACTIVE_SESSIONS`).
     4. Kembalikan `DemoResetResponse(message=..., reset_at=datetime.now(timezone.utc), counts=ResetCounts(**counts_dict))`.

### Langkah 3 — Lapisan Router FastAPI & Kontrak OpenAPI (`backend/app/routers/hitl.py`, `backend/app/main.py`, `docs/api/openapi.json`)
1. **`backend/app/routers/hitl.py`:**
   - Buat `router = APIRouter(prefix="/api/hitl", tags=["HITL Approval"])`.
   - `GET /queue` (`operation_id="listHitlQueue"`, `response_model=list[HitlDraftResponse]`, query opsional `status: Annotated[OptionalHitlStatus, Query()] = None`, responses `422`/`503`).
   - `GET /{draft_id}` (`operation_id="getHitlDraft"`, `response_model=HitlDraftResponse`, path `draft_id: uuid.UUID`, responses `404`/`422`/`503`).
   - `POST /{draft_id}/approve` (`operation_id="approveHitlDraft"`, `response_model=HitlApproveResponse`, `dependencies=[Depends(require_demo_session)]`, path `draft_id: uuid.UUID`, responses `401`/`404`/`409`/`422`/`503`).
2. **`backend/app/main.py`:**
   - Impor `hitl` dari `backend.app.routers`, `require_demo_session` dari `backend.app.dependencies`, `DemoResetResponse` dari `backend.app.schemas`, dan `hitl_service` dari `backend.app.services`.
   - Daftarkan endpoint *thin* `POST /api/demo/reset` (`tags=["Demo & Quota"]`, `operation_id="resetDemoSimulation"`, `response_model=DemoResetResponse`, `dependencies=[Depends(require_demo_session)]`, responses `401`/`409`/`503`) yang memanggil `hitl_service.execute_demo_reset(db)`.
   - Tambahkan `app.include_router(hitl.router)` di bagian registrasi router.
3. **Sinkronisasi OpenAPI:** Jalankan `backend/.venv/Scripts/python.exe scripts/export_openapi.py` untuk memperbarui dan memvalidasi [`docs/api/openapi.json`](../api/openapi.json).

### Langkah 4 — Lapisan Tes Otomatis `pytest` (`backend/tests/test_hitl_and_reset_api.py`)
Tulis tes komprehensif (`T2`) yang mencakup seluruh *Acceptance Criteria*, 3 *Business Invariants*, dan 4 keputusan arsitektur (dengan teardown pembersihan `clear_agent_runs()` agar 100% terisolasi):
1. **Baca Antrean & Detail HITL (`GET /api/hitl/queue`, `GET /api/hitl/{draft_id}`):**
   - Publik tanpa `X-Demo-Session` mengembalikan `200 OK` (mode *read-only preview*, `RULE-02`).
   - Urutan `created_at DESC, draft_id DESC`, seluruh 5 field nama master terisi akurat (termasuk kasus `source_branch_id=None` / `proposed_supplier_id=None` mengembalikan `None` tanpa error).
   - Filter `?status=PENDING_APPROVAL` dan `?status=APPROVED` menyaring akurat; `?status=` (string kosong) ternormalisasi ke `None` dan mengembalikan `200 OK` semua draf; `?status=INVALID_STATUS` mengembalikan `422 VALIDATION_ERROR`.
   - `draft_id` bukan UUID mengembalikan `422 VALIDATION_ERROR`; UUID valid yang tidak ada di DB mengembalikan `404 HITL_DRAFT_NOT_FOUND`.
2. ***Approve* Dasar Atomik + `AuditLog` (`POST /api/hitl/{draft_id}/approve`):**
   - Tanpa `X-Demo-Session` atau token palsu → `401 DEMO_SESSION_REQUIRED`, status draf tetap `PENDING_APPROVAL`, `0` baris `AuditLog`.
   - Dengan sesi demo aktif → `200 OK`, `draft.status == "APPROVED"`, `transfer_ticket_id is None`, `purchase_order_id is None`, dan tepat **1 baris `AuditLog`** tersimpan dengan `event_type == "HITL_APPROVED"`, `actor_role == "MANAGER"`, `manual_override is False`, `snapshot_timestamp` cocok dengan draf, serta `metadata_json` memuat 13 kunci forensik lengkap.
   - Pemanggilan ulang pada draf `APPROVED` (dan juga pada draf berstatus `REJECTED` / `MANUAL_OVERRIDE`) → `409 HITL_DRAFT_ALREADY_PROCESSED`, jumlah baris `AuditLog` tetap `1` (0 duplikasi).
   - `draft_id` tidak ada → `404 HITL_DRAFT_NOT_FOUND`; bukan UUID → `422 VALIDATION_ERROR`.
3. **Reset Data Simulasi Penuh (`POST /api/demo/reset`):**
   - Tanpa `X-Demo-Session` → `401 DEMO_SESSION_REQUIRED` dengan 0 perubahan DB.
   - Setelah menambah data kustom (cabang/bahan/pemasok baru, memodifikasi nama `CBG-A`, mencatat `SalesLog`, membuat draf `HitlQueue` + `Approve` → `AuditLog`, menyisipkan `TransferTicket` & `PurchaseOrder`, serta mendaftarkan `RunRecord` `INTERRUPTED_HITL` di `_AGENT_RUNS`):
     - `POST /api/demo/reset` mengembalikan `200 OK` dengan `counts` tepat `{branches: 3, ingredients: 6, suppliers: 3, batches: 9, sales_logs: 5, hitl_queue: 0, transfer_tickets: 0, purchase_orders: 0, audit_logs: 0}`.
     - Nama `CBG-A` kembali menjadi `"Dapur Pusat Kemang"`, seluruh entitas kustom hilang, `get_agent_run(...)` mengembalikan `None` (`clear_agent_runs()` berjalan), dan `GET /api/demo/status` dengan token pemanggil tetap `session_active == True` (termasuk memverifikasi counter kuota di `_ACTIVE_SESSIONS` tidak ter-reset ke `0`).
   - Saat ada `RunRecord` berstatus `"RUNNING"` di `_AGENT_RUNS` → `POST /api/demo/reset` ditolak `409 AGENT_RUN_IN_PROGRESS` tanpa menghapus data DB maupun `_AGENT_RUNS`.
4. **Sanitasi Error Database (`503 DATABASE_UNAVAILABLE`):**
   - Menggunakan stub lokal `FailingRollbackSessionStub` yang melempar `OperationalError` berisi kredensial palsu (`secret_password_123@ep-demo.neon.tech`):
     - Seluruh 4 endpoint (`GET /api/hitl/queue`, `GET /api/hitl/{draft_id}`, `POST /api/hitl/{draft_id}/approve`, dan `POST /api/demo/reset`) mengembalikan `503 DATABASE_UNAVAILABLE`.
     - Respons JSON tidak mengandung `"secret_password_123"` maupun `"neon.tech"`.
     - Pada `POST /api/hitl/{draft_id}/approve` dan `POST /api/demo/reset` yang gagal DB, `stub.rolled_back is True` **dan** khusus reset, `RunRecord` yang ada di `_AGENT_RUNS` **tidak terhapus** (`clear_agent_runs()` tidak terpanggil).
5. **Uji `seed_baseline(commit=False)` & `reset_simulation_data()` Langsung:**
   - Memastikan kompatibilitas penuh pemanggilan `seed_baseline(session)` lama (default `commit=True`) dan `seed_baseline(session, commit=False)`.

---

## 6. Checklist Verifikasi Akhir (DoD)
- [ ] **Tier 1 (Linter):** `ruff check backend` lulus `0` error & `0` warning.
- [ ] **Tier 2 (Automated Tests):** Seluruh tes `pytest backend/tests/` lulus 100% (0 regresi pada tes eksisting + seluruh tes baru di `test_hitl_and_reset_api.py` hijau).
- [ ] **Tier 3 (Compile & OpenAPI Sanity):** `python -m compileall backend/app` Exit Code `0` dan `python scripts/export_openapi.py --validate` lulus dengan 4 operasi baru tercatat di `docs/api/openapi.json`.
- [ ] **Tier 4 (Visual Gate):** *BYPASS (Pure Backend — Zero UI Footprint)*.
- [ ] **Hygiene & Scope Guard:** 0 perubahan pada `frontend/`, `backend/migrations/`, `backend/app/models.py`, dan `backend/tests/conftest.py`; 0 kredensial/secret di `git diff`.
