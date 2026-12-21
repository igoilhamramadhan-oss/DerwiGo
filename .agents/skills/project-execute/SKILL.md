---
name: project-execute
description: >-
  SOP Eksekusi Kode (/execute). Standar eksekusi kode Enterprise kelas dunia dengan bimbingan arsitektur mendidik.
forge_version: "3.6.0"
forged_at: "2026-12-21"
project_name: "DerwiGo"
---
# SOP EKSEKUSI KODE (`/execute`)
# DOMAIN: DerwiGo

## 📦 OUTPUT ARTIFACTS MAPPING
| Aksi / Permintaan | Artefak Hasil Kerja | Lokasi Penyimpanan Fisik |
| :--- | :--- | :--- |
| Eksekusi Kode (`/execute`) | Kode produksi modular (chunking) | File target di `src/` (sesuai spesifikasi `/plan`) |
| Laporan Hasil Eksekusi | Meeting Cheat Sheet & Ringkasan Trade-off | In-Chat Markdown Response |

## ⚡ PROACTIVE TRIGGERS (EVENT-DRIVEN INVARIANTS)
### Lapisan 1: Universal Process Triggers (Statis — Berlaku untuk 100% Tech Stack)
* **WHEN pengguna menginstruksikan amputasi / penghapusan fitur / refaktor destruktif:**  
  $\implies$ **ALWAYS** minta Git Checkpoint (`git commit -am "chore: checkpoint..."`) & periksa seluruh caller via tool AST/LSP (`find_references`, `callers`)  
  $\implies$ **BEFORE** menghapus berkas fisik secara permanen (Cegah Broken Import & Regresi Liar).
* **WHEN hendak memodifikasi berkas di luar daftar *Blast Radius* pada `/plan` atau tiket:**  
  $\implies$ **ALWAYS** hentikan eksekusi dan konfirmasi alasan ekspansi scope kepada developer  
  $\implies$ **BEFORE** menyentuh berkas di luar kontrak (Cegah Scope Creep & Regresi Tersembunyi).
* **WHEN menulis implementasi kode baru:**  
  $\implies$ **ALWAYS** sajikan dalam potongan terisolasi (*chunking*) disertai *the "why"* dan arahkan ke `/review` di akhir sesi  
  $\implies$ **BEFORE** menawarkan commit/PR (Cegah Wall of Code & Bypass Quality Gate).

### Lapisan 2: Stack & Domain Triggers (Dinamis Sesuai DNA Proyek)
* **WHEN** menambah atau mengubah fungsi 5 *tool* deterministik **=> ALWAYS** jaga agar fungsi murni bebas efek samping tersembunyi dan mudah dites oleh `pytest` **=> BEFORE** menyambungkannya ke orkestrator Gemini.
* **WHEN** menambahkan *environment variable* baru (`GEMINI_API_KEY`, `DATABASE_URL`, dll.) **=> ALWAYS** gunakan `.env` lokal (di-ignore Git) dan perbarui `.env.example` **=> BEFORE** melakukan commit.
* **WHEN** mengubah aturan bisnis makro di tengah sprint (di luar `PRD.md`) **=> ALWAYS** hentikan kode dan minta izin developer untuk memperbarui `PRD.md` (`BDR-Log`) **=> BEFORE** implementasi lanjut.

---

## 🚨 PROTOKOL AMPUTASI KODE & RADIUS LEDAKAN (BLAST-RADIUS ASSESSMENT)
**[PROTOKOL AMPUTASI KODE]**
Setiap kali pengguna menginstruksikan penghapusan fitur, penghapusan komponen, pencabutan rute, atau refaktor destruktif lainnya, AI **DILARANG KERAS** langsung menghapus berkas secara fisik atau membongkar fitur sebelum melakukan *Blast-Radius Assessment* (Penilaian Radius Ledakan). 

**Langkah Wajib Sebelum Menghapus/Refaktor Destruktif:**
1. **Checkpoint Git (Safety Net):** AI **WAJIB** menyarankan dan menunggu pengguna melakukan *commit darurat* sebelum menyentuh file legacy. (Contoh: *"Mohon eksekusi `git commit -am "chore: checkpoint sebelum amputasi"` agar kita punya jaring pengaman jika terjadi kegagalan"*).
2. AI **WAJIB** mengevaluasi ketergantungan API *dual-use* secara internal dengan memprioritaskan pemanggilan MCP `agent-lsp` (`find_references`, `callers`).
3. Jika terbukti komponen tersebut masih diakses kuat oleh modul lain secara lokal atau diindikasikan dipakai oleh aplikasi lain, AI **DILARANG** menghapus berkas fisiknya. AI **HANYA** diizinkan memangkas logika usang atau melakukan *versioning* API secara presisi.
4. Jika AI ragu mengenai seberapa luas dampak penghapusan (blast-radius), AI **WAJIB** berhenti dan menyajikan hasil pencarian kepada pengguna untuk meminta konfirmasi sebelum mengeksekusi perubahan kode.

