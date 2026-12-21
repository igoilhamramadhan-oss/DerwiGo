---
title: "DerwiGo — Agen Mitigasi Risiko Stok & Pengadaan Bahan Baku Kuliner Multi-Cabang"
template: prd
version: 1.1.0
status: draft
created: "2026-12-16"
updated: "2026-12-16"
team: "Silahkan Langkah Pertamanya"
lead: "Igo Ilham Ramadhan"
---

# Product Requirements Document (PRD) — DerwiGo

> **Identitas Tim Lomba (Tech League 2026 — Cabang Software Development):**  
> **Produk:** `DerwiGo` | **Tim:** `Silahkan Langkah Pertamanya` | **Ketua Tim:** `Igo Ilham Ramadhan`

## Table of Contents
1. [Document Purpose](#document-purpose)
2. [Vision](#vision)
3. [Users and Journeys](#users-and-journeys)
4. [Glossary](#glossary)
5. [Features and Requirements](#features-and-requirements)
6. [Rules](#rules)
7. [Non-Goals & MVP Scope](#non-goals--mvp-scope)
8. [AI Behavior and Evaluation](#ai-behavior-and-evaluation)
9. [Decisions](#decisions)
10. [Open Questions](#open-questions)
11. [Business Decision & Revision Log (BDR)](#business-decision--revision-log-bdr)

---

## Document Purpose
Dokumen ini menjadi sumber kebenaran tunggal (*Single Source of Truth*) atas visi produk, aktor, perjalanan pengguna, aturan bisnis (`RULE-N`), kebutuhan fungsional (`FR-N`), serta batasan ruang lingkup MVP untuk tim pengembang pada kompetisi **Tech League 2026 — Cabang Software Development** (tenggat Preliminary **6 Januari 2027, 23.59 WIB**), merujuk pada *Guidebook Tech League 2026* dan dokumen arsitektur sistem `v3`.

* **Sumber Kebenaran Arsitektur Teknis & Stack:** [`.agents/rules/ARCHITECTURE.md`](./.agents/rules/ARCHITECTURE.md) *(dibuat pada Tahap 5)*
* **Sumber Kebenaran Peta Jalan Pengembangan & Epik:** [`ROADMAP.md`](./ROADMAP.md) *(diterbitkan pada Fase 2.4b)*
* **Sumber Kebenaran Sistem Desain Visual (*Warm Culinary Ledger*):** [`.agents/rules/DESIGN.md`](./.agents/rules/DESIGN.md) *(dibuat pada Tahap 5)*

---

## Vision
Bisnis kuliner multi-cabang yang mengandalkan bahan baku segar berumur simpan pendek (2–5 hari) sering terjebak dalam dilema ganda: satu cabang mengalami kekosongan stok (*stockout*) saat jam sibuk, sementara cabang lain justru membuang bahan serupa karena melewati tanggal kedaluwarsa (*food waste*). Proses pengecekan stok, perhitungan laju konsumsi (*burn rate*), dan pemilihan pemasok yang dilakukan secara manual lambat merespons lonjakan permintaan atau keterlambatan kiriman.

Aplikasi web terintegrasi ini menghadirkan **Agen AI Mitigasi Risiko Stok & Pengadaan** yang bekerja secara proaktif (*event-driven*), memecah persoalan stok menjadi langkah kalkulasi deterministik (*tool calling*), namun tetap menempatkan manusia sebagai pengambil keputusan akhir melalui gerbang **Human-in-the-Loop (HITL)**. Dengan memprioritaskan penyelamatan bahan lewat transfer antar-cabang (*First Expired, First Out* / FEFO) sebelum memesan ke pemasok cadangan, sistem melindungi omzet operasional sekaligus menekan pemborosan pangan secara transparan dan dapat diaudit.

---

## Users and Journeys

### Aktor Sistem
| Aktor | Tipe | Wewenang & Peran Utama |
| :--- | :--- | :--- |
| **Pengunjung Publik / Juri / *Voter*** | Manusia (*Preview*) | Melihat dasbor dalam mode baca (*read-only preview*) saat membuka tautan, serta mengaktifkan Sesi Demo 1-Klik untuk menguji aplikasi. |
| **Manajer Operasional / Purchasing** | Manusia (*Primary User* & HITL Approver) | Memantau kesehatan stok 3 cabang, mengelola data master (Cabang, Bahan Baku, Pemasok), menjalankan *What-If Simulator* atau input POS manual, memantau *Agent Thought Trace*, serta memberi keputusan **Approve**, **Edit & Approve**, atau **Reject** pada Kartu Keputusan HITL. |
| **Kepala Dapur Cabang** | Manusia (*Simulasi via Role Switcher*) | Mengubah sudut pandang dasbor lewat *Role Switcher* untuk melihat tiket transfer internal (`batch_id` FEFO) cabangnya dan menekan konfirmasi penerimaan barang (`IN_TRANSIT` → `RECEIVED`). |
| **Agen AI Pengadaan** | Sistem Otonom (*Gemini Tool Calling*) | Berjalan otomatis saat ada pemicu stok/simulasi, mengeksekusi 5 *tool* terprogram secara berurutan (SSE *Thought Trace*), dan berhenti wajib di status `PENDING_APPROVAL`. |
| **Pemasok Utama & Cadangan** | Sistem Eksternal (*Mock API & Webhook*) | Menyediakan katalog harga kontrak/darurat, batas *Minimum Order Quantity* (MOQ), estimasi *lead time*, serta menerima *webhook* Purchase Order (PO) secara idempoten. |

### Alur Bisnis *End-to-End*
```mermaid
flowchart LR
  A["What-If / Event Stok"] --> B["Agen AI: 5 Tool & Hitung FEFO"]
  B --> C["Jeda HITL: Kartu Keputusan"]
  C -->|"Approve / Edit"| D["Pre-Flight State Check"]
  C -->|"Reject (Maks 2x)"| B
  D -->|"Valid"| E["Kirim PO & Tiket Transfer"]
  E -->|"Role Switcher Dapur"| F["Konfirmasi Barang Diterima"]
```

### User Journeys (`UJ-N`)

* **UJ-1 — Pengunjung Publik & Juri Mengakses Mode *Preview* dan Mengaktifkan Demo:**
  Pengunjung atau juri membuka URL aplikasi tanpa terhalang form login yang memblokir layar. Sistem langsung menampilkan dasbor *Warm Culinary Ledger* dalam mode *read-only preview* beserta keterangan kredensial akun demo. Pengunjung menekan tombol **"Aktifkan Sesi Demo (1-Klik)"** di bagian atas layar untuk membuka hak pemicu simulator dalam batas kuota sesi yang tersedia (mengakomodasi `FR-01`, `FR-02`, `FR-13`).

* **UJ-2 — Manajer Menjalankan Simulasi, Meninjau *Thought Trace*, dan Memberi Otorisasi HITL:**
  Setelah sesi demo aktif, Manajer menekan skenario instan pada panel **What-If Simulator** (misal lonjakan permintaan Cabang A + keterlambatan pemasok utama + surplus Cabang B) atau menyuntikkan transaksi POS di `/inventory`. Agen AI langsung memproses 5 *tool* dan mengalirkan jejak penalarannya secara *real-time* melalui SSE **Agent Thought Trace**, lalu berhenti di **Kartu Keputusan HITL** (`PENDING_APPROVAL`). Manajer memilih **Approve** (atau **Edit & Approve** bila menyesuaikan kuantitas/pemasok, atau **Reject** dengan catatan koreksi). Setelah **Pre-Flight State Check** tervalidasi, sistem menerbitkan PO ke *Mock Webhook* pemasok dengan *Idempotency Key* dan membuat tiket transfer `IN_TRANSIT`, lalu mencatat semuanya ke Audit Log (`FR-03` s.d. `FR-09`, `FR-12`).

* **UJ-3 — Kepala Dapur Mengonfirmasi Penerimaan Transfer Internal:**
  Melalui sakelar **Role Switcher** di header dasbor, pengguna berpindah dari sudut pandang **Manajer Operasional** ke **Kepala Dapur Cabang**. Tampilan otomatis berfokus ke `/logistics` sesuai cabang terpilih, menampilkan tiket transfer berstatus `IN_TRANSIT` lengkap dengan `batch_id` FEFO yang dikunci. Kepala Dapur menekan **"Konfirmasi Barang Diterima"**, status berubah menjadi `RECEIVED`, stok cabang bertambah, dan riwayat tersimpan di Audit Log (`FR-10`, `FR-11`, `FR-12`).

---

## Glossary
* **Batch Stok (`batch_id`):** Unit penyimpanan bahan baku segar per kedatangan yang memiliki jumlah sisa dan tanggal/jam kedaluwarsa spesifik (umur simpan 2–5 hari).
* **FEFO (*First Expired, First Out*):** Strategi pengeluaran atau transfer stok yang selalu mendahulukan *batch* dengan sisa umur simpan paling pendek agar tidak terbuang busuk.
* **Burn Rate:** Laju konsumsi bahan baku per satuan waktu (per jam/hari) yang dihitung dari riwayat transaksi penjualan POS cabang.
* **Safety Stock:** Ambang batas minimum stok aman yang harus dijaga pada setiap cabang sebelum memicu status rawan *stockout*.
* **Net Deficit:** Kekurangan bersih stok cabang terdampak setelah memperhitungkan stok berjalan dan potensi pasokan dari transfer internal yang layak.
* **MOQ (*Minimum Order Quantity*):** Jumlah pembelian minimal yang disyaratkan oleh suatu pemasok pada katalog *Mock API*.
* **What-If Simulator:** Panel kendali bawaan di layar utama untuk menyuntikkan skenario krisis stok/lonjakan transaksi sintetis secara instan serta tombol **Reset Data Simulasi**.
* **Agent Thought Trace:** Panel aliran *real-time* (*Server-Sent Events* / SSE) yang menampilkan tahapan penalaran agen dan pemanggilan 5 *tool* secara transparan.
* **HITL Interrupt (`PENDING_APPROVAL`):** Status jeda persisten di database tempat eksekusi agen berhenti total menunggu otorisasi manusia pada **Kartu Keputusan**.
* **`MANUAL_OVERRIDE`:** Label penanda pada Audit Log ketika Manajer tetap mengesahkan perubahan kuantitas/pemasok di *Edit & Approve* meski melewati batas peringatan risiko.
* **Pre-Flight State Check (`snapshot_timestamp`):** Validasi ulang kondisi stok dan sisa umur simpan tepat saat tombol *Approve* ditekan untuk memastikan data tidak basi sejak draf dibuat.
* **Idempotency Key (UUID):** Kunci unik pada setiap pengiriman PO ke *Mock Webhook* pemasok untuk mencegah transaksi ganda akibat klik berulang atau *retry*.
* **Mode Cadangan *Replay*:** Mekanisme darurat otomatis yang memutar jejak penalaran terstruktur tersimpan ketika kuota harian API Gemini terlampaui agar demonstrasi publik tetap berjalan.

---

## Features and Requirements

### Inventaris Layar Terkunci (4 Area Navigasi Ringkas)
1. **`/` — Layar Komando Terpadu:** Mode *read-only preview* + aktivasi **Akun Demo 1-Klik**, kartu kesehatan stok 3 cabang, panel **What-If Simulator & Reset**, aliran **SSE *Agent Thought Trace***, indikator kuota/mode *replay*, serta **Kartu Keputusan HITL**.
2. **`/inventory` — Inventaris *Batch* FEFO, POS, & Master Data:** Tabel detail `batch_id` dan kedaluwarsa per cabang, riwayat penjualan POS + form input simulasi penjualan manual, katalog 3 Pemasok (*Mock API*), serta **form CRUD Master Data** (Cabang, Katalog Bahan Baku, & Pemasok).
3. **`/logistics` — Instruksi Transfer & Logistik Dapur:** Daftar tiket transfer internal (`batch_id` terkunci) dan PO pemasok; fokus otomatis saat *Role Switcher* diubah ke **Kepala Dapur Cabang** dengan tombol *"Konfirmasi Barang Diterima"*.
4. **`/audit-logs` — Jejak Audit & Kepatuhan:** Riwayat kronologis keputusan agen, `snapshot_timestamp` *Pre-Flight Check*, status *Approve* / `MANUAL_OVERRIDE` / *Reject*, serta `Idempotency Key` PO.

### Functional Requirements (`FR-N`)
* **FR-01 (Akses Preview & Demo 1-Klik):** Pengunjung publik dapat langsung melihat dasbor `/` dalam mode *read-only preview* tanpa form login pemblokir, dan dapat mengaktifkan sesi demo penuh dengan 1 klik tombol aktivasi (disertai kredensial demo tertulis).
* **FR-02 (Navigasi & *Role Switcher*):** Pengguna demo dapat bernavigasi antar 4 menu (`/`, `/inventory`, `/logistics`, `/audit-logs`) dan mengganti sudut pandang lewat sakelar *Role Switcher* (Manajer Operasional ↔ Kepala Dapur Cabang A/B/C), di mana mode Kepala Dapur memfokuskan layar pada tiket logistik cabang terkait.
* **FR-03 (Data Sintetis & Reset Simulasi):** Manajer dapat melihat data sintetis 3 cabang, 5–8 bahan baku segar per `batch_id`, dan 3 pemasok (*Mock API*), serta dapat menekan tombol **Reset Data Simulasi** untuk mengembalikan stok, log POS, antrean HITL, tiket logistik, dan Audit Log ke kondisi awal bersih.
* **FR-04 (Pemicu *Event-Driven* & *What-If Simulator*):** Manajer dapat memicu evaluasi agen secara instan lewat tombol skenario preset *What-If Simulator* di `/` maupun lewat form simulasi transaksi penjualan POS manual di `/inventory`.
* **FR-05 (Orkestrasi 5 Tool Deterministik & SSE *Thought Trace*):** Sistem dapat menjalankan agen AI berbasis Gemini *tool calling* untuk memanggil 5 *tool* (`audit_inventory_and_pos`, `evaluate_internal_transfer`, `compare_supplier_catalog`, `calculate_shelf_life_procurement`, `stage_operational_drafts`) dan mengalirkan setiap langkahnya secara *real-time* via SSE ke panel *Agent Thought Trace*.
* **FR-06 (Kalkulasi FEFO & Batas Umur Simpan vs MOQ):** Sistem dapat memprioritaskan transfer internal berurutan FEFO (`RULE-04`) sebelum menghitung *net deficit* ke pemasok cadangan dengan membatasi volume beli sesuai kapasitas konsumsi sebelum kedaluwarsa dan memicu `WASTE_RISK_WARNING` bila terpaksa mengambil MOQ berlebih (`RULE-05`).
* **FR-07 (Jeda HITL & *Approve*):** Sistem dapat menghentikan alur agen di status `PENDING_APPROVAL` dan menampilkan Kartu Keputusan (ringkasan risiko *stockout*, perbandingan biaya, dan lencana peringatan) agar Manajer dapat menekan **Approve**.
* **FR-08 (*Edit & Approve* + *Reject Re-Planning*):** Manajer dapat melakukan ubah angka/pemasok secara *inline* lewat **Edit & Approve** (dengan peringatan risiko & cap `MANUAL_OVERRIDE` sesuai `RULE-07`), atau menekan **Reject** disertai catatan koreksi untuk memicu *re-planning* agen maksimal 2 kali (`RULE-08`).
* **FR-09 (*Pre-Flight State Check* & Eksekusi Idempoten):** Tepat saat otorisasi ditekan, sistem wajib memvalidasi `snapshot_timestamp` dan kelayakan umur simpan *batch* (`RULE-09`), mengirim PO ke *Mock Webhook* pemasok menggunakan **Idempotency Key (UUID)** (`RULE-10`), serta menerbitkan tiket transfer internal berstatus `IN_TRANSIT`.
* **FR-10 (Pemulihan Kegagalan / *Retry*):** Apabila pemanggilan API Gemini atau *Mock Webhook* mengalami *timeout*, sistem menyimpan status eksekusi terakhir di database dan menyediakan tombol **Retry** agar Manajer dapat melanjutkan proses dari titik terakhir.
* **FR-11 (Konfirmasi Logistik Kepala Dapur):** Saat *Role Switcher* berada pada mode Kepala Dapur Cabang, pengguna dapat menekan tombol **"Konfirmasi Barang Diterima"** pada tiket berstatus `IN_TRANSIT` sehingga status berubah menjadi `RECEIVED` dan stok *batch* cabang penerima bertambah.
* **FR-12 (Jejak Audit Permanen):** Sistem dapat mencatat seluruh peristiwa persetujuan, `MANUAL_OVERRIDE`, alasan *Reject*, `snapshot_timestamp`, dan `Idempotency Key` secara kronologis serta menampilkannya di `/audit-logs`.
* **FR-13 (Pembatas Kuota Demo & Mode Cadangan *Replay*):** Sistem dapat membatasi panggilan API Gemini maksimal **5 *run* agen per sesi *browser*** (jeda *cooldown* 10 detik antar pemicu) serta **40 *run* harian global** (`Q1`), menampilkan sisa kuota secara transparan, dan otomatis beralih ke **Mode Cadangan *Replay*** ketika kuota tercapai agar demonstrasi publik tetap berjalan.
* **FR-14 (Inventaris & Katalog Pemasok):** Manajer dapat meninjau tabel *batch* FEFO per cabang, log penjualan POS sintetis, serta daftar pemasok (*Mock API* beserta harga, MOQ, dan *lead time*) pada halaman `/inventory`.
* **FR-15 (CRUD Master Data Cabang, Bahan, & Pemasok):** Manajer Operasional dapat menambah, mengedit, dan menghapus data **Cabang**, **Katalog Bahan Baku**, dan **Pemasok (*Mock API*)** melalui form antarmuka web di `/inventory`, dengan validasi penolakan hapus bila entitas masih terikat pada *batch* aktif, antrean `PENDING_APPROVAL`, atau tiket `IN_TRANSIT` (`RULE-11`).

---

## Rules
* **RULE-01 (Single-App + Built-in Simulator):** Seluruh fungsi aplikasi dibangun sebagai satu aplikasi web terpadu; tim dilarang membuat aplikasi kasir (POS), aplikasi dapur terpisah, atau portal pemasok eksternal terpisah.
* **RULE-02 (Akses Publik *Preview* & Demo 1-Klik):** Aplikasi wajib langsung terbuka dalam mode *read-only preview* tanpa dinding login pemblokir agar memenuhi akses juri dan *voter* QR Code hingga 19 Januari 2027, disertai aktivasi demo 1-klik dan kredensial demo tertulis.
* **RULE-03 (Perlindungan Kuota Gemini `Q1`):** Panggilan API Gemini hanya diizinkan pada sesi demo aktif dengan batas maksimal **5 *run* per sesi *browser*** (*cooldown* 10 detik antar *run*) dan **40 *run* harian global**; jika batas harian tercapai, sistem wajib beralih mulus ke Mode Cadangan *Replay* dengan notifikasi status yang jelas.
* **RULE-04 (Prioritas Anti-*Waste* FEFO):** Transfer internal antar-cabang dengan urutan *batch* tercepat kedaluwarsa (FEFO) wajib diprioritaskan sebelum membeli ke pemasok, selama stok cabang pengirim tetap di atas *safety stock*, sisa umur simpan mencukupi waktu tempuh + konsumsi, dan biaya transfer lebih rendah dari nilai bahan yang diselamatkan.
* **RULE-05 (Batas Umur Simpan vs MOQ):** Pembelian ke pemasok wajib dibatasi oleh kapasitas konsumsi sebelum bahan kedaluwarsa. Jika `Kebutuhan Bersih < MOQ`, pilih pemasok tanpa MOQ; jika tidak tersedia, pilih pemasok dengan MOQ terkecil dan aktifkan peringatan `WASTE_RISK_WARNING`.
* **RULE-06 (Jeda Wajib HITL):** Agen dilarang mengeksekusi PO maupun menerbitkan tiket transfer sebelum draf berstatus `PENDING_APPROVAL` memperoleh persetujuan eksplisit Manajer.
* **RULE-07 (Otoritas *Edit & Approve*):** Jika angka ubahan Manajer memicu risiko *waste* atau melebihi anggaran, sistem wajib memunculkan konfirmasi peringatan keras namun tetap mengizinkan eksekusi dengan cap `MANUAL_OVERRIDE` pada Audit Log.
* **RULE-08 (Batas *Reject & Re-Plan*):** Penolakan (*Reject*) disertai catatan koreksi memicu perencanaan ulang agen maksimal **2 kali** per kasus; pada penolakan ke-3, sistem membuka penyesuaian manual bagi Manajer agar tidak terjadi pengulangan tanpa batas.
* **RULE-09 (*Pre-Flight State Check*):** Saat *Approve* ditekan, sistem wajib memeriksa selisih dari `snapshot_timestamp` dan memastikan *batch* transfer masih tersedia dengan sisa umur simpan di atas ambang kritis (12 jam); jika berubah drastis, eksekusi ditahan dan agen diminta menghitung ulang.
* **RULE-10 (*Idempotency* PO & *Retry*):** Setiap pengiriman PO ke *Mock Webhook* wajib menyertakan `Idempotency Key` (UUID) agar tidak terjadi pengiriman ganda, dan kegagalan API wajib menyediakan pemulihan *Retry* dari *checkpoint* database terakhir.
* **RULE-11 (Seeder Awal, CRUD Master Data `1B`, & Data Sintetis):** Data awal 3 cabang, 5–8 bahan baku segar, dan 3 pemasok disuntikkan via *seeder* agar demo siap pakai, **dan** Manajer dapat menambah, mengedit, serta menghapus data master (Cabang, Bahan Baku, Pemasok) lewat UI. Penghapusan entitas master yang masih terkait dengan *batch* aktif, antrean `PENDING_APPROVAL`, atau tiket `IN_TRANSIT` wajib ditahan dengan pesan peringatan jelas, dan seluruh data wajib bersifat sintetis (*dummy*).
* **RULE-12 (Integritas Audit Log & Reset Demo):** Selama sesi berlangsung, baris Audit Log bersifat *append-only* (tidak dapat diedit/dihapus satuan). Penekanan tombol **Reset Data Simulasi** memulihkan seluruh data operasional dan Audit Log simulasi ke kondisi awal *baseline* demo.

---

## Non-Goals & MVP Scope

### *In-Scope* (MVP Rilis Kompetisi — 6 Januari 2027)
* Dasbor Komando Terpadu (`/`), Inventaris (`/inventory`), Logistik (`/logistics`), dan Audit Log (`/audit-logs`) dengan tema *Warm Culinary Ledger*.
* Mode *read-only preview* + aktivasi Demo 1-Klik + *Role Switcher* (Manajer ↔ Kepala Dapur).
* *What-If Simulator* + Reset bersih + form simulasi POS manual + *Mock API* Pemasok + **Form CRUD Penuh Master Data (Cabang, Katalog Bahan, & Pemasok) di `/inventory`**.
* Orkestrasi Gemini *tool calling* 5 *tool*, SSE *Thought Trace*, HITL (*Approve / Edit+Override / Reject max 2x*), *Pre-Flight Check*, *Idempotency Key*, *Retry*, dan Mode *Replay*.

### *Out-of-Scope* / Ditunda Pasca-Kompetisi (*Non-Goals*)
* **Aplikasi Kasir (POS), Aplikasi Dapur, atau Portal Pemasok Terpisah:** Dilarang dibangun untuk menjaga fokus arsitektur *Single-App* sesuai dokumen `v3`.
* **OCR Foto Struk Belanja & Impor CSV/Excel Massal:** Ditunda karena di luar cakupan evaluasi *agentic workflow* dan berisiko menyita waktu pengembangan sebelum 6 Januari 2027.
* **Notifikasi WhatsApp/Email Eksternal & Analitik *Forecasting* ML Multi-Bulan:** Ditunda karena memerlukan integrasi *gateway* pihak ketiga dan data historis jangka panjang yang tidak dibutuhkan di MVP.

---

## AI Behavior and Evaluation
* **Batas Mutlak Perilaku Agen:** Agen hanya diperbolehkan membaca data stok/katalog dan menulis ke tabel *staging* (`PENDING_APPROVAL`). Agen **dilarang keras** menembak *Mock Webhook* PO atau mengubah status pengiriman tanpa otorisasi Manajer pada Kartu Keputusan HITL.
* **Akurasi Berbasis Alat (*Grounding*):** Seluruh angka defisit, sisa umur simpan *batch*, ongkos transfer, dan perhitungan MOQ wajib berasal dari hasil eksekusi fungsi deterministik (*tool calling*), bukan tebakan teks bebas LLM.
* **Degradasi Terkendali (*Fallback*):** Jika pemanggilan model Gemini mengalami *timeout* atau error jaringan, status disimpan di database dan UI menampilkan tombol **Retry**. Jika kuota harian habis, sistem beralih ke **Mode Cadangan *Replay*** dengan penanda visual yang jujur.

---

## Decisions
* **Profil `academic` + 3 Pengecualian Sadar Lomba (`4A`):** Memilih kesederhanaan kode linear agar mudah dijelaskan saat tanya jawab juri, sambil mempertahankan SSE *Thought Trace*, *Pre-Flight Check* ringkas, dan *Idempotency Key* UUID demi bobot stabilitas lomba (mengalahkan `production` penuh maupun minimalis murni).
* **Stack React Vite + Python FastAPI + PostgreSQL (`D1`):** Memilih *decoupled* FE/BE agar ekosistem AI Python (`google-genai`, SSE `StreamingResponse`) matang dan PostgreSQL *cloud* menjamin persistensi data saat *live deployment* (mengalahkan SQLite lokal yang rentan *reset* serta Next.js SSR ganda).
* **Akses *Read-Only Preview* + Demo 1-Klik + Kuota Guard (`1B+`):** Memilih keterbukaan akses tanpa penghalang saat mendarat, dengan aktivasi sesi demo 1-klik untuk membatasi konsumsi kuota Gemini dari *voter* QR Code (mengalahkan login keras maupun terbuka tanpa batas).
* ***Role Switcher* Manajer ↔ Kepala Dapur (`1B`):** Memilih sakelar peran di 1 akun demo agar siklus `IN_TRANSIT` → `RECEIVED` dapat didemokan nyata tanpa membuat multi-akun RBAC terpisah.
* **Prioritas Anti-*Waste* FEFO (`3A`) & Otoritas `MANUAL_OVERRIDE` (`2A`):** Mendahulukan penyelamatan bahan kedaluwarsa dengan pagar biaya dan tetap memberi kuasa akhir pada manusia di gerbang HITL.
* **Rasa Visual *Warm Culinary Ledger* (`V1`):** Memilih palet *warm off-white*, *emerald*, dan *amber* agar identitas kuliner dan misi anti-*waste* langsung terbaca jelas.
* **CRUD Penuh Master Data di UI (`1B`):** Menambahkan form tambah/edit/hapus Cabang, Bahan Baku, dan Pemasok di `/inventory` (di atas *seeder baseline* awal) agar juri dan pengguna dapat menguji skenario kustom penuh secara mandiri.

---

## Open Questions
* *(Seluruh `Open Questions` awal `OQ-01` dan `OQ-02` telah terjawab pada 2026-12-16: Nama Produk **`DerwiGo`**, Nama Tim **`Silahkan Langkah Pertamanya`**, Nama Ketua **`Igo Ilham Ramadhan`**, serta kebijakan kuota **`Q1`** = 5 *run*/sesi + *cooldown* 10 detik + 40 *run*/hari).*

---

## Business Decision & Revision Log (BDR)
<!-- PRD_REVISION_LOG_START -->
- **[2026-12-16] [BDR-001 — Baseline PRD]:** Pengesahan spesifikasi produk awal hasil `/forge-constitution` Tahap 1–2.
- **[2026-12-16] [BDR-002 — Resolusi OQ-01 & OQ-02]:** Penguncian nama produk `DerwiGo`, identitas tim `Silahkan Langkah Pertamanya` (Ketua: `Igo Ilham Ramadhan`), serta batas kuota demo `Q1` (5 *run*/sesi, *cooldown* 10s, 40 *run*/hari).
- **[2026-12-16] [BDR-003 — Penambahan CRUD Master Data (`1B`)]:** Memindahkan Form CRUD Master Cabang, Bahan Baku, dan Pemasok dari *Out-of-Scope* ke *In-Scope* (`FR-15` & revisi `RULE-11`) sesuai keputusan developer.
<!-- PRD_REVISION_LOG_END -->
