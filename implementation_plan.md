# [TECH SPEC] [FEAT] Issue #20: Backend API Gerbang HITL Lanjutan & Checkpoint Retry DB (E2-S1a)

- **Target GitHub Issue:** #20 (`https://github.com/igoilhamramadhan-oss/DerwiGo/issues/20`)
- **Branch Terkait:** `feature/issue-20-backend-hitl-resilience`
- **Traceability (`PRD.md`):** `[Covers: FR-08, FR-09, FR-10, RULE-07, RULE-08, RULE-09, RULE-10]`
- **Prasasti Epik:** `docs/epics/e2-s1-hitl-resilience.md` *(Fase 1 dari 2: `E2-S1a` Backend -> `E2-S1b` Frontend)*
- **Arsip Permanen:** `docs/specs/issue-20-feat-backend-hitl-resilience.md`
- **Jalur Audit Kualitas (Tri-Track):** Track 1 - Pure Backend *(Zero UI Footprint; kontrak OpenAPI diekspor ke `docs/api/openapi.json` sebagai input Fase 2 `E2-S1b`)*
- **Status Pedagogy Plan Review (CS50 3-Sumbu):** `🟢 SIAP LANJUT` *(Seluruh 5 temuan: 3 `[must-fix]`, 1 `[simplicity]`, 1 `[readability]` telah dirapikan ke dalam spesifikasi di bawah)*

---

## 1. Ringkasan Konsensus Arsitektur Terkunci (`/design-review #20`)

1. **Isu 1 (Pre-Flight State Check `RULE-09` - Opsi 1: 2 Fase + Commit Stale Sebelum Raise `409`):**
   - Validasi berjalan dalam fase terpisah (`_enforce_preflight_or_mark_stale`) sebelum blok `try ... except ApiError: db.rollback()` eksekusi transfer/PO di `hitl_service.py`, sehingga perubahan status `STALE_REPLAN_REQUIRED` + `AuditLog(event_type="PREFLIGHT_STALE_BLOCKED")` ter-`commit()` permanen sebelum `ApiError(409, "PREFLIGHT_STALE_REPLAN_REQUIRED")` dilempar.
   - Kondisi stale: (a) ditemukan `SalesLog` baru (`ensure_utc(max_recorded_at) > ensure_utc(draft.snapshot_timestamp)`) via `db.scalars(select(func.max(SalesLog.recorded_at))...).first()` pada `ingredient_id` dan cabang terkait (`target_branch_id`, plus `source_branch_id` bila transfer `> 0`), atau (b) *batch* donor hilang / `remaining_qty <= 0`, atau (c) sisa umur simpan *batch* donor `<= 12.0` jam (`compute_hours_to_expiry <= CRITICAL_EXPIRY_HOURS`).
   - *Presisi Timestamp Lintas SQLite/PostgreSQL:* `record_manual_sale()` di `backend/app/services/inventory_service.py` mengisi `recorded_at=datetime.now(timezone.utc)` secara eksplisit (nol migrasi) agar presisi mikrodetik seragam dengan `snapshot_timestamp` saat pengujian SQLite maupun Neon.
   - *Kompatibilitas E2-S2 (`test_downstream_execution_api.py`):* `validate_draft_execution_fields(draft)` tetap dijalankan pertama (`409 INVALID_HITL_DRAFT_STATE`), dan kekurangan stok parsial di mana donor masih `> 0`, `> 12` jam, serta tanpa `SalesLog` baru tetap ditangani oleh `issue_transfer_ticket_for_draft()` dengan `409 INSUFFICIENT_DONOR_BATCH_STOCK` (rollback penuh, status tetap `PENDING_APPROVAL`).
   - Manajer memicu evaluasi ulang secara sadar lewat `POST /api/hitl/{draft_id}/replan`.

2. **Isu 2 (Pagar Risiko `/edit-approve` `RULE-07` - Opsi 1: Lookup `AgentRun.context_json` + Fallback `SalesLog` 24 Jam):**
   - Harga PO, ongkos transfer, dan `saved_waste_value_idr` (`proposed_transfer_qty * ingredient.unit_cost_idr`, atau `0.00` jika transfer `== 0`) selalu dihitung ulang oleh server. Jika `proposed_po_qty == 0`, `effective_supplier_id` otomatis dinormalisasi menjadi `None`.
   - Batas fisik (transfer `> remaining_qty` donor, transfer `> 0` tanpa `locked_batch_id`, atau pemasok tidak cocok bahan) ditolak keras `409` tanpa opsi override.
   - 3 pagar risiko lunak: (a) `max_consumable_qty > ZERO and proposed_po_qty > max_consumable_qty` (*risiko waste*, di mana `effective_burn_rate_per_hour` dibaca dari `AgentRun.context_json` via `draft.run_id` dengan fallback helper deterministik `SalesLog` 24 jam + `safety_stock_qty`), (b) `proposed_po_qty > 0` dan `supplier.moq_qty > 0` dan `proposed_po_qty < supplier.moq_qty` (*pelanggaran MOQ*), atau (c) total biaya baru `> total biaya rencana awal agen` (*lonjakan anggaran*).
   - Bila minimal 1 pagar risiko terlanggar dan `confirm_override=False` -> tolak `409 OVERRIDE_CONFIRMATION_REQUIRED` (`0` mutasi DB) dengan rincian `detail.risk_reasons` dan estimasi biaya baru. Bila `confirm_override=True` -> sahkan sebagai `MANUAL_OVERRIDE` + `AuditLog.manual_override = True` + sinkronkan `draft.waste_risk_warning` & badge `"WASTE_RISK_WARNING"` + simpan nilai sebelum vs sesudah di `metadata_json`. Bila `0` risiko -> sahkan langsung sebagai `APPROVED` (`manual_override = False`).

