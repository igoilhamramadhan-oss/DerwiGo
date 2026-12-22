---
trigger: model_decision
description: "Load whenever designing UI layouts, styling CSS/Tailwind/Flutter themes, selecting color tokens, typography, spacing, running /prototype, auditing visual UI quality, or recording Design Decision Records (DDR) for DerwiGo."
---
<!-- forge_meta: version="3.6.0" forged_at="2026-12-21" project="DerwiGo" -->
# DESIGN CONSTITUTION: DerwiGo

> 🎨 **KONSTITUSI VISUAL TUNGGAL PROYEK (TERKALIBRASI FINAL — E0-02)**
> Dokumen ini adalah kembaran `.agents/rules/ARCHITECTURE.md` khusus ranah visual & interaksi. Seluruh perancangan di `/prototype`, penulisan komponen di `/execute`, dan verifikasi di `/review` **WAJIB** tunduk pada 7 pilar di dokumen ini agar seluruh halaman aplikasi memiliki satu jiwa visual yang utuh (*Zero Frankenstein UI & Zero AI Slop*).
>
> **Sumber Token CSS Resmi:** [`docs/design/design-tokens.css`](../../docs/design/design-tokens.css) *(diimpor/disalin ke `frontend/src/styles/design-tokens.css` saat `E1-S1`)*.

---

## 1. Creative North Star & Brand Tone
- **Arah Rasa & Karakter Visual:** **V1 — *Warm Culinary Ledger*** (*Single Theme: Light Mode*). Bayangkan buku catatan dapur modern yang tenang di atas kertas krem hangat—bukan dasbor neon cyberpunk atau template SaaS biru generik. Setiap angka stok, jam kedaluwarsa, dan biaya penyelamatan bahan terbaca tajam dalam sekali pandang oleh juri maupun staf dapur.
- **Tiga Prinsip Emas Visual DerwiGo:**
  1. **Calm Ledger Density:** Informasi padat (3 cabang, 5 langkah SSE, kartu HITL) tetap terasa lapang berkat kontras warna permukaan yang halus (`canvas` → `subtle` → `card`) dan garis tipis (`1px solid #E5DDD0`).
  2. **Honest Urgency:** Warna mencolok hanya muncul untuk makna bisnis nyata—hijau emerald untuk kesegaran/anti-*waste*, terracotta/amber untuk risiko kedaluwarsa & jeda HITL, merah hangat untuk risiko *stockout*/*override*/error.
  3. **Zero-Friction Judge Demo:** Layar utama (`/`) langsung terbaca tanpa login pemblokir, dengan tombol **Aktifkan Sesi Demo (1-Klik)**, sisa kuota `Q1`, dan **Role Switcher** jelas di bilah atas.

---

## 2. Color System & Semantic Tokens *(WCAG AA/AAA Verified)*
> Seluruh nilai hex di bawah telah diverifikasi secara matematis minimal rasio kontras **5,37:1** (melampaui batas WCAG AA `4.5:1` untuk teks normal).

### A. Permukaan & Tinta Netral (Hangat — Dilarang `#000000` atau Abu-abu Dingin)
| Token CSS | Hex | Penggunaan |
| :--- | :--- | :--- |
| `--color-bg-canvas` | `#FAF8F4` | Latar belakang utama seluruh halaman |
| `--color-bg-subtle` | `#F3EFE7` | Header tabel, panel tray *SSE Thought Trace*, bilah info sekunder |
| `--color-bg-card` | `#FFFDF9` | Permukaan kartu cabang, Kartu Keputusan HITL, modal form |
| `--color-bg-inset` | `#ECE6DA` | Jalur *Role Switcher*, *badge* netral, pita *read-only preview* |
| `--color-border-subtle` | `#E5DDD0` | Garis pemisah kartu & baris tabel (*ledger hairline*) |
| `--color-border-strong` | `#CFC4B2` | Tepi input aktif & kartu terfokus |
| `--color-text-primary` | `#1F2420` | Judul, angka KPI, teks utama (**14.87:1** di atas canvas) |
| `--color-text-secondary` | `#4E554F` | Subjudul, label kolom, deskripsi (**7.55:1** di atas card) |
| `--color-text-muted` | `#5D635D` | Timestamp, hint form, teks bantuan (**5.37:1** di atas subtle) |

