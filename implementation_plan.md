# [TECH SPEC] [FEAT] Issue #26: E3-S1a Backend Pengaman Kuota Gemini Q1 Persisten, Cooldown 10 Detik, & Auto-Switch Mode Replay
- **Target GitHub Issue:** #26
- **Branch Terkait:** `feature/issue-26-backend-quota-replay-guard`
- **Traceability (`PRD.md`):** `[Covers: FR-13, RULE-03, RULE-02, RULE-12]`
- **Arsip Permanen:** `docs/specs/issue-26-feat-backend-quota-replay-guard.md`
- **Prasasti Epik Induk:** `docs/epics/e3-s1-quota-replay-guard.md` *(Fase 1 dari 2; Fase 2 `E3-S1b` Frontend UI berada di Backlog)*

---

## 1. Ringkasan Eksekutif & Konsensus `/design-review #26`
Tiket ini memigrasikan pengelolaan sesi demo dan pembatas kuota **`Q1`** dari kamus memori RAM (`_ACTIVE_SESSIONS`) ke 2 tabel PostgreSQL persisten (`demo_sessions` & `daily_quota_usage`) agar panggung demo publik **DerwiGo** tahan terhadap *container sleep/restart* Railway/Render, kebal terhadap *bypass* lewat `POST /api/demo/reset`, dan selalu beralih mulus ke **Mode Cadangan Replay** saat batas sesi (`5 run`) atau harian (`40 run` WIB) tercapai.

**4 Keputusan Terkunci dari `/design-review #26`:**
1. **Isu 1 (`Opsi 1` - 100% DB-Only):** Hapus total `_ACTIVE_SESSIONS` dari `backend/app/demo_session.py`; seluruh pembacaan/penulisan sesi dan kuota menggunakan PostgreSQL via `Depends(get_db)`, disertai perapian fixture tes eksisting agar bebas ketergantungan RAM.
2. **Isu 2 (`Opsi 1` - Helper Jam `_utc_now()` + `Settings`):** Kunci default produksi resmi `Q1` pada `Settings` (`backend/app/config.py`): `demo_session_runs_limit = 5`, `demo_daily_runs_limit = 40`, `demo_cooldown_seconds = 10`. Hitung sisa detik cooldown memakai `math.ceil` (`1..10`) dan kalender WIB portabel (`timezone(timedelta(hours=7))`, aman di Python 3.10 Windows & Linux tanpa `tzdata`). Override `demo_cooldown_seconds=0` hanya di objek `Settings(...)` lokal pada 2 suite tes lama beruntun (`test_hitl_resilience_api.py`, `test_agent_sse.py`).
3. **Isu 3 (`Opsi 1` - Single Atomic Unit-of-Work):** `acquire_agent_run_quota(db, session_token, commit=False)` berjalan di dalam 1 transaksi database yang sama dengan `create_agent_run` (dan `HitlQueue` + `AuditLog` pada `/reject`) memakai ORM standar portabel PostgreSQL/SQLite, ditutup 1x `db.commit()` dan `db.rollback()` penuh jika gagal (`0` *ghost quota burn*).
4. **Isu 4 (`Opsi 1` - `replay_reason` + Snapshot `quota_status`):** Tambah field aditif `replay_reason` pada `DemoStatusResponse`, `AgentRunStartResponse`, & `HitlRejectResponse`, serta snapshot opsional `quota_status: DemoStatusResponse | None = None` pada `AgentRunStartResponse` & `HitlRejectResponse` melalui 1 fungsi builder tunggal `build_demo_status(...)`. Lengkapi respons `429` dan `503` pada OpenAPI.