3. **Isu 3 (`/replan` & `/reject` Maks 2x `RULE-08` - Opsi 1: Prompt `reject_feedback` + 3 Filter Koreksi Deterministik Opsional):**
   - Parameter skenario awal & mode (`LIVE_GEMINI` / `REPLAY_MODE`) diwarisi lewat helper bersama `_build_replan_request_and_mode(db, draft, *, reject_feedback=None)` yang membaca `AgentRun.request_json` (fallback `CUSTOM` `1.0x`).
   - `HitlRejectRequest` mewajibkan `reject_reason` (3-500 karakter) ditambah 3 filter koreksi opsional terstruktur (`avoid_supplier_id`, `avoid_source_branch_id`, `prefer_fastest_lead_time`) yang bekerja 100% deterministik pada Tool 2, 3, dan 4 di `tools.py` (baik di `LIVE_GEMINI` maupun `REPLAY_MODE`).
   - Konstanta eksplisit: `MAX_AGENT_REPLAN_REJECTS = 2` dan `MAX_RECORDED_REJECT_COUNT = 3`.
   - Penolakan ke-1 dan ke-2 (`reject_count < MAX_AGENT_REPLAN_REJECTS`): draf lama menjadi `REJECTED`, tulis `AuditLog(event_type="HITL_REJECTED")`, lalu lahir `replan_run_id` baru membawa `initial_reject_count = draft.reject_count + 1`.
   - Penolakan ke-3 (`reject_count >= MAX_AGENT_REPLAN_REJECTS`): naikkan `reject_count` ke `MAX_RECORDED_REJECT_COUNT` (`3`), `replan_run_id = None`, `manual_adjustment_required = True`, tulis `AuditLog(event_type="HITL_REJECT_LIMIT_REACHED")`, dan `0` run agen baru dibuat. Status tetap `PENDING_APPROVAL` agar Manajer bisa langsung `/edit-approve`, kecuali bila `close_permanently=True` (status diubah menjadi `REJECTED`).

4. **Isu 4 (Checkpoint DB `agent_runs` & Resume SSE `FR-10` - Opsi 1: DB-First Write-Through Store):**
   - Tambah model `AgentRun` (`agent_runs`) via migrasi Alembic aditif murni `0002_add_agent_runs.py` (0 perubahan pada 9 tabel lama; `audit_logs` tetap steril).
   - Seluruh jalur API membaca & meng-commit checkpoint (`checkpoint_step` `0..MAX_CHECKPOINT_STEP`, `context_json` lengkap dengan seluruh `Decimal` presisi penuh `str` + 4 atribut koreksi baru, `events_json`, `status`, `draft_id`, `error_message`) langsung ke tabel `agent_runs`, sambil menyinkronkan mirror opsional `_AGENT_RUNS`.
   - *Kompatibilitas Penuh Suite Tes Eksisting (`test_agent_sse.py` & `test_hitl_and_reset_api.py`):*
     - Di `get_agent_run(run_id, db=None)`: cek mirror `_AGENT_RUNS.get(str(run_id))` lebih dulu bila `cached.status == "RUNNING"` (mencegah `"PENDING"` DB menimpa status in-process `"RUNNING"` di `test_agent_sse.py:287-294`); selain itu muat dari DB lalu sinkronkan mirror.
     - Di `_load_run_record_from_db`: bungkus `uuid.UUID(str(run_id))` dalam `try ... except ValueError: return None` agar string non-UUID seperti `bukan-uuid-valid` selalu mengembalikan `404 AGENT_RUN_NOT_FOUND` (`test_agent_sse.py:273-275`).
     - Di `has_active_agent_run(db=db)` dan `_enforce_preflight_or_mark_stale`: gunakan `db.scalars(...).first()` (bukan `db.scalar()`) agar kompatibel dengan `FailingRollbackSessionStub` di `test_hitl_and_reset_api.py:59-88`, dan bungkus `has_active_agent_run(db=db)` + `reset_simulation_data(db)` di `execute_demo_reset` dalam 1 blok `try ... except SQLAlchemyError: db.rollback(); raise ApiError(503, ...)`.
   - `POST /api/demo/reset` menghapus baris `AgentRun` pada urutan ke-0 `RESET_DELETE_ORDER` secara atomik, sementara `ResetCounts` mempertahankan 9 kunci baseline eksisting demi kompatibilitas penuh `test_hitl_and_reset_api.py:559` dan Frontend `E1-S4b`.
   - Saat *Resume* (`POST /api/agent/runs/{run_id}/retry` -> `GET /api/agent/runs/{run_id}/stream` dengan `checkpoint_step > 0`), SSE memutar ulang event langkah `1..checkpoint_step` yang sudah lulus (membuang event `FAILED` lama), menyusun 1 *Grounded Checkpoint Resume Prompt* dari hasil langkah `1..checkpoint_step`, lalu mengeksekusi loop hanya untuk `TOOL_SEQUENCE[checkpoint_step:]`. Bila inisialisasi klien Gemini gagal saat resume, gunakan `next_step = min(run.checkpoint_step + 1, MAX_CHECKPOINT_STEP)` agar checkpoint langkah sebelumnya tidak pernah terhapus!

