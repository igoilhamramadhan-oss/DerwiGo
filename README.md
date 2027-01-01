# DerwiGo — Agen AI Mitigasi Risiko Stok & Pengadaan Bahan Baku Multi-Cabang

> **Tech League 2026 — Software Development (GDGOC IPB)**  
> **Tim:** Silahkan Langkah Pertamanya  
> **Ketua:** Igo Ilham Ramadhan  
> **Anggota:**  
> 1. Muhammad Yahya Lu'lu'il Maknun  
> 2. Muhammad Zaki Fadhila Putra  
> 3. Raihan Afdhal Athallah  
> **Tema Visual:** *Warm Culinary Ledger* (Light Mode tunggal, kontras WCAG AA/AAA)

**DerwiGo** adalah aplikasi web terintegrasi untuk membantu operasional bisnis kuliner multi-cabang (3 cabang sintetis, bahan baku segar berumur simpan pendek per `batch_id`, dan 3 pemasok *Mock API*) mengurangi *food waste* sekaligus mencegah kehabisan stok melalui **orkestrasi agen AI deterministik + gerbang Human-in-the-Loop (HITL)**.

---

## ✨ Fitur Utama

1. **Layar Komando Terpadu (`/`)**
   - Kartu kesehatan stok 3 cabang (`SAFE`, `EXPIRING_SOON`, `CRITICAL`).
   - **What-If Simulator** (skenario lonjakan permintaan, penyelamatan surplus kedaluwarsa, jebakan MOQ) + tombol **Reset Data Simulasi**.
   - **SSE *Agent Thought Trace*** *real-time* menampilkan 5 langkah tool deterministik (`audit_inventory_and_pos` → `evaluate_internal_transfer` → `compare_supplier_catalog` → `calculate_shelf_life_procurement` → `stage_operational_drafts`).
   - **Kartu Keputusan HITL (`PENDING_APPROVAL`)**: *Approve*, *Edit & Approve* (dengan peringatan risiko & cap `MANUAL_OVERRIDE`), *Reject* + *re-plan* maksimal 2 kali, *Pre-Flight State Check* (ambang 12 jam), dan tombol **Retry** dari *checkpoint* database.
2. **Inventaris Batch FEFO, POS Manual, Katalog Pemasok, & CRUD Master Data (`/inventory`)**
   - 4 tab terintegrasi: **Batch FEFO** (`expires_at ASC`), **POS Manual & Riwayat** (potong stok FEFO atomik), **Katalog Pemasok** (*Mock API*, `effective_unit_price_idr`), dan **Master Data** (CRUD Cabang, Bahan Baku, Pemasok dengan proteksi tolak hapus `409 Conflict` / `RULE-11`).
3. **Logistik Dapur (`/logistics`) & Jejak Audit (`/audit-logs`)**
   - Fokus otomatis ***Role Switcher*** **Kepala Dapur Cabang** untuk konfirmasi barang diterima (`IN_TRANSIT` → `RECEIVED`, mewarisi `expires_at` batch donor).
   - Daftar Purchase Order (PO) dilindungi ***Idempotency Key* (UUID)** anti transaksi ganda.
   - Tabel Jejak Audit kronologis (*append-only*) lengkap dengan filter peran/event dan badge `MANUAL_OVERRIDE`.
4. **Pengaman Demo Publik & Kuota Gemini (`Q1`)**
   - Mode awal ***read-only preview*** tanpa login pemblokir + **Akun Demo 1-Klik**.
   - Batas kuota persisten PostgreSQL: **5 *run*/sesi** (*cooldown* 10 detik) dan **40 *run*/hari WIB**, dengan peralihan otomatis ke **Mode Cadangan *Replay***.

---

## 🛠️ Tech Stack