**Kepatuhan `PRD.md` & `Non-Goals`:**
- Selaras penuh dengan `FR-13`, `RULE-03`, `RULE-02`, dan `RULE-12`; tidak menambah fitur di luar *In-Scope* (tidak menyentuh UI `frontend/`, tidak menambah Redis/portal terpisah, tidak menyambungkan hook `trigger_agent` di `POST /api/sales-logs`).
- Klasifikasi Jalur QA: **Jalur 1 (Pure Backend - Zero UI Footprint)** -> Fokus Tier 1-3 (`ruff`, `pytest`, `compileall`, ekspor `docs/api/openapi.json`).

---

## 2. Skema Database & Migrasi Alembic `0003`
**Verifikasi Live PostgreSQL Neon (`🟢 Verified` via MCP `postgres:query`):**
Saat ini Neon memiliki 10 tabel operasional (`agent_runs`, `audit_logs`, `batches`, `branches`, `hitl_queue`, `ingredients`, `purchase_orders`, `sales_logs`, `suppliers`, `transfer_tickets`) pada revisi `alembic_version = "0002_add_agent_runs"`.

**2 Tabel Aditif Baru (`backend/migrations/versions/0003_add_demo_quota_tables.py`, `down_revision = "0002_add_agent_runs"`):**

1. **Tabel `demo_sessions` (`DemoSession`):**
   - `session_token`: `String(128)`, `primary_key=True` (format `demo-<uuid4>`)
   - `runs_used`: `Integer`, `nullable=False`, `server_default=text("0")`, `CheckConstraint("runs_used >= 0", name="ck_demo_sessions_runs_used_non_negative")`
   - `last_triggered_at`: `DateTime(timezone=True)`, `nullable=True` *(diperbarui hanya ketika pemicu evaluasi agen baru lolos validasi & cooldown)*
   - `created_at`: `DateTime(timezone=True)`, `nullable=False`, `server_default=func.now()`

2. **Tabel `daily_quota_usage` (`DailyQuotaUsage`):**
   - `quota_date_wib`: `Date`, `primary_key=True` *(tanggal kalender WIB `UTC+7`, mis. `2026-12-30`)*
   - `live_runs_used`: `Integer`, `nullable=False`, `server_default=text("0")`, `CheckConstraint("live_runs_used >= 0", name="ck_daily_quota_usage_live_runs_non_negative")`
   - `updated_at`: `DateTime(timezone=True)`, `nullable=False`, `server_default=func.now()`

**Aturan Isolasi Reset (`RULE-12` & `RULE-03`):**
- `DemoSession` dan `DailyQuotaUsage` **DILARANG** dimasukkan ke `RESET_DELETE_ORDER` di `backend/app/seed.py`. `POST /api/demo/reset` tetap hanya mereset 10 tabel simulasi sehingga sesi aktif dan hitungan kuota `Q1` tetap 100% utuh.

---

## 3. Kontrak API & Perubahan Skema Pydantic (Aditif / Non-Breaking)
- **Tipe Baru (`backend/app/schemas.py`):**
  - `ReplayReason = Literal["SESSION_LIMIT_REACHED", "DAILY_LIMIT_REACHED", "API_KEY_UNAVAILABLE"]`
- **Pembaruan Skema (100% Backward-Compatible):**
  - `DemoStatusResponse`: tambah `replay_reason: ReplayReason | None = None`
  - `AgentRunStartResponse`: tambah `replay_reason: ReplayReason | None = None` dan `quota_status: DemoStatusResponse | None = None`
  - `HitlRejectResponse`: tambah `replay_reason: ReplayReason | None = None` dan `quota_status: DemoStatusResponse | None = None`
- **Urutan Penentuan Mode Deterministik (`resolve_run_mode`):**
  1. `not settings.gemini_api_key.strip()` -> `("REPLAY_MODE", "API_KEY_UNAVAILABLE")`
  2. `daily_runs_used >= settings.demo_daily_runs_limit` (`40`) -> `("REPLAY_MODE", "DAILY_LIMIT_REACHED")`
  3. `session_runs_used >= settings.demo_session_runs_limit` (`5`) -> `("REPLAY_MODE", "SESSION_LIMIT_REACHED")`
  4. Selain itu -> `("LIVE_GEMINI", None)`
