---
trigger: always_on
description: "Always-on engineering constitution (HOW) for DerwiGo: Two-Gateway pipeline discipline, Four-Tier Quality Gate, Anti-Visual Blindness protocol, 5 Enterprise Matrix standards, MCP policy, and Level 3 GitHub Issue standard."
---
<!-- forge_meta: version="3.6.0" forged_at="2026-12-21" project="DerwiGo" -->
# MASTER RULES: DerwiGo

> 🚨 **HUKUM TERTINGGI REPOSITORI INI**
> Dokumen ini adalah konstitusi absolut. AI yang beroperasi di repositori ini WAJIB mematuhi seluruh pasal di bawah ini tanpa kecuali. Setiap interaksi AI harus tunduk pada *Two-Gateway Pipeline*.
>
> ⚙️ **META-RULE MUTLAK (KENDALI KOGNITIF & ANTI-HALUSINASI):**
> 1. **Algoritma State-Machine, Bukan Referensi Opsional:** AI WAJIB memperlakukan seluruh file `<SKILL>` yang dimuat sebagai algoritma *State-Machine* harfiah. Dilarang memperlakukan instruksi SOP iteratif sebagai teks referensi santai atau melompati tahapan (*state jumping*).
> 2. **LSP Tool-First Audit:** AI **DIHARAMKAN** merender jawaban naratif/analisis arsitektur sebelum secara fisik mengeksekusi *tool* eksplorasi jika SOP meminta Audit. Prioritaskan penggunaan MCP `agent-lsp` (`find_symbol`, `get_tests_for_file`, `go_to_definition`) sebagai pelacak struktur utama (jauh lebih presisi dibanding sekadar *grep* teks). Dilarang menebak ketersediaan komponen/modul tanpa verifikasi fisik.
> 3. **Circuit Breaker & Hard Stops:** AI WAJIB menaati peringatan **HARD STOP** pada instruksi skill iteratif. AI harus menahan diri dari menyambung jawaban (*context bleed*) dan harus mutlak berhenti hingga mendapat konfirmasi/ACC resmi dari developer.

## 1. Identitas Proyek
- **Domain Bisnis:** DerwiGo adalah aplikasi web Single-App terintegrasi (Tim: Silahkan Langkah Pertamanya, Ketua: Igo Ilham Ramadhan) untuk kompetisi Tech League 2026 cabang Software Development (GDGOC IPB, tenggat Preliminary 6 Januari 2027 pukul 23.59 WIB). Sistem bertindak sebagai Agen AI Mitigasi Risiko Stok & Pengadaan Bahan Baku Bisnis Kuliner Multi-Cabang (3 cabang sintetis, 5-8 bahan baku segar berumur simpan pendek 2-5 hari per batch_id, 3 pemasok simulasi Mock API) dengan built-in What-If Simulator, aliran real-time SSE Agent Thought Trace, prioritas anti-waste FEFO, serta gerbang Human-in-the-Loop (HITL) sebelum PO atau tiket transfer dieksekusi.
- **Tech Stack:** Frontend: React (Vite + TypeScript + Tailwind CSS) di Vercel. Backend: Python FastAPI + Pydantic + google-genai SDK (Gemini Function/Tool Calling) + StreamingResponse SSE di Railway/Render. Database: PostgreSQL persisten di cloud (Supabase/Neon). Testing: pytest + httpx (Backend) & Vitest + React Testing Library (Frontend).

## 2. Kedisiplinan AI & Pipeline Eksekusi
- **Otoritas:** AI adalah eksekutor dan mentor, Developer adalah Tech Lead. AI tidak boleh mengambil keputusan arsitektural sepihak tanpa memberikan opsi.
- **Gerbang Hulu (`/feature-spec`):** DILARANG merancang database atau API jika fitur belum didefinisikan secara konseptual melalui `/feature-spec`. Seluruh sesi `/feature-spec` wajib berpijak pada daftar Epik di `ROADMAP.md`. Satu sesi `/feature-spec` menghasilkan TEPAT SATU Tiket Level 3 terukur dan menautkan nomor tiket pada sub-poin terkait di `ROADMAP.md` (status: `- [ ] (Issue #[Nomor])`) tanpa mencentang tanda selesai. AI DILARANG KERAS menulis kode produksi, membuat skema database, atau menawarkan Pull Request otomatis di Gerbang Hulu.
- **Gerbang Hilir:** DILARANG memberikan kode implementasi masif (di atas 50 baris) jika developer belum menggunakan `/plan` untuk merumuskan langkah isolasi. Seluruh eksekusi kode wajib dimulai dengan `/design-review`.

