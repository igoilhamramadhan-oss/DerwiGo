---
trigger: model_decision
description: "Load whenever designing features, modifying core/database/auth/API/state architecture, checking system actors or third-party integrations, or recording Architecture Decision Records (ADR) for DerwiGo."
---
<!-- forge_meta: version="3.6.0" forged_at="2026-12-21" project="DerwiGo" -->
# ARCHITECTURE BLUEPRINT: DerwiGo

> Dokumen ini memetakan rancangan makro sistem. Seluruh tiket dan fitur yang digarap melalui `/feature-spec` wajib berkiblat pada fondasi arsitektur di dokumen ini.

## 1. Peta Aktor & Peran (Role-Based Access)
1) Pengunjung Publik / Juri / Voter: masuk langsung ke mode read-only preview tanpa layar login pemblokir, lalu dapat mengaktifkan sesi demo dengan 1 klik. 2) Manajer Operasional / Purchasing (Primary User & HITL Approver): mengelola Master Data (CRUD Cabang, Bahan Baku, Pemasok), memicu What-If Simulator atau POS manual, memantau SSE Thought Trace, serta memutuskan Approve, Edit & Approve (MANUAL_OVERRIDE), atau Reject (maks 2x). 3) Kepala Dapur Cabang (Simulasi via Role Switcher di header): fokus otomatis ke /logistics cabang terpilih untuk mengonfirmasi penerimaan tiket transfer (IN_TRANSIT -> RECEIVED). 4) Agen AI Pengadaan (System Actor): mengeksekusi 5 tool deterministik dan berhenti wajib di status PENDING_APPROVAL. 5) Pemasok Utama & Cadangan (Mock API & Webhook eksternal).

## 2. Desain Sistem & Infrastruktur
- **Pendekatan Arsitektur:** Single-App Web dengan arsitektur Decoupled FE/BE (React Vite SPA <-> Python FastAPI REST + SSE API <-> PostgreSQL) dan Built-in Simulator (tanpa aplikasi kasir POS, layar dapur, atau portal pemasok terpisah). Profil rigor_tier adalah 'academic' (kode konkret, linear, mudah dijelaskan saat Tanya Jawab Final 25%) dengan 3 pengecualian sadar lomba versi ringkas (4A): SSE Agent Thought Trace, Pre-Flight State Check (ambang kritis 12 jam), dan Idempotency Key UUID pada pengiriman PO.
- **Pola Komunikasi (FE/BE):** Frontend React (Vite + TS) murni menangani UI, navigasi 4 menu (/, /inventory, /logistics, /audit-logs), Role Switcher, streaming SSE client, dan state tampilan tanpa pernah menyimpan Gemini API Key atau logika kalkulasi stok sensitif. Backend Python FastAPI menjadi sumber kebenaran tunggal atas seluruh kalkulasi deterministik FEFO/MOQ, orkestrasi Gemini Tool Calling, validasi Pydantic, batas kuota Q1, akses PostgreSQL, dan Mock API/Webhook pemasok. Kontrak disinkronkan melalui /openapi.json bawaan FastAPI ke docs/api/openapi.json.

## 3. Lapisan Keamanan & Autentikasi
Sesuai ketentuan Guidebook (akses juri & voter tanpa hambatan login) sekaligus menjaga kuota API Gemini: halaman / langsung terbuka dalam mode read-only preview, sedangkan mutasi & pemanggilan Agen AI memerlukan sesi Demo 1-Klik aktif (kredensial demo tertulis di UI & README). Seluruh rahasia (GEMINI_API_KEY, DATABASE_URL, GitHub PAT) wajib berada di environment variable lokal/hosting dan .gitignore (repositori GitHub wajib publik). Input divalidasi ketat dengan Pydantic di backend; penghapusan Master Data yang terikat batch aktif/IN_TRANSIT/PENDING_APPROVAL ditahan aman.

## 4. Penanganan Celah Bisnis & Edge Cases
1) Akses Juri vs Kuota Gemini (1B+ & Q1): read-only preview + aktivasi Demo 1-Klik, batas 5 run agen/sesi browser (cooldown 10 detik) dan 40 run live/hari global sebelum otomatis beralih ke Mode Cadangan Replay. 2) Otoritas Edit & Reject HITL (2A): Edit & Approve berisiko tetap diizinkan setelah konfirmasi peringatan merah dengan cap MANUAL_OVERRIDE di Audit Log; Reject memicu re-plan maksimal 2 kali sebelum form manual. 3) Prioritas Anti-Waste FEFO (3A): transfer internal FEFO selalu didahulukan selama safety stock pengirim aman, umur simpan cukup, dan ongkos kirim < nilai bahan yang diselamatkan. 4) Academic Hybrid (4A): pertahankan SSE, Pre-Flight Check 12 jam, dan Idempotency Key UUID versi ringkas. 5) CRUD Master Data penuh di UI (1B) di atas seeder baseline awal dengan proteksi hapus referensial. 6) Reset Data Simulasi (2A) mereset stok, POS, antrean HITL, tiket, dan Audit Log simulasi ke kondisi awal bersih.

*(Catatan Sumber Kebenaran Bisnis: Rincian lengkap aturan bisnis `RULE-N`, kamus istilah `Glossary`, `User Journeys (UJ-N)`, batas `Non-Goals`, dan log revisi bisnis `BDR` hidup di berkas **`PRD.md`** di root proyek—dokumen ini fokus pada arsitektur teknis & ADR.)*

## 5. Integrasi Eksternal & Layanan Pihak Ketiga
Hosting Frontend: Vercel (React Vite static build). Hosting Backend: Railway atau Render (Python FastAPI dengan dukungan koneksi panjang SSE). Database: PostgreSQL cloud persisten (Supabase atau Neon) agar data tidak hilang saat restart container. AI Provider: Google Gemini API melalui SDK resmi google-genai (function/tool calling). External Supplier: disimulasikan secara internal sebagai rute Mock API & Mock Webhook deterministik. Source Control: GitHub publik (syarat wajib lomba) + GitHub Issues/PR.

## 6. Protokol Perubahan Arsitektur (Architecture Decision Records / ADR)
Dokumen ini bukan artefak statis mati. Jika dalam perjalanan pengembangan terjadi perubahan arsitektur fundamental (misal penggantian library/framework, perubahan pola state management, migrasi autentikasi, atau penambahan integrasi infrastruktur baru), tim dan AI **WAJIB** mencatatnya dalam bentuk ADR di bagian bawah dokumen ini.

AI dan Developer **DILARANG KERAS** merombak arsitektur sistem secara diam-diam tanpa mencatat riwayat keputusan ADR!

### Format Entri ADR:
Setiap keputusan arsitektur baru dicatat secara berurutan kronologis menggunakan format baku:

```markdown
### [ADR-YYYY-MM-DD]: <Judul Keputusan Singkat>
- **Status:** [Disahkan / Digantikan]
- **Konteks & Masalah:** <Mengapa perubahan ini diperlukan?>
- **Pilihan yang Dipertimbangkan:** <Daftar opsi yang dievaluasi beserta trade-off-nya>
- **Keputusan:** <Solusi yang dipilih dan disahkan oleh Tech Lead>
- **Konsekuensi & Dampak:** <Dampak positif, harga teknis/trade-off, dan area berkas yang terdampak>
```

<!-- ADR_LOG_START -->
<!-- Catatan: Entri ADR baru ditambahkan tepat di bawah baris ini oleh tim saat evolusi sistem berlangsung. -->
<!-- ADR_LOG_END -->