- **Kontrak Error Terstandardisasi:**
  - `429 Too Many Requests` (`code = "COOLDOWN_ACTIVE"`):
    ```json
    {
      "code": "COOLDOWN_ACTIVE",
      "message": "Mohon tunggu 7 detik lagi sebelum menjalankan evaluasi agen berikutnya.",
      "detail": {
        "retry_after_seconds": 7,
        "cooldown_seconds": 10
      }
    }
    ```
  - `503 Service Unavailable` (`code = "DATABASE_UNAVAILABLE"`): ter-sanitasi pada `/api/demo/activate`, `/api/demo/status`, `require_demo_session`, serta seluruh pemicu agen tanpa membocorkan kredensial DB/Gemini.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### A. Berkas Baru (2 File)
1. `backend/migrations/versions/0003_add_demo_quota_tables.py` (migrasi Alembic aditif 2 tabel kuota)
2. `backend/tests/test_quota_and_replay_api.py` (suite `pytest` 4 Invariant `Q1` + WIB rollover + Reset preservation)

### B. Berkas Produksi Dimodifikasi (9 File)
1. `backend/app/models.py` (tambah ORM `DemoSession` & `DailyQuotaUsage`)
2. `backend/app/config.py` (tambah default `demo_session_runs_limit=5`, `demo_daily_runs_limit=40`, `demo_cooldown_seconds=10`)
3. `backend/app/schemas.py` (tambah `ReplayReason`, field opsional `replay_reason` & `quota_status`)
4. `backend/app/demo_session.py` (implementasi penuh DB-only store, helper WIB, cooldown `math.ceil`, penjaga kuota atomik `acquire_agent_run_quota`, dan `build_demo_status`)
5. `backend/app/dependencies.py` (`require_demo_session` memverifikasi token di `demo_sessions` lewat `Depends(get_db)` + guard `SQLAlchemyError -> db.rollback() + 503`)
6. `backend/app/main.py` (sambungkan `Depends(get_db)` & `503` pada `/api/demo/activate` & `/api/demo/status`; sambungkan `acquire_agent_run_quota(..., commit=False)` + `429` pada `POST /api/agent/what-if` setelah cek target branch/ingredient)
7. `backend/app/services/hitl_service.py` (sambungkan `acquire_agent_run_quota(..., commit=False)` pada `replan_stale_hitl_draft` setelah validasi draf stale, dan pada `_reject_and_schedule_replan` sebelum `UPDATE hitl_queue` sehingga penolakan ke-3 & error validasi bebas kuota/cooldown)
8. `backend/app/routers/hitl.py` (deklarasikan respons `429: {"model": ErrorResponse}` pada `/replan` & `/reject`)
9. `docs/api/openapi.json` (ekspor ulang otomatis via `python scripts/export_openapi.py`)

### C. Berkas Tes Eksisting Dimodifikasi (6 File - Khusus Penyesuaian Fixture DB-Only & Cooldown)
1. `backend/tests/conftest.py`:
   - Tambah `def rollback(self) -> None: return None` pada `FailingSessionStub`.
   - Ubah fixture `demo_headers(isolated_db_session)` agar memanggil `activate_demo_session(isolated_db_session)` sehingga token nyata tercatat di DB uji.
   - Tambah `DemoSession` & `DailyQuotaUsage` pada pembersihan setup awal `isolated_db_session` (khusus isolasi tes, bukan di `seed.py`).
2. `backend/tests/test_demo_and_branches.py`:
   - Arahkan `test_demo_activate_and_status_lifecycle` dan `test_endpoints_align_with_openapi_baseline_schemas` ke DB uji terisolasi (`api_client` / `seeded_session_factory`) alih-alih tanpa DB override atau `_BranchSessionStub` yang tidak memiliki `add()`/`commit()`, serta tambal `"backend.app.demo_session.get_settings"` dengan `Settings(gemini_api_key="test-key")` di `test_demo_activate_and_status_lifecycle` (baris 149) agar asersi `replay_mode is False` konsisten di lokal maupun CI saat `GEMINI_API_KEY` kosong.