---

## 2. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Baru yang Dibuat
1. `backend/migrations/versions/0002_add_agent_runs.py` - Migrasi Alembic aditif murni untuk tabel `agent_runs` (`down_revision = "0001_initial_core_tables"`).
2. `backend/tests/test_hitl_resilience_api.py` - Suite `pytest` lengkap untuk 4 Invariant (`RULE-09`, `RULE-07`, `RULE-08`, `FR-10`), otorisasi `401`, validasi `422`, konflik `409`, pembuktian *Retry* dari DB setelah `clear_agent_runs()`, dan sanitasi `503`.

### Berkas Eksisting yang Dimodifikasi (Waspada Regresi)
1. `backend/app/models.py` - Tambah model ORM `AgentRun` (`agent_runs`); nol perubahan pada 9 tabel lama.
2. `backend/app/seed.py` - Tambahkan `AgentRun` di urutan paling awal `RESET_DELETE_ORDER`.
3. `backend/tests/conftest.py` - Tambahkan `AgentRun` di urutan paling awal pembersihan `isolated_db_session`.
4. `backend/app/schemas.py` - Tambah satu sumber `AgentRunStatus`, `HitlEditApproveRequest`, `HitlRejectRequest`, `HitlRejectResponse`, dan `AgentRunStatusResponse`.
5. `backend/app/tools.py` - Ekstrak helper `compute_branch_burn_rate_per_hour()`, tambah field koreksi & `initial_reject_count` di `RunContext`, dukung filter koreksi deterministik opsional di Tool 2-4, dan tulis `reject_count=ctx.initial_reject_count` di Tool 5.
6. `backend/app/services/inventory_service.py` - Isi `recorded_at=datetime.now(timezone.utc)` secara eksplisit di `record_manual_sale()` (1 baris, presisi mikrodetik seragam SQLite/Neon).
7. `backend/app/agent.py` - Impor `AgentRunStatus` dari `schemas.py`, tambah konstanta `MAX_CHECKPOINT_STEP`, serialisasi penuh `RunContext` (termasuk 4 field baru & `Decimal` `str`), persistensi DB-first write-through `agent_runs`, guard UUID, prioritas mirror `RUNNING`, `get_agent_run_status()`, `retry_agent_run()`, `has_active_agent_run(db=None)` via `db.scalars(...).first()`, serta resume SSE `checkpoint_step + 1` dengan *Grounded Checkpoint Resume Prompt* & preservasi checkpoint saat init klien gagal.
8. `backend/app/services/hitl_service.py` - Tambah konstanta `MAX_AGENT_REPLAN_REJECTS = 2` & `MAX_RECORDED_REJECT_COUNT = 3`, helper `_enforce_preflight_or_mark_stale()` (`effective_transfer_qty`), `_resolve_max_consumable_qty()`, `_evaluate_edit_risks()`, 2 helper datar anti-duplikasi (`_finalize_hitl_approval_transaction()` & `_build_replan_request_and_mode()`), `replan_stale_hitl_draft()`, `edit_and_approve_hitl_draft()`, `reject_hitl_draft()`, integrasikan *Pre-Flight* + sanitasi `503` ke `approve_hitl_draft()`, dan perbarui `execute_demo_reset()` dengan `try/except SQLAlchemyError` (`db.rollback()` + `503`).
9. `backend/app/routers/hitl.py` - Daftarkan `POST /api/hitl/{draft_id}/replan`, `POST /api/hitl/{draft_id}/edit-approve`, dan `POST /api/hitl/{draft_id}/reject` (menggunakan `session_token: Annotated[str, Depends(require_demo_session)]`).
10. `backend/app/main.py` - Daftarkan `GET /api/agent/runs/{run_id}` & `POST /api/agent/runs/{run_id}/retry`, sambungkan `post_agent_what_if` & `get_agent_run_stream` ke store `agent_runs` DB dengan sanitasi `503`.
11. `docs/api/openapi.json` - Ekspor ulang kontrak OpenAPI lewat `scripts/export_openapi.py`.

*(Dilarang menyentuh berkas di dalam `frontend/` atau 3 file tes lama `test_agent_sse.py`, `test_hitl_and_reset_api.py`, `test_downstream_execution_api.py`.)*

---

## 3. Rencana Implementasi *Bottom-Up*

