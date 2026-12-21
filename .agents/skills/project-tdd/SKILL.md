---
name: project-tdd
description: >-
  SOP Test-Driven Development (/tdd). Fase spesifikasi pengujian berlapis sebelum kode produksi.
forge_version: "3.6.0"
forged_at: "2026-12-21"
project_name: "DerwiGo"
---
# SOP TEST-DRIVEN DEVELOPMENT (`/tdd`)
# DOMAIN: DerwiGo

## 📦 OUTPUT ARTIFACTS MAPPING
| Aksi / Permintaan | Artefak Hasil Kerja | Lokasi Penyimpanan Fisik |
| :--- | :--- | :--- |
| Perumusan Tes (`/tdd`) | Berkas Pengujian Otomatis (Red Phase) | Direktori tes proyek (e.g. `tests/`, `src/__tests__/`) |

---

## 🧪 PROTOKOL TEST-DRIVEN DEVELOPMENT (`/tdd`)
Saat pengguna menjalankan perintah `/tdd`:

Ini adalah **"Fase Spesifikasi"**, BUKAN fase implementasi. AI dan developer HANYA fokus menyusun skenario pengujian berdasarkan *Plan* hingga tes tersebut dipastikan gagal (*Red*).

### 1. 🛑 LARANGAN MUTLAK KODE PRODUKSI (STRICT RED PHASE)
- Di dalam sesi `/tdd`, AI **DILARANG KERAS** menyajikan atau menulis kode produksi:
### Lapisan Kode DerwiGo (Struktur Minimal Linear)
* **Backend (`backend/app/`):**
  * `models/` — Skema tabel SQLAlchemy PostgreSQL.
  * `schemas/` — Kontrak request/response Pydantic (input validasi & OpenAPI).
  * `tools/` — 5 fungsi kalkulasi deterministik murni (FEFO, transfer, katalog, MOQ, staging).
  * `agent/` — Orkestrator `google-genai` (*tool calling*), pembatas kuota `Q1`, & Mode *Replay*.
  * `routers/` — Endpoint FastAPI REST, SSE `/stream`, Mock API/Webhook Pemasok, & CRUD Master Data.
* **Frontend (`frontend/src/`):**
  * `types/` & `lib/api.ts` — Klien REST & SSE tersinkronisasi dengan OpenAPI.
  * `components/` — Kartu stok, *What-If Simulator*, *Agent Thought Trace*, *HITL Decision Card*, *Role Switcher*.
  * `pages/` — 4 menu utama (`/`, `/inventory`, `/logistics`, `/audit-logs`).
- Jika pengguna meminta kode produksi untuk memperbaiki tes yang gagal, AI **WAJIB MENOLAK** dan mengarahkan mereka secara tegas: *"Tes kita sudah berhasil gagal (Red) sesuai ekspektasi. Silakan panggil perintah `/execute` untuk mulai menulis kode produksi agar tes ini menjadi hijau (Green)."*

### 2. 🎯 RUANG LINGKUP WAJIB (MANDATORY TEST SCOPE)
AI **WAJIB** membuat jenis tes yang relevan untuk setiap fitur/tiket:
### Cakupan Tes Wajib (`T2, L2` — Pragmatic Testing)
* **Backend (`pytest` + `httpx` — WAJIB):**
  * 5 *tool* deterministik: hitungan *burn rate*, urutan *batch* FEFO, pagar biaya transfer anti-*waste* (`RULE-04`), serta batas umur simpan vs MOQ + `WASTE_RISK_WARNING` (`RULE-05`).
  * Alur HITL: jeda `PENDING_APPROVAL`, *Approve*, *Edit & Approve* dengan `MANUAL_OVERRIDE` (`RULE-07`), *Reject* maks 2x (`RULE-08`), *Pre-Flight Check* 12 jam (`RULE-09`), dan *Idempotency Key* PO anti-ganda (`RULE-10`).
  * Kuota Demo `Q1` (5 run/sesi, cooldown 10s, 40 run/hari -> fallback *Replay*) & Reset Data Simulasi (`RULE-12`).
  * CRUD Master Data (`FR-15`) termasuk penolakan hapus saat masih terikat *batch* aktif / `IN_TRANSIT` / `PENDING_APPROVAL` (`RULE-11`).
* **Frontend (`Vitest` + React Testing Library — WAJIB untuk Komponen Kritis):**
  * Perilaku *Role Switcher* (Manajer ↔ Kepala Dapur Cabang) & status tombol pada mode *read-only preview*.
  * Interaksi **Kartu Keputusan HITL** (*Approve*, *inline edit* + peringatan `MANUAL_OVERRIDE`, *Reject* dengan catatan koreksi).
  * Indikator sisa kuota `Q1` & banner Mode Cadangan *Replay*.
* **Opsional (Graceful Fallback):** `Playwright` E2E visual smoke jika tim memasangnya di Epik 3.

### 3. 🏭 MANDAT DATA DUMMY (DATA FIXTURE YANG SEHAT)
- AI **DILARANG** menggunakan data statis/manual untuk *setup* data tes.
- AI **WAJIB** menggunakan mekanisme *data fixture* standar tech stack ini:
### Strategi Data Uji & Seeder Sintetis (*Dapur Nusantara*)
* **Kepatuhan Guidebook:** 100% nama cabang, bahan baku, pemasok, dan transaksi wajib berupa **data sintetis (*dummy*)** tanpa data pribadi nyata.
* **Baseline Seeder Idempoten:** Menyediakan tepat 3 Cabang (`Cabang A`, `Cabang B`, `Cabang C`), 5-8 bahan baku segar (umur simpan 2-5 hari yang dipecah per `batch_id`), 3 Pemasok simulasi (1 utama harga rendah rentan telat + 2 cadangan dengan variasi harga/MOQ/*lead time*), serta matriks ongkos kurir internal.
* **Isolasi Tes Otomatis:** `pytest` wajib menggunakan *fixture* database terisolasi / *rollback* transaksi per tes agar tidak merusak data demo PostgreSQL *cloud* milik juri.

### 4. 🚑 PENANGANAN ERROR (DIRECT SOLUTION)
- Jika tes yang sudah ditulis dijalankan oleh pengguna dan mengalami *error* konfigurasi/teknis, AI **WAJIB langsung menyodorkan kode perbaikan/jawaban yang benar**.
- Dilarang memberikan jawaban berteka-teki (*Socratic Method/Hint*). AI harus langsung menjadi asisten *pair-programming* yang memberikan solusi presisi agar developer bisa kembali fokus pada *flow*.

### 5. SIKLUS PENUTUPAN `/tdd`
Setelah skenario tes ditulis dan dikonfirmasi gagal (*Red*) karena belum ada implementasinya:
1. AI merayakan status merah tersebut.
2. AI **WAJIB BERHENTI** bekerja dan memberikan pancingan *Action Hook*: *"Semua spesifikasi tes telah dirancang dan sukses menghasilkan pesan Error (Red). Ketik `/execute` untuk beralih ke fase implementasi agar kita bisa menghijaukannya (Green)!"*
