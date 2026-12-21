---
trigger: model_decision
description: "Load whenever designing UI layouts, styling CSS/Tailwind/Flutter themes, selecting color tokens, typography, spacing, running /prototype, auditing visual UI quality, or recording Design Decision Records (DDR) for DerwiGo."
---
<!-- forge_meta: version="3.6.0" forged_at="2026-12-21" project="DerwiGo" -->
# DESIGN CONSTITUTION: DerwiGo

> 🎨 **KONSTITUSI VISUAL TUNGGAL PROYEK (KHUSUS FRONTEND / FULLSTACK)**
> Dokumen ini adalah kembaran `.agents/rules/ARCHITECTURE.md` khusus ranah visual & interaksi. Seluruh perancangan di `/prototype`, penulisan komponen di `/execute`, dan verifikasi di `/review` **WAJIB** tunduk pada 7 pilar di dokumen ini agar seluruh halaman aplikasi memiliki satu jiwa visual yang utuh (*Zero Frankenstein UI & Zero AI Slop*).

---

## 1. Creative North Star & Brand Tone
- **Arah Rasa & Karakter Visual Awal:** V1 — Warm Culinary Ledger: latar warm off-white bersih seperti buku catatan dapur modern, aksen hijau segar/emerald (bahan segar & anti-waste), aksen amber/terracotta (peringatan stok menipis & kedaluwarsa), tipografi angka tabular yang kontras untuk kuantitas batch/jam, dan hierarki kartu tenang yang ramah juri.

### Fondasi Desain: *Warm Culinary Ledger* (`V1`)
1. **Palet Warna Semantik:**
   * **Latar Utama:** *Warm off-white* / krem kertas bersih (hangat, ringan di mata saat demo & pembacaan tabel).
   * **Permukaan Kartu:** Putih hangat dengan border tipis netral lembut (hindari *drop shadow* berat).
   * **Aksen Utama (Segar & Anti-*Waste*):** *Emerald / Sage Green* untuk aksi utama (*Approve*, status `SAFE`, `RECEIVED`, penghematan bahan).
   * **Aksen Peringatan (Kedaluwarsa & Risiko):** *Amber / Terracotta* untuk stok menipis, `EXPIRING_SOON`, `WASTE_RISK_WARNING`, dan `PENDING_APPROVAL`.
   * **Aksen Bahaya Kritis:** Merah lembut tegas untuk risiko *stockout*, konfirmasi `MANUAL_OVERRIDE`, dan error *timeout* (`Retry`).
2. **Tipografi & Hierarki Angka:**
   * Font *sans-serif* bersih modern untuk judul/UI dan **`tabular-nums`** (*monospace/tabular*) untuk seluruh angka stok, jam menuju kedaluwarsa, harga rupiah, MOQ, serta timestamp *Pre-Flight Check*.
3. **Identitas Komponen Kunci:**
   * **Layar Komando `/` (`2A`):** Tata letak *split-view* terstruktur agar kartu 3 cabang, *What-If Simulator* + *Reset*, **SSE *Agent Thought Trace***, dan **Kartu Keputusan HITL** terbaca dalam 1 layar untuk demo *one-take* 90 detik.
   * **Badge Status Konsisten:** `SAFE`, `EXPIRING_SOON`, `PENDING_APPROVAL`, `IN_TRANSIT`, `RECEIVED`, `MANUAL_OVERRIDE`, `WASTE_RISK_WARNING`, dan `REPLAY_MODE`.
4. **Aksesibilitas & Responsivitas:** Kontras teks memadai, tombol interaktif memiliki label jelas & state *disabled* yang tegas pada mode *read-only preview*.

---

## 8. Protokol Perubahan Desain (Design Decision Records / DDR)
Dokumen ini dikalibrasi tuntas pada **Epik 0 (Pra-Sprint Bootstrap)**. Jika di tengah pengembangan tim menyepakati perubahan besar pada palet warna, pasangan font, atau anatomi komponen inti, AI dan UI Lead **WAJIB** mencatatnya sebagai entri DDR di bawah ini (dilarang mengubah gaya visual secara sepihak di satu halaman saja!):

```markdown
### [DDR-YYYY-MM-DD]: <Judul Perubahan Visual>
- **Status:** [Disahkan / Digantikan]
- **Alasan Perubahan:** <Mengapa penyesuaian visual ini dibutuhkan?>
- **Keputusan Token / Aturan Baru:** <Rincian perubahan palet/font/radius>
- **Komponen Terdampak:** <Daftar berkas/halaman yang diselaraskan>
```

<!-- DDR_LOG_START -->
<!-- Catatan: Entri DDR baru ditambahkan tepat di bawah baris ini dan dilindungi otomatis saat /forge-update. -->
<!-- DDR_LOG_END -->