### Lapisan 1: Model ORM, Migrasi Alembic `0002`, Seeder, & Fixture Uji
1. **`backend/app/models.py`:** Tambah class `AgentRun(Base)` (`__tablename__ = "agent_runs"`):
   - Kolom:
     - `run_id: Mapped[uuid.UUID]` (`UUID(as_uuid=True)`, PK, `default=uuid.uuid4`)
     - `session_token: Mapped[str]` (`String(128)`, `nullable=False`)
     - `scenario_code: Mapped[str]` (`String(64)`, `nullable=False`)
     - `request_json: Mapped[dict[str, Any]]` (`JSONB`, `nullable=False`, `server_default=text("'{}'::jsonb")`)
     - `mode: Mapped[str]` (`String(24)`, `nullable=False`)
     - `status: Mapped[str]` (`String(24)`, `nullable=False`)
     - `checkpoint_step: Mapped[int]` (`Integer`, `nullable=False`, `server_default=text("0")`)
     - `context_json: Mapped[dict[str, Any]]` (`JSONB`, `nullable=False`, `server_default=text("'{}'::jsonb")`)
     - `events_json: Mapped[list[dict[str, Any]]]` (`JSONB`, `nullable=False`, `server_default=text("'[]'::jsonb")`)
     - `draft_id: Mapped[uuid.UUID | None]` (`UUID(as_uuid=True)`, `ForeignKey("hitl_queue.draft_id", ondelete="SET NULL")`, `nullable=True`)
     - `error_message: Mapped[str | None]` (`Text`, `nullable=True`)
     - `created_at: Mapped[datetime]` (`DateTime(timezone=True)`, `nullable=False`, `server_default=func.now()`)
     - `updated_at: Mapped[datetime]` (`DateTime(timezone=True)`, `nullable=False`, `server_default=func.now()`)
   - Constraints & Index:
     - `CheckConstraint("mode IN ('LIVE_GEMINI', 'REPLAY_MODE')", name="ck_agent_runs_valid_mode")`
     - `CheckConstraint("status IN ('PENDING', 'RUNNING', 'FAILED', 'INTERRUPTED_HITL')", name="ck_agent_runs_valid_status")`
     - `CheckConstraint("checkpoint_step BETWEEN 0 AND 5", name="ck_agent_runs_checkpoint_range")`
     - `Index("ix_agent_runs_status", "status")`
2. **`backend/migrations/versions/0002_add_agent_runs.py`:**
   - `revision = "0002_add_agent_runs"`, `down_revision = "0001_initial_core_tables"`.
   - `upgrade()` membuat tabel `agent_runs` + `ix_agent_runs_status`; `downgrade()` menghapus index dan tabel `agent_runs`.
3. **`backend/app/seed.py` & `backend/tests/conftest.py`:**
   - Impor `AgentRun` dan letakkan di indeks ke-0 pada `RESET_DELETE_ORDER` (`seed.py`) serta tuple pembersihan `isolated_db_session` (`conftest.py`).

### Lapisan 2: Skema Pydantic (`schemas.py`), Presisi POS (`inventory_service.py`), & Logika Deterministik (`tools.py`)
4. **`backend/app/schemas.py`:**
   - Tambah `AgentRunStatus = Literal["PENDING", "RUNNING", "FAILED", "INTERRUPTED_HITL"]` (satu-satunya sumber kebenaran, diimpor oleh `agent.py`).
   - Tambah `HitlEditApproveRequest`:
     - `proposed_transfer_qty: Decimal` (`ge=0`, `le=Decimal("99999999.99")`, `decimal_places=2`)
     - `proposed_po_qty: Decimal` (`ge=0`, `le=Decimal("99999999.99")`, `decimal_places=2`)
     - `proposed_supplier_id: str | None = Field(default=None, max_length=64)` *(validator trim string kosong -> `None`)*
     - `confirm_override: bool = False`
     - `model_validator(mode="after")`: tolak jika `proposed_transfer_qty + proposed_po_qty <= 0`, dan tolak jika `proposed_po_qty > 0` namun `proposed_supplier_id` kosong.
   - Tambah `HitlRejectRequest`:
     - `reject_reason: str = Field(min_length=3, max_length=500)` *(pakai `str_strip_whitespace=True` agar spasi saja gagal validasi `422`)*
     - `close_permanently: bool = False`
     - `avoid_supplier_id: str | None = Field(default=None, max_length=64)` *(kosong -> `None`)*
     - `avoid_source_branch_id: str | None = Field(default=None, max_length=64)` *(kosong -> `None`)*
     - `prefer_fastest_lead_time: bool = False`
   - Tambah `HitlRejectResponse`: `draft`, `audit_log_id`, `reject_count`, `manual_adjustment_required`, `replan_run_id`, `stream_url`, `mode`, `message`.
   - Tambah `AgentRunStatusResponse`: `run_id`, `scenario_code`, `mode`, `status`, `checkpoint_step`, `draft_id`, `error_message`, `events`, `created_at`, `updated_at`.
5. **`backend/app/services/inventory_service.py`:**
   - Pada `record_manual_sale()` (sekitar baris 210), isi `recorded_at=datetime.now(timezone.utc)` (`# noqa: UP017`) secara eksplisit pada objek `SalesLog` agar presisi mikrodetik seragam antara `SalesLog` dan `snapshot_timestamp` di SQLite maupun PostgreSQL.
