# [TECH SPEC] [FEAT] Issue #8: E1-S3 Mesin 5 Tool Deterministik, Gemini Tool Calling, & Streaming SSE
- **Target GitHub Issue:** #8
- **Branch Terkait:** `feature/issue-8-ai-5-tools-sse`
- **Traceability (`PRD.md`):** `[Covers: FR-05, FR-06, RULE-04, RULE-05, RULE-06]`
- **Arsip Permanen:** `docs/specs/issue-08-feat-ai-5-tools-sse.md`
- **Status Pedagogy Review (CS50 3-Sumbu):** 🟢 SIAP LANJUT *(seluruh 5 temuan review telah dirapikan)*

---

## 1. Tujuan & Pijakan Fakta Repositori
Membangun otak operasional backend **DerwiGo** berupa **5 fungsi kalkulasi stok & pengadaan deterministik** (`backend/app/tools.py`), **orkestrator `google-genai` *Tool Calling* + streaming SSE** (`backend/app/agent.py`), serta 3 endpoint FastAPI (`GET /api/suppliers`, `POST /api/agent/what-if`, `GET /api/agent/runs/{run_id}/stream`) yang berhenti wajib pada status `PENDING_APPROVAL` di tabel `hitl_queue` tanpa menyentuh `batches`, `transfer_tickets`, maupun `purchase_orders` (`RULE-06`).

- **Fakta Audit Fisik (🟢 Verified):**
  - **Live PostgreSQL Neon (via MCP `postgres`) & ORM:** [`backend/app/models.py`](../../backend/app/models.py) mengonfirmasi 9 tabel inti aktif (`branches: 3`, `ingredients: 6`, `suppliers: 3`, `batches: 9`, `sales_logs: 5`, `hitl_queue: 0`). Kolom `hitl_queue` menyimpan tepat 1 `source_branch_id` dan 1 `locked_batch_id` (nullable FK), serta index `ix_batches_fefo` sudah terpasang pada `(branch_id, ingredient_id, expires_at)`.
  - **Seeder Baseline:** [`backend/app/seed.py`](../../backend/app/seed.py) mengisi 3 pemasok *cross-ingredient* (`SUP-PRIMARY` MOQ 10 / 1.00×, `SUP-BACKUP` MOQ 5 / 1.18×, `SUP-EMERGENCY` MOQ 0 / 1.35×) dengan `unit_price_idr = 0.00`; `CBG-A` defisit Salmon (`3.00 kg` vs *safety stock* `5.00 kg`, `sales_logs` `8.00 kg`), `CBG-B` surplus Salmon (`14.00 kg`, kedaluwarsa ~30 jam, `sales_logs` `1.50 kg`); dan 4 bahan lain (`BHM-SUSU`, `BHM-TOMAT`, `BHM-SELADA`, `BHM-SAPI`) belum memiliki baris `sales_logs`.
  - **Lingkungan Python & Pola Eksisting:** `backend/.venv` memakai **Python 3.10.6** (wajib `datetime.now(timezone.utc)`, bukan `datetime.UTC`). [`backend/requirements.txt`](../../backend/requirements.txt) belum memasang `google-genai`; [`backend/app/config.py`](../../backend/app/config.py) belum membaca `GEMINI_API_KEY`; [`backend/app/database.py`](../../backend/app/database.py) sudah menyediakan `get_session_factory()`; [`backend/app/demo_session.py`](../../backend/app/demo_session.py) memakai *in-memory store* (`_ACTIVE_SESSIONS`) + `get_demo_status()`.
  - **Kontrak OpenAPI:** [`docs/api/openapi.json`](../api/openapi.json) sudah mengunci `Supplier`, `WhatIfRequest`, `AgentRunStartResponse` (`mode`: `LIVE_GEMINI | REPLAY_MODE`), `AgentTraceEvent`, dan `AgentToolName`.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/design-review #8`)