| Layer | Teknologi |
| :--- | :--- |
| **Frontend** | React 19, Vite 6, TypeScript, Tailwind CSS v4, React Router v7 *(Target deploy: Vercel)* |
| **Backend** | Python FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic, `google-genai` SDK, SSE `StreamingResponse` *(Target deploy: Railway/Render)* |
| **Database** | PostgreSQL persisten *(Supabase / Neon)* |
| **Testing** | `pytest` + `httpx` (Backend) · `Vitest` + React Testing Library (Frontend) |

---

## 🔐 Environment Variables

Jangan pernah menaruh kredensial asli di dalam repositori Git.

### Backend (`backend/.env` — salin dari `backend/.env.example`)
| Variabel | Keterangan |
| :--- | :--- |
| `APP_ENV` | Lingkungan aplikasi (`development` / `production`). |
| `DATABASE_URL` | Connection string PostgreSQL utama (Supabase/Neon). |
| `TEST_DATABASE_URL` | Connection string branch DB khusus `pytest` *(opsional)*. |
| `CORS_ORIGINS` | Origin frontend yang diizinkan (pisahkan koma). |
| `GEMINI_API_KEY` | API key Google Gemini untuk *tool calling* 5 tool agen. |
| `DEMO_SESSION_RUNS_LIMIT` | Batas run per sesi browser *(default: `5`)*. |
| `DEMO_DAILY_RUNS_LIMIT` | Batas run harian global WIB *(default: `40`)*. |
| `DEMO_COOLDOWN_SECONDS` | Jeda minimum antar run *(default: `10`)*. |

### Frontend (`frontend/.env` — salin dari `frontend/.env.example`)
| Variabel | Keterangan |
| :--- | :--- |
| `VITE_API_BASE_URL` | URL base FastAPI backend *(default lokal: `http://localhost:8000`)*. |

> **Penting:** Jangan pernah menyimpan `GEMINI_API_KEY` atau `DATABASE_URL` di frontend.

---

## 🚀 Cara Menjalankan Secara Lokal

### 1. Backend (FastAPI + PostgreSQL)
```bash
cd backend
python -m venv .venv
# Windows PowerShell: .venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # isi DATABASE_URL & GEMINI_API_KEY

# Migrasi skema & seed data sintetis Dapur Nusantara
alembic upgrade head
python -m backend.app.seed

# Jalankan server (dari root proyek)
uvicorn backend.app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
cp .env.example .env  # pastikan VITE_API_BASE_URL=http://localhost:8000
npm run dev
```

### 3. Pengujian & Build
```bash
# Frontend
cd frontend
npm test -- --run
npm run build

# Backend (dari root proyek)
pytest
ruff check backend
```

---

## 🧪 Kredensial Demo & Alur Penilaian Juri
Aplikasi menggunakan **100% data sintetis (*dummy*)** tanpa data pribadi nyata:
- **Mode Preview:** Buka `/` langsung tanpa login — seluruh halaman `/`, `/inventory`, `/logistics`, dan `/audit-logs` dapat dibaca penuh.
- **Aktivasi Sesi Demo (1-Klik):** Tekan tombol **Aktifkan Sesi Demo (1-Klik)** di bilah atas (akun demo `demo-manager@derwigo.id`, tidak perlu password manual).
- **Peran *Role Switcher*:** Beralih bebas antara **Manajer Operasional (Multi-Cabang)** dan **Kepala Dapur Cabang (`CBG-A`/`CBG-B`/`CBG-C`)**.

---

## 📚 Dokumentasi & Spesifikasi
- **Kontrak OpenAPI:** [`docs/api/openapi.json`](./docs/api/openapi.json)
- **Dokumen Kebutuhan Produk:** [`PRD.md`](./PRD.md)
- **Roadmap Pengembangan:** [`ROADMAP.md`](./ROADMAP.md)
- **Konstitusi Desain Visual:** [`.agents/rules/DESIGN.md`](./.agents/rules/DESIGN.md)
- **Token Desain CSS:** [`docs/design/design-tokens.css`](./docs/design/design-tokens.css)