6. **`backend/app/tools.py`:**
   - Ekstrak fungsi publik `compute_branch_burn_rate_per_hour(session: Session, branch_id: str, ingredient: Ingredient, now: datetime) -> tuple[Decimal, Decimal, str]` yang mengembalikan `(base_24h_demand, base_burn_rate_per_hour, burn_rate_source)` agar Tool 1 dan fallback `hitl_service.py` memakai satu sumber kebenaran rumus.
   - Tambah 4 field default aman pada `RunContext`: `initial_reject_count: int = 0`, `avoid_supplier_id: str | None = None`, `avoid_source_branch_id: str | None = None`, `prefer_fastest_lead_time: bool = False`.
   - Tool 2 (`evaluate_internal_transfer`): lewati *batch* dengan `batch.branch_id == ctx.avoid_source_branch_id` dan catat di `rejected_reasons`.
   - Tool 3 (`compare_supplier_catalog`): jika `supplier.id == ctx.avoid_supplier_id`, tandai `availability = "excluded"`.
   - Tool 4 (`calculate_shelf_life_procurement`): jika `ctx.prefer_fastest_lead_time` aktif, pilih penawaran yang memenuhi MOQ berdasarkan `(int(offer["lead_time_hours"]), Decimal(str(offer["effective_unit_price_idr"])) * capped_target)`.
   - Tool 5 (`stage_operational_drafts`): simpan `reject_count=min(max(ctx.initial_reject_count, 0), 3)`.

### Lapisan 3: DB Checkpoint (`agent.py`), Service HITL (`hitl_service.py`), & Thin Routers (`hitl.py`, `main.py`)
7. **`backend/app/agent.py`:**
   - Impor `AgentRunStatus` dari `backend.app.schemas` (hapus `RunStatus` duplikat) dan definisikan `MAX_CHECKPOINT_STEP = len(TOOL_SEQUENCE)`.
   - Tambah helper `_parse_iso_utc(raw: str) -> datetime` (aman Python 3.10: `.replace("Z", "+00:00")`), `_parse_uuid_or_none(raw: str) -> uuid.UUID | None`, `serialize_run_context(ctx: RunContext) -> dict[str, Any]`, dan `deserialize_run_context(...) -> RunContext` yang menyertakan seluruh atribut termasuk `initial_reject_count`, `avoid_supplier_id`, `avoid_source_branch_id`, `prefer_fastest_lead_time`, dan menyimpan seluruh `Decimal` sebagai `str` presisi penuh.
   - Tambah helper DB linear: `_persist_run_record(db: Session, record: RunRecord, *, commit: bool = True) -> None` dan `_load_run_record_from_db(db: Session, run_id: str) -> RunRecord | None` (memakai `_parse_uuid_or_none` -> `None` jika non-UUID).
   - Perbarui `create_agent_run(..., db: Session | None = None, commit: bool = True, initial_reject_count: int = 0, avoid_supplier_id: str | None = None, avoid_source_branch_id: str | None = None, prefer_fastest_lead_time: bool = False)`: simpan ke `_AGENT_RUNS`, dan bila `db` diberikan, persist ke `agent_runs` (`commit` atau `flush`).
   - Perbarui `get_agent_run(run_id: str, db: Session | None = None)`: cek `cached = _AGENT_RUNS.get(str(run_id))` lebih dulu bila `cached is not None and cached.status == "RUNNING"` -> kembalikan langsung; selain itu bila `db` diberikan, muat dari `agent_runs` lalu sinkronkan mirror `_AGENT_RUNS`; fallback ke `cached`.
   - Perbarui `has_active_agent_run(db: Session | None = None) -> bool`: cek `_AGENT_RUNS` terlebih dahulu, lalu bila `db` diberikan cek `db.scalars(select(AgentRun.run_id).where(AgentRun.status == "RUNNING").limit(1)).first() is not None`.
   - Tambah `get_agent_run_status(run_id: str, db: Session) -> AgentRunStatusResponse` (`404 AGENT_RUN_NOT_FOUND` jika tidak ada atau non-UUID; `503 DATABASE_UNAVAILABLE` ter-sanitasi bila `SQLAlchemyError`).
   - Tambah `retry_agent_run(run_id: str, db: Session) -> AgentRunStartResponse`:
     - Muat `RunRecord` via `get_agent_run(run_id, db=db)` (`404 AGENT_RUN_NOT_FOUND` jika tidak ada).
     - Tolak `409 AGENT_RUN_NOT_RETRYABLE` jika `status != "FAILED"` (detail `current_status`).
     - Set `status = "PENDING"`, `error_message = None`, pangkas event gagal (`step_index <= checkpoint_step` dan `status != "FAILED"`), persist & `db.commit()` (rollback + `503` bila `SQLAlchemyError`), sinkronkan `_AGENT_RUNS`, dan kembalikan `AgentRunStartResponse`.
   - Perbarui `_stream_replay_mode`, `_stream_live_gemini`, dan `stream_agent_run`:
     - Tambah `_persist_checkpoint(session_factory, run)` (membuka short-lived session untuk menyimpan status, `checkpoint_step`, `context_json`, `events_json`, `draft_id`, `error_message` ke `agent_runs`).
     - Saat memulai stream: persist status `RUNNING`. Jika `run.checkpoint_step > 0`, putar ulang event sukses (`step_index <= run.checkpoint_step`) lalu iterasi hanya pada `enumerate(TOOL_SEQUENCE[run.checkpoint_step:], start=run.checkpoint_step + 1)`.
     - Di `_stream_live_gemini`: bila init klien gagal, gunakan `next_step = min(run.checkpoint_step + 1, MAX_CHECKPOINT_STEP)` dan `TOOL_SEQUENCE[next_step - 1]` (menjaga `checkpoint_step` langkah sebelumnya utuh!). Bila `run.checkpoint_step > 0`, inisialisasi `contents = [_build_checkpoint_resume_prompt(run)]`.
     - Pada blok `finally`: jika `run.status == "RUNNING"` (disconnect), set `FAILED` dan persist checkpoint ke DB.