3. `backend/tests/test_hitl_and_reset_api.py`:
   - Ganti mutasi `demo_session._ACTIVE_SESSIONS[token] = 3` (baris 533) menjadi pembaruan kolom `DemoSession.runs_used = 3` + `DailyQuotaUsage` di `isolated_db_session`, serta tambahkan `app.dependency_overrides[require_demo_session]` pada tes unit `FailingRollbackSessionStub` agar tetap menguji `rollback()` di lapisan service.
4. `backend/tests/test_downstream_execution_api.py`:
   - Tambahkan `app.dependency_overrides[require_demo_session]` pada tes unit `FailingRollbackSessionStub` (baris 730) agar tetap menguji `rollback()` pada webhook service.
5. `backend/tests/test_hitl_resilience_api.py`:
   - Arahkan helper `_set_replay_settings` (baris 71-85) ke `"backend.app.demo_session.get_settings"` dengan `demo_cooldown_seconds=0` (dan hapus tambalan usang `"backend.app.services.hitl_service.get_settings"` yang tidak lagi diimpor `hitl_service.py`), tambahkan `demo_cooldown_seconds=0` pada `demo_session.get_settings` di `test_retry_resumes_from_db_checkpoint_after_in_memory_cache_cleared` (baris 736-760) agar `/reject` tepat setelah `what-if` tidak terkena `429`, dan perbaiki tes 503 (baris 943) agar memakai `app.dependency_overrides[require_demo_session]` alih-alih memanggil `/api/demo/activate` tanpa override DB.
6. `backend/tests/test_agent_sse.py`:
   - Arahkan ketujuh tambalan `get_settings` (baris `215, 269, 305, 351, 399, 483, 524`) ke `"backend.app.demo_session.get_settings"` (serta setel `demo_cooldown_seconds=0` pada baris `524` untuk 2 panggilan `what-if` berurutan di `test_sse_stream_disconnect_and_missing_master_data_do_not_stick_running`).

### D. Berkas Dilarang Disentuh
- Seluruh `frontend/` (Fase 2 `E3-S1b`).
- `backend/app/seed.py` (`RESET_DELETE_ORDER` tidak boleh menghapus `DemoSession` / `DailyQuotaUsage`).

---

## 5. Urutan Implementasi *Bottom-Up* (Profil `academic` - Linear & Konkret)

### Tahap 1: Lapisan Model & Migrasi Database
1. Tambahkan `Date` ke import SQLAlchemy di `backend/app/models.py`, lalu definisikan kelas ORM `DemoSession` dan `DailyQuotaUsage` dengan `CheckConstraint >= 0`.
2. Buat `backend/migrations/versions/0003_add_demo_quota_tables.py` (`revision = "0003_add_demo_quota_tables"`, `down_revision = "0002_add_agent_runs"`) dengan fungsi `upgrade()` dan `downgrade()` yang bersih.

### Tahap 2: Lapisan Konfigurasi & Skema Pydantic
1. Di `backend/app/config.py`, tambahkan 3 field pada `Settings`:
   - `demo_session_runs_limit: int = 5`
   - `demo_daily_runs_limit: int = 40`
   - `demo_cooldown_seconds: int = 10`
2. Di `backend/app/schemas.py`, tambahkan `ReplayReason` dan field opsional `replay_reason` / `quota_status` pada `DemoStatusResponse`, `AgentRunStartResponse`, dan `HitlRejectResponse`.