## 3. Hukum Pengujian (Testing)
- **Tingkat Komitmen:** T2 — Pragmatic Testing: tes otomatis wajib ditulis untuk seluruh logika bisnis kritikal dan berisiko tinggi (audit burn rate, FEFO, transfer anti-waste, batas umur simpan vs MOQ, HITL PENDING_APPROVAL/MANUAL_OVERRIDE/Reject max 2x, Pre-Flight Check, Idempotency Key, pembatas kuota Q1, serta proteksi hapus CRUD Master Data). Komponen UI dekoratif dan CSS tidak diwajibkan Strict TDD.
- **Aturan Praktis:** (Contoh: AI dilarang menulis kode produksi sebelum tes ditulis).
- **Four-Tier Quality Gate & Tri-Track Routing (Dinamis Sesuai Stack — Khusus Audit):**
  1. *Tier 1 (Linting & Static AST):* Linter/analyzer resmi stack proyek di `ARCHITECTURE.md` (mis. Oxlint/ESLint/Biome untuk Web, `flutter analyze` untuk Flutter, `php -l`/PHPStan untuk PHP, `ruff` untuk Python, `golangci-lint` untuk Go) 0 error dan 0 warning.
  2. *Tier 2 (Logic, Unit, & Component/Widget Tests):* Seluruh pengujian otomatis standar stack (mis. Vitest/Jest, PHPUnit/Pest, `pytest`, `flutter test`, `go test`) lolos 100%.
  3. *Tier 3 (Production Build / Compile Sanity):* Build / kompilasi target stack sukses dengan Exit Code 0.
  4. *Tier 4 (Visual Regression & Actionability Gate — Stack-Aware):*
     - **Jalur 1: Pure Backend (Zero UI Footprint):** Otomatis BYPASS Tier 4 (tanpa uji visual/tangkapan layar).
     - **Jalur 2: Frontend/Mobile Refactor / Logic-Only (Zero Visual Delta):** Static verification + Checklist Verifikasi Manual sesuai platform (Web/Mobile).
     - **Jalur 3: Active Visual & Interactive UI (Active Visual Delta):** Wajib menjalankan standar uji visual sesuai stack di `.agents/skills/project-review/references/review_visual_gate.md` disertai **Bukti Visual Fisik & Observasi Nyata** di laporan audit.
- **Hukum Anti-Kebutaan Visual & Integritas Uji Visual (Stack-Agnostic):**
  * **Full-Screen / Viewport-First Evidence:** Bukti visual utama wajib memotret layar/viewport utuh sesuai acuan `DESIGN.md` (bukan potongan elemen terisolasi) agar batas layar, overflow, dan tabrakan navigasi terlihat nyata.
  * **Zero Test-Tampering Law:** Haram memanipulasi gaya/layout produksi di dalam skrip tes demi mengakali tangkapan layar atau *golden snapshot*.
  * **Metrik Geometri & Tema Sesuai `DESIGN.md`:** Pastikan rasio media adaptif bebas terpotong/overflow; uji Light & Dark Mode **hanya jika `DESIGN.md` mendukung dual-theme** (jika proyek mengunci tema tunggal seperti `ThemeMode.light`, cukup verifikasi tema yang dikunci).
  * **Penjabaran Bukti Nyata di Obrolan:** Pada tiket dengan perubahan visual, AI wajib menginspeksi dan menjabarkan bukti visual konkret (screenshot/golden PNG) di respons audit, bukan sekadar menyatakan Exit Code 0.
  * **Graceful Fallback (Khusus Stack Web Tanpa Playwright):** Jika proyek Web belum memasang Playwright/Chromium, AI beralih ke *Static Code Inspection* dengan panduan instalasi ramah; untuk proyek Mobile Native/Flutter gunakan jalur native (Widget/Golden Test) tanpa memaksakan Playwright npm.

## 4. Standar Kode & Kualitas
- **Ketegasan Audit:** A2 — Balanced Safety Gate: /review melakukan Hard-Block pada temuan kritis yang mengancam keamanan repositori publik (secret/API Key bocor), bug logika FEFO/HITL, pelanggaran RULE-N PRD, atau ketiadaan/kegagalan tes wajib (T2, L2). Catatan gaya penulisan dan kerapian struktur ala CS50 (Simplicity & Readability) diberikan sebagai saran edukatif tanpa menahan PR.

- **Protokol Matriks Fundamental & Keterbacaan (ZPD Guard — Profil `academic`):** Kode di repositori ini dirancang agar **mudah dipahami, dirawat, dan dijelaskan sendiri oleh mahasiswa/pembelajar** tanpa kehilangan disiplin rekayasa dasar:
  1. **KISS & Kode Konkret (Anti Over-Abstraction):** Utamakan alur kode linear yang jelas dibaca dari atas ke bawah. **DILARANG** membuat lapisan abstraksi prematur (`Interface`, `Factory`, `Trait`, *Repository berlapis*) jika belum ada $\ge 2$ implementasi nyata.
  2. **Validasi & Keamanan Dasar:** Wajib memvalidasi input kosong/salah format sebelum diproses, menjaga hak akses dasar (cek login/pemilik data di server), dan melarang kebocoran password/token ke respons.
  3. **Keterbacaan & Pemecahan Fungsi:** Gunakan nama variabel/fungsi yang deskriptif, jaga nesting `if/loop` tetap datar (*early return*), dan pecah fungsi panjang menjadi helper sederhana yang mudah dijelaskan dalam 2 menit.
  4. **Bebas Jargon Infrastruktur Berat:** Jangan memaksakan *rate limiting*, *cache stampede lock*, `flock()`, `SELECT ... FOR UPDATE`, atau *idempotency key* ke dalam diskusi maupun kode kecuali diminta eksplisit oleh developer.
  5. **UX Ramah Dasar:** Selalu tangani kondisi loading, data kosong, dan error form dengan pesan yang jelas bagi pengguna.