### B. Aksen Semantik & Status Operasional
| Keluarga Warna | Token Utama | Hex | Rasio Kontras Teks | Makna Bisnis |
| :--- | :--- | :--- | :--- | :--- |
| **Fresh Herb Emerald** | `--color-emerald-600` / `-700` | `#1E6B4B` / `#17543B` | **6.34:1** (putih) / **8.10:1** (`-50`) | Aksi utama (*Approve*), `SAFE`, `RECEIVED`, penghematan anti-*waste* |
| **Warm Amber** | `--color-amber-600` / `-700` | `#A85E10` / `#8A4A0B` | **6.38:1** (`-700` di `-50`) | Jeda `PENDING_APPROVAL`, `WASTE_RISK_WARNING`, stok menipis |
| **Terracotta** | `--color-terracotta-600` / `-700` | `#9B3F1E` / `#8E3B1D` | **6.62:1** (putih) / **6.78:1** (`-50`) | Urgensi umur simpan (`EXPIRING_SOON`), hitung mundur kedaluwarsa |
| **Warm Crimson** | `--color-danger-600` / `-700` | `#9B2C27` / `#7F221E` | **7.43:1** (putih) / **6.88:1** (`-50`) | Risiko *stockout*, konfirmasi `MANUAL_OVERRIDE`, error *timeout* (`Retry`) |
| **Slate Teal** | `--color-info-600` / `-700` | `#246478` / `#1B4D5E` | **8.39:1** (`-700` di `-50`) | `IN_TRANSIT`, `REPLAY_MODE`, indikator aliran SSE aktif |

*Aturan Tema:* DerwiGo mengunci **Light Mode tunggal (`Warm Culinary Ledger`)**. Tidak ada *toggle Dark Mode* pada MVP agar konsistensi warna kertas & kontras presentasi proyektor juri selalu terjamin.

---

## 3. Typography & Numeric Hierarchy
- **Display / Headings:** `'Plus Jakarta Sans', 'Inter', system-ui, -apple-system, sans-serif` (tegas, ramah, tidak kaku).
- **Body & UI Labels:** `'Inter', system-ui, -apple-system, sans-serif` (keterbacaan tinggi pada tabel & form padat).
- **Monospace / Identifiers:** `'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace` (untuk `batch_id`, UUID *Idempotency Key*, `snapshot_timestamp`, dan payload JSON tool).
- **Hukum `tabular-nums` (Wajib):** Seluruh angka stok (`kg`/`L`/`pcs`), sisa jam kedaluwarsa, nominal rupiah (`Rp`), kuantitas MOQ, dan *cooldown* kuota **WAJIB** menggunakan class `.ledger-tabular` (`font-variant-numeric: tabular-nums`) agar kolom tabel dan animasi angka tidak bergeser (*zero layout jitter*).
- **Skala Tipografi Terkunci:** `12px` (`xs`, batas minimum badge/caption) → `14px` (`sm`, sel tabel) → `15px` (`base`, teks body) → `18px` (`lg`, judul kartu) → `22px` (`xl`, judul section) → `28px` (`2xl`, judul halaman) → `36px` (`3xl`, angka KPI utama).

---

## 4. Spatial Rhythm, Layout & Breakpoints
- **Grid Dasar:** Ritme kelipatan `4px` (mikro) dan `8px` (jarak kartu/section); lebar kontainer maksimum `--container-max: 90rem` (`1440px`).
- **Tinggi Bilah Atas (Sticky Topbar):** `--topbar-height: 4rem` (`64px`) berisi: Logo **DerwiGo**, 4 menu ringkas (`Komando /`, `Inventaris /inventory`, `Logistik /logistics`, `Audit /audit-logs`), sakelar ***Role Switcher*** (*Manajer Operasional ↔ Kepala Dapur Cabang A/B/C*), indikator kuota `Q1` / `REPLAY_MODE`, dan tombol **Aktifkan Sesi Demo (1-Klik)**.
- **Anatomi Layar Komando `/` (*One-Take Demo Split View*):**
  - Desktop (`≥ 1024px`):
    - Baris atas: 3 **Kartu Kesehatan Stok Cabang** sejajar (`grid-cols-3`, `gap-4`).
    - Baris utama: **Split-View 2 kolom** (`12` grid: kiri `5` kolom = **What-If Simulator** + tombol **Reset** + **SSE *Agent Thought Trace***; kanan `7` kolom = **Kartu Keputusan HITL** sticky & perbandingan biaya transfer FEFO vs beli pemasok).
  - Tablet (`768px–1023px`) & Mobile (`375px–767px`): Tumpuk vertikal rapi dengan urutan prioritas **Pita Demo/Kuota → Kartu Keputusan HITL (bila aktif) → What-If Simulator → Thought Trace → Kartu 3 Cabang**.
