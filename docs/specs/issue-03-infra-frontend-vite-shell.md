# [TECH SPEC] [INFRA] Issue #3: E1-S1b Bootstrap Frontend React (Vite + TS + Tailwind v4), Design Tokens, & Vitest
- **Target GitHub Issue:** #3
- **Branch Terkait:** `feature/issue-3-frontend-vite-shell`
- **Traceability (`PRD.md`):** `[Covers: FR-03, RULE-11]` *(fondasi antarmuka menuju `FR-01`–`FR-02` di `E1-S2`)*
- **Prasasti Epik:** `docs/epics/e1-s1-foundation.md` *(Fase 2 dari 2)*
- **Arsip Permanen:** `docs/specs/issue-03-infra-frontend-vite-shell.md`

---

## 1. Tujuan & Pijakan Fakta Repositori
Membangun fondasi frontend **React + Vite + TypeScript + Tailwind CSS v4** yang mengintegrasikan token visual ***Warm Culinary Ledger*** ([`docs/design/design-tokens.css`](../design/design-tokens.css)), memverifikasi status koneksi backend nyata (`GET /api/health`) dengan *timeout* aman, serta memasang `Vitest` + React Testing Library agar epik `E1-S1` tuntas 100% dan membuka jalan bagi **`E1-S2`** (navigasi 4 menu, *read-only preview*, Demo 1-Klik, & *Role Switcher*).

- **Fakta Audit Fisik (🟢 Verified):**
  - Folder `frontend/` belum ada di repositori.
  - `Node.js v26.13.1`, `npm 11.20.0` terverifikasi lokal (kompatibel Node LTS v20/v22 Vercel).
  - Backend CORS di [`backend/app/config.py`](../../backend/app/config.py) (baris 43) sudah mengizinkan `http://localhost:5173,http://127.0.0.1:5173`.
  - Kontrak `HealthResponse` di [`backend/app/schemas.py`](../../backend/app/schemas.py) (baris 8–10) dan [`docs/api/openapi.json`](../api/openapi.json) adalah `{ status: string; database: string }`.
  - Baris 9 [`docs/design/design-tokens.css`](../design/design-tokens.css) memuat `@import url(...)` Google Fonts yang harus dipindahkan ke `<link>` di `frontend/index.html` agar bersih di Tailwind v4 / LightningCSS.

---

## 2. Konsensus Arsitektur Terkunci (Dari `/design-review #3`)
1. **Tailwind CSS v4 (`@tailwindcss/vite` + `@theme inline`):** Tanpa `tailwind.config.ts` maupun `postcss.config.js`; CSS variable di `frontend/src/styles/design-tokens.css` menjadi sumber kebenaran tunggal.
2. **Google Fonts via `<link>` di `frontend/index.html`:** `preconnect` + `<link>` untuk `Plus Jakarta Sans`, `Inter`, dan `JetBrains Mono`; salinan `frontend/src/styles/design-tokens.css` menyimpan token murni tanpa baris `@import url(...)` (seluruh nilai hex tetap 100% identik WCAG AA/AAA).
3. **`AbortController` Timeout (`HEALTH_TIMEOUT_MS = 8_000`):** `fetchHealth()` di `frontend/src/lib/api.ts` membatalkan request bila > 8 detik (mengantisipasi *cold-start* hosting gratis) dan mengklasifikasikan hasil ramah: `connected` / `degraded` / `timeout` / `offline`.
4. **Koneksi Langsung `VITE_API_BASE_URL` (Tanpa Dev Proxy):** Default fallback lokal `http://localhost:8000` agar perilaku dev lokal identik dengan produksi Vercel ↔ Railway/Render.

---