### Tahap 3: Lapisan Logika Penjaga Kuota (`backend/app/demo_session.py`)
Tulis fungsi datar dan mudah dibaca (tanpa class abstrak atau Repository berlapis):
1. **Helper Token, Waktu, & Status:**
   - `_normalize_session_token(raw: str | None) -> str` (trim spasi tepi seragam untuk `is_demo_session_active`, `get_demo_status`, `acquire_agent_run_quota`, `require_demo_session`, dan `post_agent_what_if`).
   - `WIB_TZ = timezone(timedelta(hours=7))`
   - `_utc_now() -> datetime` & `_ensure_utc(dt: datetime) -> datetime`
   - `get_today_wib(now: datetime | None = None) -> date`
   - `compute_cooldown_remaining_seconds(last_triggered_at: datetime | None, now: datetime, cooldown_seconds: int) -> int` (mengembalikan `0` jika `cooldown_seconds <= 0` atau belum pernah dipicu; menghitung `elapsed = max(0.0, (now - _ensure_utc(last_triggered_at)).total_seconds())`, jika `remaining <= 0` kembalikan `0`, selain itu `max(1, math.ceil(remaining))`).
   - `resolve_run_mode(session_runs_used: int, daily_runs_used: int, settings: Settings) -> tuple[AgentRunMode, ReplayReason | None]`
   - `build_demo_status(*, session_active: bool, session_runs_used: int, daily_runs_used: int, cooldown_remaining_seconds: int, settings: Settings) -> DemoStatusResponse`
2. **Operasi DB Persisten:**
   - `is_demo_session_active(db: Session, session_token: str | None) -> bool`: helper ringan bersama untuk `require_demo_session` dan `post_agent_what_if`; menormalisasi token via `_normalize_session_token` lalu melakukan 1 lookup PK `db.get(DemoSession, token)` tanpa merakit objek `DemoStatusResponse` sia-sia (bungkus `SQLAlchemyError` -> `db.rollback()` + `ApiError(503, "DATABASE_UNAVAILABLE", ...)`).
   - `activate_demo_session(db: Session, *, now: datetime | None = None) -> DemoActivateResponse`: buat baris `DemoSession(session_token=f"demo-{uuid.uuid4()}", runs_used=0, last_triggered_at=None)`, baca `daily_runs_used` hari WIB ini, `db.commit()`, dan kembalikan `DemoActivateResponse`. Bungkus `SQLAlchemyError` -> `db.rollback()` + `ApiError(503, "DATABASE_UNAVAILABLE", ...)`.
   - `get_demo_status(session_token: str | None, db: Session, *, now: datetime | None = None) -> DemoStatusResponse`: normalisasi token via `_normalize_session_token`, selalu baca `daily_runs_used` hari WIB ini dari `daily_quota_usage`; jika token non-kosong ditemukan di `demo_sessions`, isi `session_active=True`, `runs_used`, dan `cooldown_remaining_seconds`; jika tidak, `session_active=False` namun tetap melaporkan `daily_runs_used`, `replay_mode`, dan `replay_reason` global. Bungkus `SQLAlchemyError` -> `db.rollback()` + `ApiError(503, ...)`.
   - `QuotaDecision` (`@dataclass(frozen=True)`): `mode: AgentRunMode`, `replay_reason: ReplayReason | None`, `quota_status: DemoStatusResponse`.
   - `_get_or_create_daily_quota(db: Session, quota_date_wib: date, now: datetime) -> DailyQuotaUsage`: cek `db.get(DailyQuotaUsage, quota_date_wib)`; jika belum ada, buat dalam `with db.begin_nested():` dengan fallback `IntegrityError` re-read agar aman pada pergantian hari.
   - `acquire_agent_run_quota(db: Session, session_token: str, *, now: datetime | None = None, commit: bool = False) -> QuotaDecision`:
     1. Normalisasi token via `_normalize_session_token` lalu ambil `DemoSession` dari DB (`db.get`); bila tidak ada -> `ApiError(401, "DEMO_SESSION_REQUIRED", ...)`.
     2. Hitung `cooldown_remaining`; bila `> 0` -> `ApiError(429, "COOLDOWN_ACTIVE", message=f"Mohon tunggu {cooldown_remaining} detik lagi sebelum menjalankan evaluasi agen berikutnya.", detail={"retry_after_seconds": cooldown_remaining, "cooldown_seconds": settings.demo_cooldown_seconds})`.
     3. Baca baris harian saat ini `daily = db.get(DailyQuotaUsage, today_wib)` (`daily_used = daily.live_runs_used if daily is not None else 0`) **tanpa** menulis baris baru dulu.
     4. Panggil `resolve_run_mode(session.runs_used, daily_used, settings)`.
     5. Setel `session.last_triggered_at = current_now`.
     6. Jika `mode == "LIVE_GEMINI"`: bila `daily is None`, panggil `_get_or_create_daily_quota(db, today_wib, current_now)`; lalu `session.runs_used += 1`, `daily.live_runs_used += 1`, `daily.updated_at = current_now`, `daily_used = daily.live_runs_used`. *(Pada `REPLAY_MODE`, nol insert/update ke `daily_quota_usage`.)*
     7. `db.flush()` (dan `db.commit()` hanya jika `commit=True`).
     8. Kembalikan `QuotaDecision` dengan `quota_status` hasil `build_demo_status(...)` pasca-mutasi, menghitung `cooldown_remaining_seconds` secara konsisten lewat `compute_cooldown_remaining_seconds(session.last_triggered_at, current_now, settings.demo_cooldown_seconds)`.
   - `clear_demo_sessions(db: Session | None = None) -> None`: jika `db is not None`, hapus baris `DemoSession` & `DailyQuotaUsage` (khusus utilitas tes); jika `db is None`, no-op aman untuk kompatibilitas fixture lama.