8. **`backend/app/services/hitl_service.py`:**
   - Konstanta bisnis & event: `MAX_AGENT_REPLAN_REJECTS = 2`, `MAX_RECORDED_REJECT_COUNT = 3`, `PREFLIGHT_STALE_EVENT_TYPE = "PREFLIGHT_STALE_BLOCKED"`, `MANUAL_OVERRIDE_EVENT_TYPE = "HITL_MANUAL_OVERRIDE"`, `REJECTED_EVENT_TYPE = "HITL_REJECTED"`, `REJECT_LIMIT_EVENT_TYPE = "HITL_REJECT_LIMIT_REACHED"`.
   - Tambah `_enforce_preflight_or_mark_stale(db: Session, draft: HitlQueue, *, effective_transfer_qty: Decimal | None = None) -> None`:
     1. Pakai `db.scalars(select(func.max(SalesLog.recorded_at))...).first()` untuk cek `SalesLog` baru pasca-`snapshot_timestamp`.
     2. Jika `resolved_transfer_qty > ZERO` dan `draft.locked_batch_id` ada: cek `batch is None`, `batch.remaining_qty <= ZERO`, atau `compute_hours_to_expiry(batch.expires_at, now) <= CRITICAL_EXPIRY_HOURS` (saat `batch.branch_id == draft.source_branch_id and batch.ingredient_id == draft.ingredient_id`).
     3. Bila stale: Conditional `UPDATE` `PENDING_APPROVAL` -> `STALE_REPLAN_REQUIRED` + update `badges` + 1 `AuditLog(PREFLIGHT_STALE_EVENT_TYPE)` -> `db.commit()` (rollback & `503` bila `SQLAlchemyError`), lalu **di luar blok rollback** lempar `ApiError(409, "PREFLIGHT_STALE_REPLAN_REQUIRED", detail={"draft_id": ..., "status": "STALE_REPLAN_REQUIRED", "reasons": stale_reasons})`.
   - Tambah 2 helper datar anti-duplikasi:
     1. **`_finalize_hitl_approval_transaction(...) -> HitlApproveResponse`:** Menjalankan Conditional Atomic `UPDATE` `WHERE status == 'PENDING_APPROVAL'` (dengan nilai ubahan opsional untuk `/edit-approve`), penerbitan tiket `IN_TRANSIT` & PO idempoten (`execution_service.py`), enrich 5 nama master, penulisan 1 `AuditLog` (`HITL_APPROVED` / `HITL_MANUAL_OVERRIDE`), `db.commit()`, serta rollback aman pada `ApiError` / `IntegrityError` / `SQLAlchemyError` (`503`).
     2. **`_build_replan_request_and_mode(db: Session, draft: HitlQueue, *, reject_feedback: str | None = None) -> tuple[WhatIfRequest, AgentRunMode]`:** Membaca `AgentRun.request_json` via `draft.run_id` (fallback `CUSTOM` `1.0x`) dan menentukan `LIVE_GEMINI` vs `REPLAY_MODE`.
   - Tambah `_resolve_max_consumable_qty(db, draft, ingredient)` (lookup `AgentRun.context_json["effective_burn_rate_per_hour"]` -> fallback `compute_branch_burn_rate_per_hour`) dan `_evaluate_edit_risks(...)` (guard `max_consumable_qty > ZERO` untuk `WASTE_SHELF_LIFE_EXCEEDED`, `PO_BELOW_MOQ`, `BUDGET_EXCEEDED`).
   - Implementasikan 4 fungsi publik linear:
     - `approve_hitl_draft(db, draft_id, idempotency_key)` *(Fase 1: lookup `404` + status `PENDING_APPROVAL` + `validate_draft_execution_fields` + `_enforce_preflight_or_mark_stale` dengan catch `SQLAlchemyError` -> `db.rollback()` + `503`; Fase 2: `_finalize_hitl_approval_transaction`)*.
     - `replan_stale_hitl_draft(db, draft_id, session_token)` *(cek `STALE_REPLAN_REQUIRED`, `_build_replan_request_and_mode`, `create_agent_run(..., db=db, initial_reject_count=draft.reject_count)`)*.
     - `edit_and_approve_hitl_draft(db, draft_id, payload, idempotency_key)` *(Fase 1: validasi status & batas fisik + `_enforce_preflight_or_mark_stale(effective_transfer_qty=payload.proposed_transfer_qty)` + cek `donor_batch.remaining_qty >= payload.proposed_transfer_qty` + hitung ulang `new_transfer_cost_idr`, `new_po_cost_idr`, `new_saved_waste_value_idr`, normalisasi `effective_supplier_id = None` bila `proposed_po_qty == 0` + `_evaluate_edit_risks` -> `409 OVERRIDE_CONFIRMATION_REQUIRED` bila berisiko & `confirm_override=False`; Fase 2: `_finalize_hitl_approval_transaction` dengan status `MANUAL_OVERRIDE` / `APPROVED`, sinkronisasi `waste_risk_warning` + badge, dan snapshot `original_*` vs `edited_*` di `metadata_json`)*.
     - `reject_hitl_draft(db, draft_id, payload, session_token)` *(validasi `PENDING_APPROVAL` & opsional `avoid_supplier_id`/`avoid_source_branch_id`; bila `reject_count < MAX_AGENT_REPLAN_REJECTS`: Conditional `UPDATE` -> `REJECTED` + `AuditLog` + `create_agent_run(..., db=db, commit=False, initial_reject_count=draft.reject_count + 1)` + 1 `db.commit()`; bila `reject_count >= MAX_AGENT_REPLAN_REJECTS`: set `reject_count = MAX_RECORDED_REJECT_COUNT`, tutup ke `REJECTED` hanya jika `close_permanently=True`, tulis `AuditLog(HITL_REJECT_LIMIT_REACHED)`, `replan_run_id=None`, `manual_adjustment_required=True`)*.
   - Perbarui `execute_demo_reset(db)`: bungkus `has_active_agent_run(db=db)` dan `reset_simulation_data(db)` dalam 1 `try ... except SQLAlchemyError: db.rollback(); raise ApiError(503, ...)`.