## 3. 🎨 Kontrak Antarmuka (Minimal Shell `E1-S1b`)
1. **Daftar Field Data yang Sah Tampil:**
   - Identitas aplikasi: **DerwiGo** + subjudul *"Pemantauan Stok & Pengadaan Bahan Segar Multi-Cabang"*.
   - Alamat API aktif (display mono read-only, mis. `http://localhost:8000`).
   - Status koneksi backend: badge status (`MEMERIKSA`, `CONNECTED`, `DEGRADED`, `TIMEOUT`, `OFFLINE`), `status` & `database` dari `HealthResponse` (jika tersedia), dan ringkasan waktu cek terakhir (`.ledger-tabular`).
2. **Daftar Tombol Aksi & Handler:**
   - **"Coba Hubungkan Ulang"** → memanggil ulang `fetchHealth()` (disabled saat status `loading` agar tidak menumpuk request).
3. **Spesifikasi 5 State Wajib (`DESIGN.md`):**
   - **Default / Connected (`200 ok`):** Badge emerald `CONNECTED` (`--badge-safe-*`) + pesan *"Backend FastAPI & PostgreSQL Neon terhubung."*
   - **Loading:** Teks & indikator halus *"Memeriksa koneksi backend..."* dengan tombol *disabled* dan tinggi kartu stabil (*zero CLS*).
   - **Empty / Degraded (`503`):** Kotak amber/merah lembut *"Backend merespons, namun database belum terhubung."* + tombol *Coba Hubungkan Ulang*.
   - **Error / Offline / Timeout:** Kotak crimson lembut (`--color-danger-50`) dengan pesan manusiawi Bahasa Indonesia (*tanpa stack trace*) + tombol *Coba Hubungkan Ulang*.
   - **Focus / Disabled:** Kelas `.ledger-focus-ring` (`outline: 2px solid #1E6B4B`) pada tombol interaktif; state `disabled` tegas saat memeriksa ulang.
4. **Visual Scope Lock:**
   - **Dilarang menambah** menu navigasi 4 halaman, *Role Switcher*, tombol Demo 1-Klik, *What-If Simulator*, atau *Dark Mode* toggle di tiket ini (semua milik `E1-S2`–`E1-S4`).

---

## 4. Peta Berkas Terdampak (*Blast Radius*)

### Berkas Eksisting yang Dimodifikasi
- *(Tidak ada — seluruh implementasi `E1-S1b` terisolasi penuh di dalam folder baru `frontend/`.)*

### Berkas Baru yang Dibuat
- **Konfigurasi & Env:**
  - `frontend/package.json` & `frontend/package-lock.json`
  - `frontend/vite.config.ts` *(plugin `@vitejs/plugin-react` + `@tailwindcss/vite` + konfigurasi `test` Vitest `jsdom`)*
  - `frontend/tsconfig.json` & `frontend/tsconfig.app.json`
  - `frontend/index.html` *(bahasa `id`, judul `DerwiGo`, `<link rel="preconnect">` Google Fonts)*
  - `frontend/.env.example` *(`VITE_API_BASE_URL=http://localhost:8000`)*
- **Styling & Token:**
  - `frontend/src/styles/design-tokens.css` *(token murni *Warm Culinary Ledger*, tanpa baris `@import url(...)`)*
  - `frontend/src/index.css` *(`@import "tailwindcss";` + `@import "./styles/design-tokens.css";` + `@theme inline` + base body styles)*
- **Tipe & Klien API:**
  - `frontend/src/types/api.ts` *(`HealthResponse`, `HealthCheckResult`)*
  - `frontend/src/lib/api.ts` *(`HEALTH_TIMEOUT_MS = 8_000`, `getApiBaseUrl()`, `fetchHealth()`)*
- **Entry & Shell UI:**
  - `frontend/src/main.tsx`
  - `frontend/src/App.tsx`
- **Automated Tests (`Vitest`):**
  - `frontend/src/__tests__/setup.ts` *(`@testing-library/jest-dom/vitest`)*
  - `frontend/src/__tests__/App.test.tsx` *(uji Loading, Connected `200`, Degraded `503`, Offline/Network Error, Timeout `AbortError`, & klik *Coba Hubungkan Ulang*)*

