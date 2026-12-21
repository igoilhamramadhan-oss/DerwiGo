# Panduan Onboarding & Setup Toolchain — DerwiGo

> **Tim:** `Silahkan Langkah Pertamanya` (Ketua: Igo Ilham Ramadhan)  
> **Kompetisi:** Tech League 2026 — Cabang Software Development (GDGoC IPB)  
> **Target Epik:** Eksekusi panduan ini pada **Epik 0 (`E0-01` & `E0-02`)** sebelum memulai Epik 1.

Dokumen ini memastikan seluruh anggota tim memiliki lingkungan kerja lokal yang seragam, aman bagi repositori GitHub publik, dan siap menjalankan seluruh skrip serta *workflow* FORGE.

---

## 1. Prasyarat Runtime Wajib: Python 3.8+ & Node.js LTS

### A. Python 3.8+ *(0 `pip install` untuk Skrip FORGE)*
Seluruh skrip deterministik FORGE (`classify_blast_radius.py`, `finish_lint.py`, `state_matrix_checker.py`, `design_token_generator.py`, `changelog_generator.py`) menggunakan **Python Standard Library murni** — **tidak perlu `pip install` apa pun** untuk kakas `.agents/`.

* **Cek versi di terminal:**
  ```bash
  python --version
  ```
  *(Pastikan tampil `Python 3.8` ke atas; lingkungan awal sudah terverifikasi di `Python 3.10.6`.)*
* **Jika belum terpasang:**
  * **Windows:** `winget install Python.Python.3.12` *(pastikan centang **"Add Python to PATH"** lalu buka ulang terminal)*.
  * **macOS:** `brew install python3`

*(Catatan: Untuk menjalankan backend **FastAPI** proyek **DerwiGo** sendiri pada Epik 1, masing-masing anggota tetap membuat virtual environment `python -m venv .venv` dan memasang dependensi aplikasi seperti `fastapi`, `google-genai`, `sqlalchemy`, dan `pytest`.)*

### B. Node.js *(Disarankan LTS v20+ / v22+ — Terverifikasi hingga v26.13.1)*
Dibutuhkan untuk menjalankan **React (Vite + TypeScript + Tailwind)**, **Vitest**, serta server **MCP** (`npx`).

* **Cek versi di terminal:**
  ```bash
  node -v
  npm -v
  ```
  *(Disarankan minimal **Node.js v20 LTS** atau **v22 LTS**; lingkungan awal sudah terverifikasi di `v26.13.1`.)*
* **Jika belum terpasang:**
  * **Windows:** `winget install OpenJS.NodeJS.LTS`
  * **macOS:** `brew install node@22`

---

## 2. Aktivasi MCP Global dari `.agents/mcp_config.example.json`

> 🚨 **ATURAN KEAMANAN REPO PUBLIK (WAJIB DIPATUHI):**  
> **Antigravity hanya memuat konfigurasi MCP dari berkas global `~/.gemini/config/mcp_config.json`** (atau config MCP profil aktif bila menggunakan *wrapper* berprofil terisolasi) dan **TIDAK memuat langsung dari folder repositori proyek**.  
> **DILARANG KERAS** menaruh token GitHub PAT, `DATABASE_URL` Supabase/Neon, atau `GEMINI_API_KEY` asli ke dalam folder Git karena repositori lomba wajib berstatus **PUBLIK**!

### Langkah Setup Lokal (Setiap Anggota Tim)
1. Buka berkas template aman [`.agents/mcp_config.example.json`](./.agents/mcp_config.example.json) di repositori.
2. Salin atau gabungkan entri `mcpServers` yang dibutuhkan ke config global di laptopmu:
   * **Windows:** `C:\Users\<NAMA_USER>\.gemini\config\mcp_config.json`
   * **macOS/Linux:** `~/.gemini/config/mcp_config.json`
3. Ganti *placeholder* berikut dengan kredensial lokal milikmu sendiri:
   * **`github`** *(Inti)*: isi `<YOUR_GITHUB_PAT>` dengan Personal Access Token GitHub (`repo` scope) untuk membuat Issue & Pull Request via `/feature-spec` dan `/review`.
   * **`postgres`** *(Inti)*: isi `<YOUR_POSTGRES_URL>` dengan *connection string* PostgreSQL Supabase/Neon proyek **DerwiGo** untuk inspeksi skema riil.
   * **`Agent-LSP`**: sudah aktif otomatis sebagai fitur navigasi simbol Antigravity untuk Python & TypeScript.
   * **`playwright`** & **`penpot`** *(Opsional)*: aktifkan hanya jika kamu menggunakannya untuk uji browser atau kanvas `/prototype` (lihat Bagian 4).