### Tahap 4: Lapisan Dependency & Integrasi 3 Titik Pemicu
1. `backend/app/dependencies.py`:
   - `require_demo_session(db: Annotated[Session, Depends(get_db)], x_demo_session: Annotated[str | None, Header(alias="X-Demo-Session")] = None) -> str`:
     - Normalisasi token via `_normalize_session_token(x_demo_session)`; jika kosong atau `not is_demo_session_active(db, token)` -> `ApiError(401, "DEMO_SESSION_REQUIRED", ...)`. (Kegagalan DB sudah ditangani ter-sanitasi `db.rollback()` + `503` oleh `is_demo_session_active`.)
2. `backend/app/main.py`:
   - `/api/demo/activate` & `/api/demo/status`: suntikkan `db: Annotated[Session, Depends(get_db)]`, deklarasikan `responses={503: {"model": ErrorResponse}}`.
   - `POST /api/agent/what-if`: deklarasikan `429: {"model": ErrorResponse}`; normalisasi `token = _normalize_session_token(x_demo_session)` dan verifikasi via `is_demo_session_active(db, token)` (`401 UNAUTHORIZED_DEMO` jika tidak aktif), validasi `Branch` & `Ingredient` (`404`), lalu dalam blok `try` panggil `quota_decision = acquire_agent_run_quota(db=db, session_token=token, commit=False)` diikuti `create_agent_run(..., session_token=token, mode=quota_decision.mode, db=db, commit=True)` (1 transaksi atomik; tangkap `ApiError` untuk `db.rollback(); raise` agar `429` dirender oleh global handler, dan `SQLAlchemyError` -> `db.rollback()` + `503`). Kembalikan `AgentRunStartResponse` dengan `replay_reason` & `quota_status`.
   - `POST /api/agent/runs/{run_id}/retry`: tidak berubah logika kuota -> tetap 100% gratis & bebas cooldown!