9. **`backend/app/routers/hitl.py` & `backend/app/main.py`:**
   - Tambah di `hitl.py`: `POST /{draft_id}/replan` (`202`, `session_token: Annotated[str, Depends(require_demo_session)]`), `POST /{draft_id}/edit-approve` (`200`, `require_demo_session`, opsional header `Idempotency-Key`), `POST /{draft_id}/reject` (`200`, `session_token: Annotated[str, Depends(require_demo_session)]`).
   - Tambah di `main.py`: `GET /api/agent/runs/{run_id}` (`200`, read-only publik, `run_id: str`) dan `POST /api/agent/runs/{run_id}/retry` (`202`, `require_demo_session`, `run_id: str`). Perbarui `post_agent_what_if` (pass `db=db` di dalam `try ... except SQLAlchemyError`) dan `get_agent_run_stream` (muat via `session_factory` dari DB dalam `try ... except SQLAlchemyError` dengan fallback `_AGENT_RUNS`).
   - Ekspor ulang `docs/api/openapi.json` memakai `python scripts/export_openapi.py`.

### Lapisan 4: Uji Otomatis `pytest` (`T2, L2`)
10. **`backend/tests/test_hitl_resilience_api.py`** *(selalu meng-override **kedua** `get_db` & `get_session_factory` ke `seeded_session_factory` / DB uji, mengacu pola `test_agent_sse.py:44-50`)*:
    - **Pre-Flight Check (`RULE-09`):**
      1. `test_preflight_blocks_when_donor_batch_expiry_at_or_below_12h_and_commits_stale` (`409 PREFLIGHT_STALE_REPLAN_REQUIRED`, DB tersimpan `STALE_REPLAN_REQUIRED` + 1 `AuditLog`, 0 tiket/PO).
      2. `test_preflight_blocks_when_new_sales_log_recorded_after_snapshot` (suntik `POST /api/sales-logs` tepat setelah agen selesai -> `409 PREFLIGHT_STALE_REPLAN_REQUIRED` + `STALE_REPLAN_REQUIRED`).
      3. `test_replan_stale_draft_starts_new_agent_run_and_rejects_non_stale` (`POST /replan` 202 + `stream_url`, tolak 409 pada draf bukan `STALE_REPLAN_REQUIRED`).
    - **Edit & Approve + `MANUAL_OVERRIDE` (`RULE-07`):**
      4. `test_edit_approve_safe_change_approves_directly_with_server_recalculated_cost` (ubah transfer/PO lebih hemat & aman -> 200 `APPROVED`, `manual_override=False`, verifikasi `saved_waste_value_idr` dihitung ulang & `proposed_supplier_id=None` saat PO == 0).
      5. `test_edit_approve_risky_change_requires_confirmation_then_approves_as_manual_override` (PO melebihi `max_consumable` / di bawah MOQ / melebihi biaya awal + `confirm_override=False` -> `409 OVERRIDE_CONFIRMATION_REQUIRED` + 0 mutasi DB; lalu `confirm_override=True` -> 200 `MANUAL_OVERRIDE` + `AuditLog.manual_override=True` + sinkronisasi `waste_risk_warning` + tiket/PO idempoten).
      6. `test_edit_approve_rejects_hard_physical_limits_and_empty_plan` (transfer `> remaining_qty` -> `409 INSUFFICIENT_DONOR_BATCH_STOCK` meski `confirm_override=True`; transfer 0 + PO 0 -> `422`; Pre-Flight stale pada `/edit-approve` -> `409 PREFLIGHT_STALE_REPLAN_REQUIRED`).
    - **Reject & Re-Plan Maks 2x (`RULE-08`):**
      7. `test_reject_validates_empty_reason_and_replans_up_to_twice_with_deterministic_constraints` (kosong -> `422`; reject 1 dengan `avoid_supplier_id="SUP-BACKUP"` -> `REJECTED` + run baru menghasilkan draf `reject_count=1` tanpa `SUP-BACKUP`; reject 2 -> run baru `reject_count=2`).
      8. `test_third_reject_stops_replanning_and_opens_manual_adjustment_mode` (`reject_count == 2` -> `/reject` mengembalikan `replan_run_id=None`, `manual_adjustment_required=True`, `reject_count=3`, 0 run baru, lalu draf tetap bisa diselesaikan via `/edit-approve`, dan opsi `close_permanently=True` mengunci `REJECTED`).
    - **Checkpoint DB & *Retry* SSE (`FR-10`, `RULE-10`):**
      9. `test_retry_resumes_from_db_checkpoint_after_in_memory_cache_cleared` (stub Gemini gagal di step 3 -> `checkpoint_step=2` di tabel `agent_runs` -> panggil `agent.clear_agent_runs()` untuk simulasi restart server -> `GET /api/agent/runs/{run_id}` `200 FAILED` -> `POST /api/agent/runs/{run_id}/retry` `202` -> stream SSE lanjut tepat dari step 3-5 tanpa mengeksekusi ulang tool 1-2 dan mempertahankan `initial_reject_count` + filter koreksi hingga `INTERRUPTED_HITL`).
      10. `test_retry_rejects_non_failed_runs_and_demo_reset_wipes_agent_runs_table` (`409 AGENT_RUN_NOT_RETRYABLE` pada status `INTERRUPTED_HITL`/`RUNNING`, `404 AGENT_RUN_NOT_FOUND` pada `bukan-uuid-valid`; `POST /api/demo/reset` menghapus baris `agent_runs` ke `0` sambil mempertahankan `ResetCounts` 9 kunci).
    - **Auth Guard (`RULE-02`) & OWASP `503` Sanitization:**
      11. `test_all_new_mutation_endpoints_require_demo_session_while_run_status_is_public` (`401` pada `/replan`, `/edit-approve`, `/reject`, `/retry` tanpa `X-Demo-Session`; `200` publik pada `GET /api/agent/runs/{run_id}`).
      12. `test_db_failure_returns_sanitized_503_without_leaking_credentials` (verifikasi `FailingRollbackSessionStub` -> `503 DATABASE_UNAVAILABLE`, `rolled_back=True`, 0 bocor password/traceback).