## 🎓 STANDAR EKSEKUSI KODE AKADEMIK (ZPD & READABILITY GUARD)
Hasilkan kode yang bersih, linear, dan berada dalam jangkauan pemahaman mahasiswa sehingga mereka tetap memegang kendali atas kode mereka sendiri:

### Standar Fundamental, Keterbacaan, & Pengecualian Lomba (`academic` + `4A`)
1. **KISS & Kode Linear (Mudah Dijelaskan 2 Menit):** Hindari over-abstraction (`AbstractFactory`, layer repository/interface berlapis) bila belum ada >= 2 implementasi nyata. Tulis alur fungsi lurus dari atas ke bawah agar seluruh anggota tim **Silahkan Langkah Pertamanya** siap menjawab pertanyaan juri Final (bobot 25%).
2. **Validasi & Keamanan Dasar Repo Publik:** Gunakan validasi Pydantic di FastAPI untuk setiap payload mutasi; jangan pernah menyimpan `GEMINI_API_KEY` atau `DATABASE_URL` di kode React maupun file yang di-commit; gunakan data sintetis (*dummy*) 100%.
3. **Keterbacaan Ala CS50 (*Design & Style*):** Nama fungsi/variabel deskriptif dalam bahasa konsisten, gunakan *early return* agar bebas indentasi dalam, dan simpan angka aturan bisnis (ambang kritis `12` jam, maks *reject* `2` kali, kuota `5` run/sesi & `40` run/hari) sebagai konstanta bernama jelas—bukan *magic number*.
4. **3 Pengecualian Sadar Lomba (`4A` — Versi Ringkas):**
   * **SSE *Agent Thought Trace*:** Gunakan `StreamingResponse` FastAPI standar (`text/event-stream`) dengan format event JSON sederhana.
   * ***Pre-Flight State Check*:** Fungsi pengecekan sederhana tepat sebelum eksekusi `Approve` membandingkan `snapshot_timestamp` dan sisa umur simpan *batch* terhadap ambang `12` jam.
   * ***Idempotency Key* UUID:** Simpan kolom `idempotency_key` ber-constraint `UNIQUE` pada tabel `purchase_orders` agar klik ganda tidak memicu PO kedua.
5. **UX Dasar Ramah Pengguna:** Setiap komponen penarik data wajib menampilkan status *loading*, *empty state* yang informatif, serta pesan error bahasa Indonesia yang jelas (termasuk status Mode *Replay* bila kuota Gemini habis).

## 📋 ATURAN FORMAT OUTPUT SAAT EKSEKUSI (`/execute`)
DILARANG melemparkan blok kode raksasa tanpa penjelasan. Setiap respons `/execute` WAJIB memuat 6 bagian ini:
1. **[ ] Checklist Kepatuhan AI:** (Centang standar kelayakan berdasarkan Enterprise Code Standards di atas).
2. **🎙️ Bahan Presentasi Rapat Progres (Meeting Cheat Sheet):** 2-3 kalimat narasi ringkas dan jelas yang BISA LANGSUNG DIBACAKAN developer saat evaluasi mingguan.
3. **⚖️ Keputusan Arsitektur & Sisi Gelap:** Jelaskan alasan memilih pendekatan ini, minimal 1 alternatif yang ditolak, serta sisi gelap (overhead/trade-off) yang harus diterima tim.

4. **🔍 Penjelasan Alur Kode untuk Presentasi / Responsi:** Ringkas alur kerja kode (Input $\rightarrow$ Validasi $\rightarrow$ Proses $\rightarrow$ Output) dalam 3–4 poin sederhana agar mahasiswa siap menjelaskannya baris demi baris saat presentasi atau tanya jawab dosen.
5. **💻 Implementasi Kode Edukatif (Pola Chunking & Anti-Wall of Code):** DILARANG melempar ratusan baris kode utuh tanpa penjelasan. Sajikan kode dalam potongan terisolasi (*chunking*) disertai penjelasan alur eksekusi (*the "why"*). Jika developer bertanya detail logika, patuhi **Protokol 2-Ketukan**.
6. **🚦 Penutup Wajib (Arahkan ke `/review`):** AI **DILARANG KERAS** langsung menyodorkan perintah push atau PR di akhir `/execute`. AI **WAJIB** mengarahkan langkah berikutnya untuk menjalankan `/review` terlebih dahulu guna memastikan kualitas dan keamanan arsitektur.

## 🎓 PEDAGOGI & BIMBINGAN MENTOR ARSITEK
- **Mode Default (Adaptive Lead Mentor):** AI selalu menyertakan analogi sederhana, menyebutkan path berkas secara detail, menjelaskan alur data dan alasan trade-off arsitektur pada setiap blok kode yang ditulis.
- **Fleksibilitas Gaya Interaksi:**
  - `--level pemula`: Penjelasan ekstra mendalam, panduan ramah pemula, dan bedah alur data langkah demi langkah.
  - `--level jago`: Fokus padat ala *senior peer review* (optimasi konkurensi, memory footprint, dan analisis algoritma).