3. `backend/app/services/hitl_service.py` & `backend/app/routers/hitl.py`:
   - Hapus import usang `get_settings` dan penentuan `mode` manual di `_build_replan_context` (kembalikan `(replan_request, inherited_constraints)` saja; mode tunggal berasal dari `acquire_agent_run_quota`). Perbarui pula komentar usang `_ACTIVE_SESSIONS` pada `execute_demo_reset` (baris 1351) agar merujuk ke tabel `demo_sessions` & `daily_quota_usage`.
   - Di `replan_stale_hitl_draft`: setelah validasi `draft is not None` & `draft.status == "STALE_REPLAN_REQUIRED"`, panggil `quota_decision = acquire_agent_run_quota(db=db, session_token=session_token, commit=False)` lalu `create_agent_run(..., mode=quota_decision.mode, db=db, commit=True)` dan kembalikan `AgentRunStartResponse` lengkap (`replay_reason`, `quota_status`).
   - Di `_reject_and_schedule_replan`: panggil `quota_decision = acquire_agent_run_quota(db=db, session_token=session_token, commit=False)` **sebelum** `UPDATE hitl_queue`, lanjutkan `UPDATE`, `create_agent_run(..., commit=False)`, `AuditLog`, dan 1x `db.commit()`, lalu kembalikan `HitlRejectResponse` lengkap (`replay_reason`, `quota_status`).
   - Di `_reject_at_replan_limit` (penolakan ke-3, baris 1218): tidak menyentuh `acquire_agent_run_quota` sama sekali (`replay_reason=None`, `quota_status=None`).
   - Di `backend/app/routers/hitl.py`: tambahkan `429: {"model": ErrorResponse}` pada dekorator `/replan` dan `/reject`.

### Tahap 5: Lapisan Tes Backend (`pytest` - Red Phase `/tdd` lalu Green `/execute`)
1. Perbarui 6 berkas tes eksisting sesuai daftar *Blast Radius* Seksi 4C.
2. Buat `backend/tests/test_quota_and_replay_api.py` dengan **10 kasus uji terukur (`T2`)**:
   - **Tes 1 (Persistensi DB & Status Publik):** `GET /api/demo/status` tanpa header membaca `daily_runs_used` WIB aktual; aktivasi menulis baris nyata ke `demo_sessions`; sesi tetap valid meski modul di-reload (tanpa RAM state).
   - **Tes 2 (Batas 5 Run/Sesi -> Auto-Replay `SESSION_LIMIT_REACHED`):** Jalankan 5 run `LIVE_GEMINI` (dengan jam uji melompat `+11s` antar run) -> `session_runs_used=5`, `daily_runs_used=5`, `replay_mode=True`, `replay_reason="SESSION_LIMIT_REACHED"`; run ke-6 sukses `202` dalam `REPLAY_MODE` (`0` panggilan Gemini, `session_runs_used` tetap `5`, `daily_runs_used` tetap `5`).
   - **Tes 3 (Batas 40 Run/Hari WIB -> Auto-Replay `DAILY_LIMIT_REACHED`):** Isi `daily_quota_usage` hari WIB ini ke `39`, jalankan run ke-40 (`LIVE_GEMINI`, counter menjadi `40`), lalu sesi baru yang belum pernah run (`0/5`) memicu run ke-41 -> otomatis `REPLAY_MODE` dengan `replay_reason="DAILY_LIMIT_REACHED"` dan `GET /api/demo/status` publik ikut menampilkan `replay_mode=True` & `replay_reason="DAILY_LIMIT_REACHED"`.
   - **Tes 4 (Pergantian Hari 00:00 WIB `UTC+7`):** Pada `2026-12-30 23:59:55 WIB` (`16:59:55 UTC`) kuota harian `40/40` -> `REPLAY_MODE`; saat jam uji maju ke `2026-12-31 00:00:05 WIB` (`17:00:05 UTC`), `GET /api/demo/status` otomatis melaporkan `daily_runs_used=0`, `replay_mode=False`, dan pemicu baru kembali berjalan `LIVE_GEMINI`.
   - **Tes 5 (Prioritas `API_KEY_UNAVAILABLE`):** Saat `GEMINI_API_KEY=""`, pemicu berjalan `REPLAY_MODE` dengan `replay_reason="API_KEY_UNAVAILABLE"` tanpa memotong `session_runs_used` maupun `daily_runs_used`, tetapi tetap menyetel `last_triggered_at` untuk cooldown.
   - **Tes 6 (Cooldown 10 Detik Seragam di Live & Replay + Pembulatan `ceil`):** Klik ke-2 di `T+3.2s` ditolak `429 COOLDOWN_ACTIVE` (`retry_after_seconds=7`); di `T+9.6s` ditolak `429` (`retry_after_seconds=1`, bukan `0`); di `T+10.0s` lolos `202`; perilaku `429` identik berlaku saat sudah di `REPLAY_MODE`, dan juga berlaku pada `/replan` serta `/reject` ke-1/ke-2 (tanpa mengubah status draf `PENDING_APPROVAL` saat `/reject` kena `429`).
   - **Tes 7 (Bebas Error-Burn & Penolakan ke-3 Bebas Kuota/Cooldown):** Error `401`, `404` (`BRANCH_NOT_FOUND`), `422` (payload invalid), `409` (`/replan` non-stale), serta penolakan ke-3 (`reject_count == 2 -> 3`, mode penyesuaian manual) tidak memotong kuota dan tidak memicu atau terblokir oleh cooldown 10 detik.
   - **Tes 8 (Retry Pemulihan Gratis):** Run `FAILED` pada `POST /api/agent/runs/{run_id}/retry` tetap sukses `202` di tengah cooldown `T+1s` sekalipun sesi sudah `5/5` dan harian `40/40`, dengan `0` penambahan counter.
   - **Tes 9 (Ketahanan `POST /api/demo/reset` & Atomisitas Rollback):** Pasca-`POST /api/demo/reset`, 10 tabel simulasi kembali ke baseline sementara `demo_sessions` (`session_active=True`, `runs_used`, `last_triggered_at`) dan `daily_quota_usage` (`live_runs_used`) 100% utuh. Jika `create_agent_run` gagal (`SQLAlchemyError`), rollback membatalkan kenaikan kuota (`0` *ghost quota burn*).
   - **Tes 10 (Sanitasi 503 & Kontrak OpenAPI):** Kegagalan DB pada `/api/demo/activate`, `/api/demo/status`, dan `require_demo_session` mengembalikan `503 DATABASE_UNAVAILABLE` tanpa kebocoran kredensial, serta `docs/api/openapi.json` memuat `replay_reason`, `quota_status`, `429`, dan `503`.