1. **Manual Multi-Turn Tool Calling + Server-Side `RunContext` (`1A`):** Memakai `google-genai` dengan `automatic_function_calling` dimatikan agar setiap langkah terpancar *real-time* via SSE, dijalankan dalam 1 loop datar 5 langkah (**maksimal 5 *round-trip*** ke Gemini; teks `reasoning_summary` disertakan langsung saat Gemini memanggil tool ke-5 `stage_operational_drafts`). Deklarasi parameter tool Gemini **tidak** menerima argumen angka bebas—seluruh angka `Decimal` mengalir lewat memori Python `RunContext` sehingga 0% halusinasi angka (`RULE-04`, `RULE-05`).
2. ***Lazy Execution on Stream Connect* + *Short-Lived DB Session* (`2A`):** `POST /api/agent/what-if` memvalidasi `X-Demo-Session` dan eksistensi cabang/bahan lalu langsung return `202 Accepted`. Generator SSE pada `GET /api/agent/runs/{run_id}/stream` menjalankan 5 tool secara linear, menyimpan riwayat event di `run.events` (memutar ulang buffer bila dibuka ulang pada run `INTERRUPTED_HITL` atau `FAILED`, serta menolak `409` bila masih `RUNNING`), dan membuka sesi SQLAlchemy singkat per langkah via `Depends(get_session_factory)` lalu menutupnya sebelum memanggil Gemini (mencegah *Neon idle SSL drop*).
3. **Formula Deterministik 5 Tool + *In-Memory Scenario Overlay* (`3A`):**
   - `burn_rate` memakai jendela tetap `SALES_LOOKBACK_HOURS = 24` dengan fallback deterministik `safety_stock_qty / 24` bila 0 log (`burn_rate_source` dicatat jujur di `tool_output`) dan pembulatan eksplisit 2 desimal (`ROUND_HALF_UP`) pada seluruh hasil `Decimal`.
   - Transfer internal mengunci **1 batch FEFO terbaik** sesuai skema `hitl_queue` yang memenuhi sisa umur simpan `> 14 jam`, stok donor pasca-transfer `> safety_stock_qty + kebutuhan 24j donor`, dan `saved_waste_value_idr > transfer_cost_base_idr`.
   - Empat preset `WhatIfRequest` menggunakan *read-only overlay* di memori tanpa pernah memutasi tabel operasional (`DEMAND_SPIKE_DELAY`: `CBG-A` + `BHM-SALMON` + `2.0×` + `SUP-PRIMARY` *delayed*; `EXPIRY_SURPLUS_RESCUE`: `CBG-A` + `BHM-SALMON` + `1.0×`; `MOQ_WASTE_TRAP`: `CBG-A` + `BHM-SALMON` + `1.0×` + `SUP-EMERGENCY` *unavailable* agar memicu `WASTE_RISK_WARNING`; `CUSTOM`: mewajibkan `target_branch_id` & `target_ingredient_id` non-kosong (`422` bila kosong) tanpa *overlay*).
4. ***In-Memory `RunRecord` Registry*, Pemetaan Fallback ke `REPLAY_MODE`, & Stream `EventSource`-Native (`4A`):**
   - State *checkpoint* (`checkpoint_step: 0..5`, `RunContext`, `events`, `status`) disimpan di *in-memory registry* via helper (`create_agent_run`, `get_agent_run`, `clear_agent_runs`), selaras `demo_session.py` (dengan syarat *deployment* `--workers 1`).
   - Jika `GEMINI_API_KEY` kosong → berjalan sebagai `mode = "REPLAY_MODE"` (`replay_mode = True`) dengan label jujur di `summary` sambil tetap menjalankan 5 tool Python nyata hingga `hitl_queue`.
   - Jika `GEMINI_API_KEY` terisi lalu terjadi error/timeout jaringan → berhenti di `status = "FAILED"`, simpan `checkpoint_step` untuk kesiapan `Retry` (`E2-S1`), dan gunakan pesan error manusiawi tersanitasi (dilarang membocorkan `str(exc)` mentah atau `GEMINI_API_KEY`).
   - `GET /api/agent/runs/{run_id}/stream` menerima `run_id: str` sebagai *capability token* (`404` bila format bukan UUID valid maupun tidak ada di registry) agar langsung kompatibel dengan `new EventSource()` di `E1-S4`.