- **Radius & Elevasi (*Border-First Ledger*):**
  - Kartu utama memakai `border: 1px solid var(--color-border-subtle)`, `radius: 12px`, dan bayangan sangat tipis `--shadow-card` (hindari *drop shadow* tebal atau efek *glassmorphism*).
  - Tinggi kontrol interaktif standar `40px` (`--control-height-md`), dan `44px` (`--control-height-lg`) untuk tombol aksi utama di mobile.

---

## 5. Signature Components & 8 Locked Status Badges
1. **Kartu Kesehatan Cabang:** Menampilkan nama cabang, rasio stok aman (`SAFE` / `EXPIRING_SOON`), *batch* terdekat kedaluwarsa (`tabular-nums`), dan tombol pintas ke `/inventory?branch_id=...`.
2. **Panel *SSE Agent Thought Trace*:** Menampilkan 5 tahap berurutan (`audit_inventory_and_pos` → `evaluate_internal_transfer` → `compare_supplier_catalog` → `calculate_shelf_life_procurement` → `stage_operational_drafts`) dengan indikator status per langkah (*menunggu*, *berjalan*, *selesai*, *gagal + tombol Retry*).
3. **Kartu Keputusan HITL (`PENDING_APPROVAL`):** Satu-satunya titik aksi berisiko. Menampilkan perbandingan **Transfer FEFO Internal** vs **PO Pemasok Cadangan**, `snapshot_timestamp`, peringatan `WASTE_RISK_WARNING` (bila relevan), serta 3 tombol eksplisit: **Approve** (emerald), **Edit & Approve** (amber/crimson inline editor + konfirmasi `MANUAL_OVERRIDE`), dan **Reject** (outline + input alasan koreksi, sisa kesempatan `X/2`).
4. **8 *Status Badge* Terkunci** *(selalu teks uppercase pendek + titik/ikon + kontras terverifikasi di `design-tokens.css`)*:
   - `SAFE` (`--badge-safe-*`)
   - `EXPIRING_SOON` (`--badge-expiring-*`)
   - `PENDING_APPROVAL` (`--badge-pending-*`)
   - `IN_TRANSIT` (`--badge-transit-*`)
   - `RECEIVED` (`--badge-received-*`)
   - `MANUAL_OVERRIDE` (`--badge-override-*`)
   - `WASTE_RISK_WARNING` (`--badge-waste-*`)
   - `REPLAY_MODE` (`--badge-replay-*`)

---

## 6. Motion, Accessibility & Copywriting Tone
- **Motion Terkendali:** Durasi transisi `150ms–220ms` (`--ease-standard`); baris baru di *SSE Thought Trace* masuk halus tanpa lompatan layar; hormati `@media (prefers-reduced-motion: reduce)`.
- **Aksesibilitas Wajib:**
  - Wajib `focus-visible` ring (`--color-border-focus`) pada semua elemen interaktif; dilarang menulis `outline-none` tanpa pengganti.
  - Pada mode *read-only preview*, tombol mutasi tetap terlihat dalam state `disabled` jelas disertai pesan ramah cara mengaktifkan **Sesi Demo (1-Klik)**.
  - Setiap ikon-only button wajib memiliki `aria-label`.