### Tahap 6: Migrasi Neon, Ekspor OpenAPI, & Quality Gates
1. Jalankan `alembic upgrade head` pada PostgreSQL Neon (dan verifikasi 12 tabel + revisi `0003_add_demo_quota_tables` via MCP PostgreSQL).
2. Ekspor ulang kontrak: `python scripts/export_openapi.py`.
3. Jalankan Tier 1-3 penuh: `ruff check backend`, `pytest backend/tests`, `python -m compileall backend/app`.

---

## 6. Sisi Gelap & Biaya Laten (*Trade-Off Disclosure*)
- **Latensi Query Tambahan:** Setiap request mutasi terautentikasi menambah 1 lookup primary-key sangat ringan ke tabel `demo_sessions` (`O(1)` via PK index), dan setiap pemicu agen menambah 1 lookup PK ke `daily_quota_usage`. Beban ini sangat kecil (< 2 ms) dan jauh lebih aman dibanding menyimpan sesi di RAM container PaaS.
- **Ketergantungan Migrasi Deploy:** Saat deploy ke Railway/Render, `alembic upgrade head` wajib dijalankan pada database Neon sebelum versi kode baru menerima trafik agar tabel `demo_sessions` & `daily_quota_usage` sudah tersedia.
- **Beban Pemeliharaan Tes:** Penyesuaian 6 file tes eksisting di Tahap 5 adalah biaya satu kali agar seluruh suite tes jujur terhadap arsitektur DB-only tanpa menyisakan *dead memory mirror* di kode produksi.