---

## 5. Rencana Implementasi *Bottom-Up*
1. **Langkah 1 — Konfigurasi Vite, TS, Tailwind v4, & HTML Font Links:**
   - Buat `package.json`, `tsconfig.json`, `tsconfig.app.json`, `vite.config.ts`, `index.html`, dan `.env.example`.
   - Jalankan `npm install` di folder `frontend/` (menghasilkan `package-lock.json`).
2. **Langkah 2 — Integrasi Token *Warm Culinary Ledger*:**
   - Salin token murni dari `docs/design/design-tokens.css` ke `frontend/src/styles/design-tokens.css` (hapus 1 baris `@import url(...)` karena sudah pindah ke `index.html`).
   - Susun `frontend/src/index.css` dengan `@import "tailwindcss"`, `@import "./styles/design-tokens.css"`, blok `@theme inline`, dan style `body` (`background-color: var(--color-bg-canvas)`, `color: var(--color-text-primary)`).
3. **Langkah 3 — Tipe & Klien API (`src/types/api.ts`, `src/lib/api.ts`):**
   - Definisikan `HealthResponse` dan *discriminated union* sederhana `HealthCheckResult` (`connected | degraded | timeout | offline`).
   - Implementasikan `getApiBaseUrl()` (hapus trailing slash agar tidak terjadi `//api/health`) dan `fetchHealth(signal?)` dengan `AbortController` `HEALTH_TIMEOUT_MS = 8_000` serta `clearTimeout` di `finally`.
4. **Langkah 4 — Shell `App.tsx` & Entry `main.tsx`:**
   - Tulis `App.tsx` linear, bersih, responsif (`max-w-xl`, nyaman di desktop & mobile `375px`), menampilkan logo tipografi **DerwiGo**, kartu status koneksi backend 5 state, dan tombol **"Coba Hubungkan Ulang"** (dengan `ledger-focus-ring`, `ledger-tabular`, & `aria-live="polite"` untuk aksesibilitas pembaca layar).
5. **Langkah 5 — Automated Smoke Tests & Quality Gate:**
   - Tulis `src/__tests__/setup.ts` dan `src/__tests__/App.test.tsx`.
   - Jalankan `npm run test`, `npm run build` (`tsc --noEmit && vite build`), dan `python .agents/skills/project-prototype/scripts/finish_lint.py frontend/src/`.

---

## 6. Sisi Gelap & Biaya Laten (Trade-Off Dependensi)
- **Tailwind CSS v4 (`@tailwindcss/vite`):** Menghapus boilerplate PostCSS/config JS, tetapi anggota tim perlu menggunakan pola `@theme inline` di CSS (bukan `tailwind.config.js` v3).
- **Pemisahan `<link>` Google Fonts vs `design-tokens.css`:** Menghilangkan warning urutan `@import`, dengan sedikit biaya sinkronisasi manual jika suatu hari daftar font diubah.
- **`AbortController` 8 detik:** Mencegah spinner macet selamanya, namun pada *cold-start* hosting gratis > 8 detik pengguna perlu menekan tombol **Coba Hubungkan Ulang** satu kali.

---

## 7. Checklist Verifikasi & DoD
- [ ] `npm run test` (`Vitest`) lulus 100% (Loading, Connected 200, Degraded 503, Offline, Timeout + Retry).
- [ ] `npm run build` (`tsc --noEmit && vite build`) selesai dengan Exit Code `0`.
- [ ] `python .agents/skills/project-prototype/scripts/finish_lint.py frontend/src/` → **CLEAN** (`0 blocker`, `0 high`).
- [ ] Tidak ada `GEMINI_API_KEY`, `DATABASE_URL`, atau `.env` asli di `frontend/` / `git status`.
- [ ] Tidak ada perubahan pada `backend/` maupun penambahan fitur milik `E1-S2`–`E1-S4`.