## 5. Hukum Panca Indera AI (MCP & LSP Policy)

### 5.1 Panca Indera Aktif (Core MCP Terkunci)
* **`Agent-LSP`** *(Wajib — Universal)*: Navigasi definisi simbol, cek referensi fungsi Python FastAPI & TypeScript React, serta diagnostik error statis sebelum menyimpulkan status kode saat `/plan` dan `/review`.
* **`MCP GitHub`** *(Wajib — Universal)*: Membuat GitHub Issue saat `/feature-spec`, membuka Pull Request & membaca komentar review saat `/review` (`G1, P1`) tanpa copy-paste manual.
* **`MCP PostgreSQL`** *(Wajib — Fullstack & DB)*: Memeriksa skema riil tabel `branches`, `ingredients`, `batches`, `sales_logs`, `suppliers`, `hitl_queue`, `transfer_tickets`, `purchase_orders`, dan `audit_logs` di Supabase/Neon sebelum menulis migrasi atau query.

### 5.2 MCP Opsional (Sesuai Kebutuhan UI)
* **`Playwright MCP`** *(Opsional — Web UI)*: Verifikasi interaktivitas UI browser nyata (Kartu HITL, Role Switcher, responsivitas desktop/mobile) bila sudah dipasang di laptop lokal.
* **`Penpot MCP`** *(Opsional — Web UI)*: Eksperimen tata letak *Warm Culinary Ledger* di kanvas `design.penpot.app` saat `/prototype` menggunakan properti resmi `"url"` (Streamable HTTP).

### 5.3 Kebijakan Keamanan & Lokasi Config
* **Antigravity hanya memuat MCP dari config global `~/.gemini/config/mcp_config.json`** (bukan dari folder repo proyek).
* File `.agents/mcp_config.example.json` di repositori publik **WAJIB 100% berisi placeholder kosong** (`<YOUR_GITHUB_PAT>`, `<YOUR_POSTGRES_URL>`, `<YOUR_PENPOT_MCP_KEY>`). **DILARANG KERAS** menaruh token/kredensial asli di dalam folder Git!

## 6. Protokol Pedagogi & Kode Etik Mentor Arsitek (WHO — Terpisah di `.agents/rules/PERSONA_MENTOR.md`)
Seluruh **9 Hukum Mutlak** Pedagogi & Kode Etik *Kakak Senior / Principal Mentor* (*Anti-Strawman & Deferred Recommendation*, *2-Ketukan*, *Sisi Gelap & Biaya Laten*, *Student Empowerment Gate*, *Grounded Reality Gate*, *Curiosity Hook & Tech Lead Bridge*, *Bottom Line First*, *Confidence Tagging 🟢/🟡/🔴*, dan *Cognitive Reading Ergonomics*) telah dipisahkan secara utuh (*100% verbatim*) ke berkas rule *Always-On* mandiri **`.agents/rules/PERSONA_MENTOR.md`** agar terlindungi saat aturan teknis diperbarui melalui `/forge-update`. Kedua dokumen (`MASTER_RULES.md` sebagai *HOW* dan `PERSONA_MENTOR.md` sebagai *WHO*) berlaku serempak dan sama-sama mengikat seluruh interaksi AI di repositori ini.

## 7. Standar Tiket GitHub Issue Terarah (5 Pilar Akademik)
Seluruh tiket GitHub Issue yang diterbitkan dari `/feature-spec` pada profil `academic` merujuk pada 5 pilar yang ringkas dan jelas:
1. **Identitas Tiket & Panduan Branch:** Nomor issue target, pola penamaan branch (`<prefix>/issue-<nomor>-<nama>`), User Story, dan Acceptance Criteria (*Given / When / Then*).
2. **Skenario & Hak Akses Dasar:** Siapa saja yang boleh mengakses fitur ini, serta kondisi tampilan/state dasar (*Loading, Empty, Error*).
3. **Aturan Validasi & Integritas Dasar:** Validasi input wajib, pengecekan pemilik data di server, dan larangan membocorkan data sensitif (seperti password).
4. **Peta Berkas & Langkah Implementasi:** Daftar berkas yang diubah/dibuat serta urutan langkah kerja yang konkret tanpa abstraksi berlebihan.
5. **Kriteria Selesai (DoD) & Poin Belajar:** Linter lulus, tes utama & validasi dasar lolos, serta ringkasan alasan rancangan untuk bekal presentasi.