- **Anti-Slop Copywriting (Bahasa Indonesia Membumi):**
  - Gunakan label tombol spesifik: *"Aktifkan Sesi Demo (1-Klik)"*, *"Jalankan Simulasi Lonjakan"*, *"Konfirmasi Barang Diterima"*, *"Reset Data Simulasi"*.
  - Dilarang teks palsu (`Lorem Ipsum`, `John Doe`), klaim brosur kosong (*"revolusioner"*, *"ekosistem mulus"*), atau membocorkan istilah internal ke UI (misal jangan tulis `"(angka tabular)"` di layar).

---

## 7. Anti-Pattern Guardrails & 5 Required UI States
Setiap layar (`/`, `/inventory`, `/logistics`, `/audit-logs`) dan komponen data **WAJIB** dirancang untuk 5 state:
1. **Default:** Data sintetis tampil rapi dengan badge semantik dan angka sejajar.
2. **Loading:** *Skeleton* krem halus (`#ECE6DA`) tanpa pergeseran tinggi kartu (*zero CLS*).
3. **Empty:** Pesan konkret + tombol aksi (mis. *"Belum ada tiket transfer yang sedang dikirim. Jalankan skenario What-If di layar Komando untuk melihat rekomendasi agen."*).
4. **Error / Timeout:** Kotak crimson lembut (`--color-danger-50`) dengan alasan manusiawi dan tombol **Retry** dari *checkpoint* DB terakhir.
5. **Focus / Disabled:** Status *focus-visible* tajam & penjelasan jelas saat *read-only preview* atau *cooldown* 10 detik kuota `Q1` aktif.

**Larangan Keras (*Zero Frankenstein UI*):**
- Dilarang menggunakan hex warna di luar `design-tokens.css` secara sembarangan (misal menaruh `bg-blue-600` atau `bg-purple-500` acak).
- Dilarang mencampur gaya kartu bersudut tajam dengan kartu super bulat di halaman yang sama.
- Dilarang menambahkan library UI berat baru tanpa mencatat **DDR** di bawah ini.

---

## 8. Protokol Perubahan Desain (Design Decision Records / DDR)
Dokumen ini telah dikalibrasi tuntas pada **Epik 0 (`E0-02` — Pra-Sprint Bootstrap)**. Jika di tengah pengembangan tim menyepakati perubahan besar pada palet warna, pasangan font, atau anatomi komponen inti, AI dan UI Lead **WAJIB** mencatatnya sebagai entri DDR di bawah ini (dilarang mengubah gaya visual secara sepihak di satu halaman saja!):

```markdown
### [DDR-YYYY-MM-DD]: <Judul Perubahan Visual>
- **Status:** [Disahkan / Digantikan]
- **Alasan Perubahan:** <Mengapa penyesuaian visual ini dibutuhkan?>
- **Keputusan Token / Aturan Baru:** <Rincian perubahan palet/font/radius>
- **Komponen Terdampak:** <Daftar berkas/halaman yang diselaraskan>
```

<!-- DDR_LOG_START -->
### [DDR-2026-12-22]: Kalibrasi Final Token & 7 Pilar Warm Culinary Ledger (E0-02)
- **Status:** Disahkan
- **Alasan Perubahan:** Menetapkan sistem token CSS matematis yang terverifikasi kontras WCAG AA/AAA sebelum pengembangan UI Epik 1 dimulai agar seluruh tim FE mengacu pada satu sumber kebenaran.
- **Keputusan Token / Aturan Baru:** Mengunci palet *Warm Culinary Ledger* (Light Mode tunggal) di `docs/design/design-tokens.css` dengan primary Fresh Herb Emerald (`#1E6B4B`), surface Warm Paper (`#FAF8F4` / `#FFFDF9`), ink Espresso Charcoal (`#1F2420`), serta pasangan font `Plus Jakarta Sans` + `Inter` + `JetBrains Mono` (`tabular-nums`). Mengganti default script `design_token_generator.py` yang bernuansa dingin/maroon agar selaras dengan identitas kuliner segar.
- **Komponen Terdampak:** `.agents/rules/DESIGN.md`, `docs/design/design-tokens.css`, seluruh halaman MVP (`/`, `/inventory`, `/logistics`, `/audit-logs`) pada Epik 1–3.
<!-- DDR_LOG_END -->