---

## 3. OpenAPI Spec Exporter *(Gratis Bawaan FastAPI)*

Karena backend **DerwiGo** menggunakan **Python FastAPI**, spesifikasi OpenAPI otomatis tersedia gratis di rute `/openapi.json`.
* Pada **`E0-02`** (dan setiap kali ada perubahan endpoint FastAPI di Epik 1–3), ekspor skema API ke **`docs/api/openapi.json`** agar tim Frontend React memiliki kontrak request/response yang 100% sinkron dengan Backend.

---

## 4. Toolchain Testing (`T2, L2`) & Opsi Web UI

### A. Pengujian Wajib (`T2` — Pragmatic Testing)
* **Backend (`pytest` + `httpx`):** wajib menguji 5 *tool* deterministik (FEFO, transfer anti-*waste*, MOQ + `WASTE_RISK_WARNING`), gerbang HITL (`PENDING_APPROVAL`, `MANUAL_OVERRIDE`, *Reject* maks 2x), *Pre-Flight Check* 12 jam, *Idempotency Key* UUID, pembatas kuota `Q1`, & proteksi hapus CRUD Master Data.
* **Frontend (`Vitest` + React Testing Library):** wajib menguji komponen kritis (**Kartu Keputusan HITL**, ***Role Switcher*** Manajer ↔ Kepala Dapur, dan indikator kuota `Q1` / Mode *Replay*).

### B. Kakas UI Opsional *(Sesuai Keputusan Fase 4.1)*
* **Playwright Visual Smoke *(Opsional — Graceful Fallback)*:**
  Jika ingin menjalankan uji *snapshot* browser nyata (`1280×680` & `375×667`), pasang di folder frontend:
  ```bash
  npm install -D @playwright/test && npx playwright install chromium
  ```
  *(Jika belum terpasang di laptop anggota tim, `/review` otomatis menggunakan inspeksi statis tanpa memblokir.)*
* **Penpot MCP *(Opsional — Eksperimen Kanvas `/prototype`)*:**
  * **Jalur Utama (Remote Hosted `design.penpot.app`):** Gunakan properti resmi `"url"` (*Streamable HTTP*, bukan `"serverUrl"`) di `~/.gemini/config/mcp_config.json`:
    `"url": "https://design.penpot.app/mcp/stream?userToken=<YOUR_PENPOT_MCP_KEY>"`
    Pastikan tab file desain di browser `design.penpot.app` terbuka dan status plugin MCP menunjukkan **`Connected`**.
  * **Jalur Alternatif (Self-Hosted `penpot/penpot-mcp`):** Jalankan server lokal (`npm run start:all`), arahkan `"url"` ke `http://localhost:4401/mcp`, dan pastikan port `4400, 4401, 4402` tidak diblokir firewall.
* **Kalibrasi 1x UI Lead (Saat `E0-02`):** UI Lead dapat memakai referensi `nextlevelbuilder/ui-ux-pro-max-skill` 1 kali untuk menyempurnakan `.agents/rules/DESIGN.md` (*Warm Culinary Ledger*) dan `design-tokens.css`—anggota tim lain **tidak perlu** menginstalnya setelah file tersebut di-*commit* ke Git.

---

## 5. Catatan Literasi *Review Sub-Agent* (0 Instalasi)

Pada setiap *story* yang menyentuh logika bisnis, skema database, endpoint API, atau $\ge 4$ berkas di `/plan` dan `/review`, AI akan menjalankan peninjauan terstruktur (**profil `academic`:** ***Pedagogy Review 3-Sumbu CS50*** — *Correctness, Simplicity, Readability*) dengan nada ramah Kakak Senior. Proses ini berjalan otomatis tanpa perlu instalasi alat tambahan di laptop anggota tim.

---

## 6. Ringkasan Alur Kerja Tim (`G1, P1`)

1. **Epik 0 (`E0-01` & `E0-02`):** Selesaikan setup di atas, ekspor `docs/api/openapi.json` awal, dan kalibrasi `DESIGN.md` — langsung *commit* ke `main`.
2. **Epik 1–3 (`ROADMAP.md`):** Ambil 1 *story* ➔ `/feature-spec` (Issue GitHub) ➔ `/design-review` (buka cabang `feature/issue-XX-slug`) ➔ `/plan` *(+ `/prototype` bila UI)* ➔ `/tdd` ➔ `/execute` ➔ `/review` (Gerbang `A2`) ➔ **PR + Wajib 1 *Peer Approval*** ➔ *Merge* ke `main`!