5. **Kontrak `GET /api/suppliers` Aditif & Perlindungan OpenAPI (`5A`):** `SupplierResponse` mengembalikan seluruh 8 field wajib `Supplier` di `openapi.json` **plus** field aditif `price_multiplier: float` (*backward-compatible*), serta mendukung query opsional `?ingredient_id=...` untuk menghitung `unit_price_idr` efektif lewat helper yang sama dengan Tool 3. Validasi kontrak memakai `python scripts/export_openapi.py --validate` tanpa menimpa baseline Epik 2–3.

---

## 3. Sisi Gelap & Biaya Laten (*Trade-Off* Dependensi & Kompromi)
- **Dependensi `google-genai`:** Menambah paket SDK resmi Google beserta dependensi HTTP (`httpx`/validasi internal), dan pada *live mode* 1 simulasi mengonsumsi **maksimal 5 HTTP *round-trip*** ke Gemini API (estimasi 6–12 detik; wajib *stub* di `pytest` dan mengandalkan *cooldown* `Q1` / `REPLAY_MODE` saat *Free Tier RPM* penuh).
- ***In-Memory `RunRecord` Registry*:** Mengharuskan server FastAPI di Railway/Render berjalan dengan **`--workers 1`** agar `POST /what-if` dan `GET /stream` berbagi memori proses yang sama; state `FAILED` tidak bertahan melewati restart container sebelum peningkatan opsional di `E2-S1`.
- ***Scenario Overlay* di Memori:** Status simulasi (*delayed*/*unavailable* pemasok) hanya berlaku di dalam *run* tersebut dan tidak mengubah tabel `/inventory`, sehingga setiap keterlambatan/ketidaktersediaan simulasi wajib disebutkan transparan di `tool_output` dan `summary` SSE.
- **Query Opsional `?ingredient_id` pada `GET /api/suppliers`:** Tanpa query, `unit_price_idr` menampilkan nilai mentah DB (`0.0` untuk pemasok *cross-ingredient*) disertai `price_multiplier`; dengan `?ingredient_id`, `unit_price_idr` berisi harga efektif terhitung—perbedaan ini didokumentasikan jelas di docstring & tes.

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi (4 Berkas)
- `backend/requirements.txt` — tambahkan `google-genai>=1.0.0,<2.0.0`.
- `backend/app/config.py` — tambahkan `gemini_api_key`, `gemini_model` (default `"gemini-2.5-flash"`), dan `gemini_timeout_seconds` (default `20.0`) ke `Settings`.
- `backend/app/schemas.py` — tambahkan `AgentToolName`, `WhatIfScenarioCode`, `AgentRunMode`, `AgentTraceStatus`, `SupplierTier`, `SupplierResponse`, `WhatIfRequest` (termasuk validasi wajib target pada `CUSTOM`), `AgentRunStartResponse`, dan `AgentTraceEvent`.
- `backend/app/main.py` — tambahkan `GET /api/suppliers`, `POST /api/agent/what-if`, dan `GET /api/agent/runs/{run_id}/stream` (langsung memakai `Depends(get_session_factory)` dari `database.py` tanpa modifikasi `database.py`).

### Berkas Baru yang Dibuat (4 Berkas)
- `backend/app/tools.py` — konstanta bisnis, *preset overlay* `SCENARIO_PRESETS`, `RunContext`, helper `round_decimal` & `calculate_effective_unit_price`, dan 5 fungsi deterministik murni (`audit_inventory_and_pos`, `evaluate_internal_transfer`, `compare_supplier_catalog`, `calculate_shelf_life_procurement`, `stage_operational_drafts`).
- `backend/app/agent.py` — `RunRecord`, *in-memory registry* (`create_agent_run`, `get_agent_run`, `clear_agent_runs`), orkestrator manual multi-turn `google-genai` (loop datar 5 langkah + *deterministic guard*), *deterministic fallback* (`REPLAY_MODE`), sanitasi error `FAILED`, *replay guard* (`INTERRUPTED_HITL`/`FAILED`/`RUNNING`), dan generator SSE `data: {...}\n\n`.
- `backend/tests/test_tools_deterministic.py` — uji unit menyeluruh 5 tool deterministik (`FEFO`, gagal syarat biaya/safety/expiry, `burn_rate` 0–1 log + presisi `Decimal`, `RULE-05` `EMERGENCY` vs `WASTE_RISK_WARNING` vs `available_suppliers` kosong, staging `hitl_queue` tanpa mutasi tabel lain).
- `backend/tests/test_agent_sse.py` — uji endpoint (`GET /api/suppliers`, `POST /api/agent/what-if` `401`/`422`/`404`/`503`/`202`, `GET /stream` `404` non-UUID & asing, `409` saat `RUNNING`, `200 text/event-stream`), stub multi-turn `google-genai`, simulasi error jaringan `FAILED` tanpa kebocoran `GEMINI_API_KEY` + *replay buffer* pasca-`FAILED`/`INTERRUPTED_HITL`, serta *contract sanity* terhadap `docs/api/openapi.json`.

### Scope OUT (Dilarang Disentuh pada Issue #8)
- Seluruh berkas di `frontend/` (dijadwalkan di `E1-S4`).
- `backend/app/database.py` & `backend/app/models.py` (sudah lengkap, zero migrasi baru).
- Penimpaan penuh `docs/api/openapi.json` (hanya validasi `--validate`).
- Eksekusi HITL (`Approve`/`Edit`/`Reject`), *Pre-Flight Check*, `POST /api/agent/runs/{run_id}/retry`, mutasi `transfer_tickets`/`purchase_orders`, dan kuota harian DB `Q1` (dijadwalkan di `E1-S4`, `E2-S1`, `E2-S2`, `E3-S1`).

---

## 5. Rencana Implementasi *Bottom-Up*

> Analogi alur: kita siapkan **timbangan dan rumus dapur** dulu (`schemas` & `tools.py`), baru pasangkan **Chef Koordinator AI & jalur siaran langsung** (`agent.py`), sambungkan ke **loket API** (`main.py`), dan kunci semuanya dengan **pengujian otomatis** (`pytest`).

### Langkah 1 — Dependensi, Konfigurasi, & Skema Pydantic (`requirements.txt`, `config.py`, `schemas.py`)
1. Tambahkan `google-genai>=1.0.0,<2.0.0` di [`backend/requirements.txt`](../../backend/requirements.txt) dan pasang ke `backend/.venv`.
2. Di [`backend/app/config.py`](../../backend/app/config.py), tambahkan field `gemini_api_key: str = ""`, `gemini_model: str = "gemini-2.5-flash"`, dan `gemini_timeout_seconds: float = 20.0` pada `Settings`.
3. Di [`backend/app/schemas.py`](../../backend/app/schemas.py), tambahkan:
   - `SupplierResponse` (8 field wajib OpenAPI + `price_multiplier: float`).
   - `WhatIfRequest` (`demand_multiplier: float | None = Field(default=None, ge=1.0)` agar preset `1.0×` tidak tertimpa default `2.0` sekaligus tetap menolak angka `< 1` dengan `422`, plus `@model_validator(mode="after")` yang menolak `422` bila `scenario_code == "CUSTOM"` dengan `target_branch_id` atau `target_ingredient_id` kosong/`None`).
   - `AgentRunStartResponse` dan `AgentTraceEvent`.

### Langkah 2 — 5 Tool Deterministik Murni & Scenario Overlay (`backend/app/tools.py`)
1. Definisikan konstanta eksplisit di bagian atas modul:
   - `TRANSFER_TRAVEL_HOURS = 2`
   - `PROJECTION_WINDOW_HOURS = 24`
   - `CRITICAL_SHELF_LIFE_HOURS = 12`
   - `MIN_TRANSFER_SHELF_LIFE_HOURS = CRITICAL_SHELF_LIFE_HOURS + TRANSFER_TRAVEL_HOURS` (`14`)
   - `SALES_LOOKBACK_HOURS = 24`
   - `EXPIRING_SOON_THRESHOLD_HOURS = 36`
   - `TOOL_SEQUENCE` (urutan tetap 5 nama tool).
2. Definisikan helper `round_decimal(value: Decimal) -> Decimal` (`quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)`), dataclass datar `ScenarioOverlay` + `SCENARIO_PRESETS` (`DEMAND_SPIKE_DELAY`, `EXPIRY_SURPLUS_RESCUE`, `MOQ_WASTE_TRAP`, `CUSTOM`), `RunContext` (menyimpan seluruh angka `Decimal` antar-tool), serta helper `resolve_what_if_params(request)` dan `calculate_effective_unit_price(supplier, ingredient)`.
3. Implementasikan 5 fungsi linear yang masing-masing menerima `(session: Session, ctx: RunContext)` (dan `reasoning_summary: str` khusus pada langkah ke-5) serta mengembalikan dict JSON-serializable sebagai `tool_output`:
   - **`audit_inventory_and_pos`:** Set `ctx.snapshot_timestamp = datetime.now(timezone.utc)`. Muat `Branch` & `Ingredient` target, seluruh `Batch` bahan tersebut lintas cabang berurutan FEFO (`Batch.expires_at.asc()`), serta `SalesLog` dalam 24 jam terakhir. Hitung `base_24h_sales = sum(qty_used)` (fallback `safety_stock_qty` bila 0 log; catat `burn_rate_source`), `base_burn_rate = base_24h_sales / Decimal(SALES_LOOKBACK_HOURS)`, `effective_burn_rate = base_burn_rate * demand_multiplier`, `projected_24h = round_decimal(base_24h_sales * demand_multiplier)` *(menghindari galat desimal berulang `/ 24 * 24`)*, dan `net_deficit_qty = round_decimal(max(Decimal("0"), projected_24h + safety_stock - current_valid_stock))`. Catat juga `target_earliest_hours_to_expiry` untuk penentuan badge `EXPIRING_SOON`.
   - **`evaluate_internal_transfer`:** Bila `net_deficit_qty == 0`, kembalikan `transfer_feasible = False`. Jika ada defisit, iterasi kandidat batch cabang lain berurutan FEFO (`expires_at ASC`), cek 3 pagar `RULE-04`: (a) `hours_to_expiry > MIN_TRANSFER_SHELF_LIFE_HOURS` (`14`), (b) `donor_surplus = round_decimal(donor_valid_stock - safety_stock - donor_24h_sales) > 0`, (c) `saved_waste_value = round_decimal(transfer_qty * unit_cost) > donor_branch.transfer_cost_base_idr`. Kunci **1 batch FEFO pertama yang lolos** ke `ctx` beserta `locked_batch_hours_to_expiry`.
   - **`compare_supplier_catalog`:** Muat pemasok yang melayani bahan target (`ingredient_id == target` atau `None`), hitung `effective_unit_price` via helper bersama (`round_decimal`), tandai status `"available"` / `"delayed"` / `"unavailable"` sesuai `ctx.overlay`, dan simpan katalog terurut ke `ctx.supplier_offers`.
   - **`calculate_shelf_life_procurement`:** Hitung `remaining_deficit = round_decimal(max(Decimal("0"), net_deficit_qty - proposed_transfer_qty))` dan `max_consumable = round_decimal(effective_burn_rate * Decimal(default_shelf_life_hours))`. Saring hanya pemasok dengan `status == "available"` (mengecualikan `"delayed"` & `"unavailable"`).
     - Jika `remaining_deficit == 0`: set `proposed_supplier_id = None`, `proposed_po_qty = Decimal("0.00")`, `estimated_po_cost_idr = Decimal("0.00")`, `waste_risk_warning = False`.
     - Jika `remaining_deficit > 0` dan `available_suppliers` kosong: set aman `proposed_supplier_id = None`, `proposed_po_qty = Decimal("0.00")`, `estimated_po_cost_idr = Decimal("0.00")`, `waste_risk_warning = True` (tanpa crash `ValueError`).
     - Jika `remaining_deficit > 0` dan ada pemasok `"available"`, hitung target aman `capped_target = round_decimal(min(remaining_deficit, max_consumable))`:
       1. **Cabang 1 (Muat MOQ / Pemasok MOQ `0`):** Cari pemasok `"available"` dengan `moq_qty <= capped_target` (otomatis mencakup pemasok `moq_qty == 0` saat target di bawah MOQ reguler), pilih biaya total `effective_unit_price * capped_target` termurah (tie-break `lead_time_hours ASC`), set `proposed_po_qty = capped_target`, `waste_risk_warning = False`.
       2. **Cabang 2 (Terpaksa MOQ Berlebih — `RULE-05`):** Jika tidak ada pemasok memenuhi `moq_qty <= capped_target`, pilih pemasok `"available"` dengan `moq_qty` terkecil (tie-break `effective_unit_price ASC`), set `proposed_po_qty = round_decimal(supplier.moq_qty)`, dan aktifkan `waste_risk_warning = True`.
   - **`stage_operational_drafts`:** Susun list `badges`: selalu `"PENDING_APPROVAL"`, tambah `"EXPIRING_SOON"` bila `locked_batch_hours_to_expiry <= EXPIRING_SOON_THRESHOLD_HOURS` atau `target_earliest_hours_to_expiry <= EXPIRING_SOON_THRESHOLD_HOURS`, tambah `"WASTE_RISK_WARNING"` bila `ctx.waste_risk_warning`, tambah `"REPLAY_MODE"` bila `ctx.replay_mode`. Buat tepat 1 baris `HitlQueue` menggunakan seluruh angka terbulatkan dari `ctx`, `status = "PENDING_APPROVAL"`, `snapshot_timestamp = ctx.snapshot_timestamp`, `run_id = ctx.run_id` (`uuid.UUID`), dan `reasoning_summary`. Commit dan kembalikan `draft_id`. **Tidak pernah menyentuh `batches`, `transfer_tickets`, atau `purchase_orders`.**

### Langkah 3 — Orkestrator Gemini *Tool Calling* & Streaming SSE (`backend/app/agent.py`)
1. Buat `RunRecord` dataclass (`status: Literal["PENDING", "RUNNING", "FAILED", "INTERRUPTED_HITL"]`, `checkpoint_step: int`, `events: list[AgentTraceEvent]`, `context: RunContext`, `draft_id: uuid.UUID | None`, `error_message: str | None`) dan helper registry (`create_agent_run`, `get_agent_run`, `clear_agent_runs`).
2. Buat 5 `types.FunctionDeclaration` untuk `google-genai`: tool 1–4 hanya menerima `step_note: str` (opsional) dan tool 5 menerima `reasoning_summary: str`—menjamin secara struktural Gemini tidak dapat mengubah angka `RunContext`.
3. Implementasikan generator `stream_agent_run(run, session_factory, gemini_client=None)`:
   - **Replay Guard:** Jika `run.status in ("INTERRUPTED_HITL", "FAILED")` dan `run.events` sudah terisi, langsung `yield` ulang `f"data: {evt.model_dump_json()}\n\n"` dari buffer lalu tutup stream tanpa panggil Gemini/DB lagi.
   - Tandai `run.status = "RUNNING"` sebelum memulai eksekusi.
   - **Mode `REPLAY_MODE` (Fallback `GEMINI_API_KEY` kosong):** Jalankan loop datar `for step_idx, tool_name in enumerate(TOOL_SEQUENCE, start=1):` dengan `with session_factory() as db:`, pancarkan `RUNNING` lalu `REPLAYED` (langkah 1–4) dan `INTERRUPTED_HITL` (langkah 5) dengan `replay_mode=True` dan awalan ringkasan jujur `"[Mode Cadangan Deterministik]"`.
   - **Mode `LIVE_GEMINI` (`1A`):** Jalankan tepat 1 loop datar `for step_idx, expected_tool in enumerate(TOOL_SEQUENCE, start=1):` (terkunci **maksimal 5 *round-trip*** ke Gemini, `automatic_function_calling` dimatikan). Tiap iterasi meminta 1 giliran `generate_content(...)`; jika model memilih `expected_tool` maupun melenceng, server mengeksekusi `expected_tool` secara deterministik dalam `with session_factory() as db:` (ditutup sebelum panggilan Gemini berikutnya), memancarkan `RUNNING` → `COMPLETED` (atau `INTERRUPTED_HITL` di langkah 5), dan mengirimkan `function_response` hasil nyata ke riwayat percakapan untuk langkah selanjutnya.
   - **Penanganan Error / Timeout:** Tangkap exception pemanggilan Gemini di blok `try/except`, set `run.status = "FAILED"`, `run.checkpoint_step = step_idx - 1`, simpan pesan error manusiawi tersanitasi (tanpa `str(exc)` mentah), catat & `yield` event `FAILED`, lalu akhiri stream rapi.

### Langkah 4 — Routes FastAPI (`backend/app/main.py`)
1. `GET /api/suppliers` (`response_model=list[SupplierResponse]`): dukung query opsional `ingredient_id: str | None = None` (`404` bila bahan tidak ada), pakai `calculate_effective_unit_price()`, tangani `SQLAlchemyError` dengan `503 ErrorResponse`.
2. `POST /api/agent/what-if` (`status_code=202`, `response_model=AgentRunStartResponse`): validasi header `X-Demo-Session` via `get_demo_status()` (`401 UNAUTHORIZED_DEMO`), resolve preset/target, verifikasi eksistensi `Branch` & `Ingredient` di DB dalam `try/except SQLAlchemyError` (`503 ErrorResponse` bila DB gagal, `404` bila cabang/bahan tidak ada), buat `RunRecord`, kembalikan `202` dengan `stream_url = f"/api/agent/runs/{run.run_id}/stream"`.
3. `GET /api/agent/runs/{run_id}/stream`: terima `run_id: str` dan `session_factory = Depends(get_session_factory)`:
   - Cek `get_agent_run(run_id)` → jika `None` (baik UUID asing maupun format bukan UUID), kembalikan `404 ErrorResponse(code="AGENT_RUN_NOT_FOUND", ...)`.
   - Jika `run.status == "RUNNING"` → kembalikan `409 ErrorResponse(code="AGENT_RUN_IN_PROGRESS", ...)` agar tab ganda tidak memicu eksekusi paralel.
   - Kembalikan `StreamingResponse(stream_agent_run(run, session_factory=session_factory), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})`.

### Langkah 5 — Lapisan Tes Otomatis (`pytest`) & Verifikasi Kualitas
1. **`backend/tests/test_tools_deterministic.py`:**
   - Skenario FEFO berhasil (`CBG-B` → `CBG-A` Salmon, verifikasi `locked_batch_id == "BATCH-B-SLM-01"`, `proposed_transfer_qty == Decimal("7.50")`, `saved_waste_value > 25000`).
   - Skenario gagal masing-masing pagar `RULE-04`: (a) sisa umur simpan `<= 14 jam`, (b) stok donor pasca-transfer `<= safety_stock`, (c) `transfer_cost >= saved_waste_value`.
   - Skenario `burn_rate` dengan 0 log penjualan (fallback `safety_stock / 24`, bebas `ZeroDivisionError`), 1 log penjualan, dan presisi pembulatan `Decimal` (`8.00` tepat, bukan `7.99`).
   - Skenario `RULE-05`: `EXPIRY_SURPLUS_RESCUE` memilih `SUP-EMERGENCY` MOQ `0` (`waste_risk_warning == False`) vs `MOQ_WASTE_TRAP` memilih `SUP-BACKUP` MOQ `5` dengan `waste_risk_warning == True` + badge `"WASTE_RISK_WARNING"` vs `available_suppliers` kosong (tanpa crash `ValueError`, `waste_risk_warning == True`) vs `shelf_life_cap`.
   - Skenario `stage_operational_drafts`: memastikan tepat 1 baris baru di `hitl_queue` berstatus `"PENDING_APPROVAL"`, verifikasi badge `"EXPIRING_SOON"`, dan 0 perubahan pada `batches`, `transfer_tickets`, `purchase_orders`.
2. **`backend/tests/test_agent_sse.py`:**
   - `GET /api/suppliers` (polos menampilkan `price_multiplier`; dengan `?ingredient_id=BHM-SALMON` menghitung harga efektif; `?ingredient_id=INVALID` → `404`; DB error → `503` tanpa bocor kredensial).
   - `POST /api/agent/what-if`: tanpa `X-Demo-Session` → `401`; `demand_multiplier = 0.5` → `422`; `CUSTOM` tanpa `target_branch_id` → `422`; `target_branch_id = "NOPE"` → `404`; DB error → `503`; payload valid → `202` dengan `run_id` UUID & `stream_url`.
   - `GET /api/agent/runs/{run_id}/stream`: `run_id` bukan UUID & UUID asing → `404`; `run.status == "RUNNING"` → `409`; fallback tanpa `GEMINI_API_KEY` → `200 text/event-stream` berlabel `replay_mode=True` sampai `INTERRUPTED_HITL` + `draft_id`; pembukaan ulang stream pasca-`INTERRUPTED_HITL` maupun pasca-`FAILED` memutar ulang buffer tanpa duplikasi `hitl_queue`.
   - Stub `google-genai` multi-turn 5 langkah (`LIVE_GEMINI`) berhasil sampai `INTERRUPTED_HITL` dengan `reasoning_summary` dari stub, serta simulasi error jaringan Gemini dengan `GEMINI_API_KEY = "AIzaSy-SUPER-SECRET-TEST-KEY"` menghasilkan event `FAILED` (tersimpan `checkpoint_step`) dan **0 kebocoran secret** di payload SSE maupun response text.
   - *Contract sanity check* seluruh skema baru (`SupplierResponse`, `AgentRunStartResponse`, `AgentTraceEvent`) terhadap `docs/api/openapi.json`.

---

## 6. Checklist Verifikasi Akhir (DoD)
- [ ] `google-genai` terpasang di `backend/.venv` dan tercatat di `backend/requirements.txt`.
- [ ] `ruff check backend/` lulus 0 error & 0 warning.
- [ ] `pytest backend/tests/` lulus 100% (regresi `test_health.py`, `test_demo_and_branches.py`, `test_seed_idempotency.py`, plus `test_tools_deterministic.py` & `test_agent_sse.py`).
- [ ] `python scripts/export_openapi.py --validate` valid tanpa menimpa baseline Epik 2–3.
- [ ] Zero perubahan pada `frontend/`, `backend/app/database.py`, dan `backend/app/models.py`; zero secret hardcoded di `git diff`; serta 0 mutasi pada `batches`/`transfer_tickets`/`purchase_orders`.