---

## 4. Sisi Gelap & Biaya Laten (*Trade-Off Disclosure*)
* **Koordinasi Migrasi Neon (`0002_add_agent_runs`):** Meski aditif murni (0 ubah 9 tabel lama), setelah PR `#20` ter-merge kamu perlu menjalankan `alembic upgrade head` sekali di database Neon bersama agar tabel `agent_runs` aktif di lokal dan hosting.
* **Sinkronisasi Mirror RAM vs DB (`Isu 4 Opsi 1`):** Menyimpan mirror ringan `_AGENT_RUNS` demi 0 regresi pada 3 suite tes lama berarti kita wajib selalu meneruskan `db` / `session_factory` di seluruh rute FastAPI, dan membuktikannya lewat tes yang secara eksplisit memanggil `agent.clear_agent_runs()` sebelum `POST /retry`.
* **Serialisasi `RunContext` ke JSONB:** Menambah helper *serialize/deserialize* `Decimal` <-> `str` presisi penuh di `agent.py`; jika suatu saat `RunContext` ditambah atribut baru, helper serialisasi wajib ikut diperbarui.

---

## 5. Daftar Perintah Verifikasi (`T2, L2`)
1. `ruff check backend/` (0 error, 0 warning)
2. `python -m compileall backend/app` (Exit Code 0)
3. `pytest backend/tests/test_hitl_resilience_api.py backend/tests/test_hitl_and_reset_api.py backend/tests/test_downstream_execution_api.py backend/tests/test_agent_sse.py backend/tests/test_tools_deterministic.py backend/tests/test_seed_idempotency.py backend/tests/test_demo_and_branches.py backend/tests/test_master_data_api.py backend/tests/test_health.py` (100% pass)
4. `python scripts/export_openapi.py` + validasi diff `docs/api/openapi.json`
5. Verifikasi migrasi `alembic upgrade head` pada Neon (atau branch uji) sebelum penutupan PR.
