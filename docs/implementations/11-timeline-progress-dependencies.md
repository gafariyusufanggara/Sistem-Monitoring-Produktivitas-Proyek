---
feature: timeline-progress-dependencies
status: done
depends-on: [area-item, mesin-baseline]
owner: agen (eksekusi); pemilik produk (review)
priority: should
estimate: 3d (perkiraan kasar, belum dikalibrasi)
---
# 11 — Timeline, baseline, progres harian, ketergantungan, kalender tim

## 1. Goal
Menutup jarak ke cara kerja MS Project untuk kontrol jadwal EPC: garis waktu per item, baseline vs jadwal saat ini, realisasi harian per tim, ketergantungan eksplisit dengan jalur kritis, dan hari kerja per tim.

## 2. Scope
- In:
  - `/timeline`: Gantt per item (jadwal, baseline, hari ini, kritis, deviasi), filter area, skala Hari/Minggu/Bulan; aksi Simpan/Hapus Baseline.
  - `/timeline/dependencies`: tambah/hapus ketergantungan FS/SS/FF/SF + lag dalam satu area.
  - `/daily-progress`: input realisasi per item/tim/tanggal, tabel Realisasi vs Rencana, daftar entri + hapus.
  - Mesin: `estimated_start_date`, CPM float/kritis, kalender per tim (`teams.work_days`), sisa = target − (cut-off + Σ realisasi).
  - Katalog tim: pilihan hari kerja Senin–Minggu.
- Out: task non-kuantitas (milestone/durasi-hari), ekspor MS Project XML/P6, kurva-S aktual berlapis, leveling sumber daya.

## 3. Traceability
- PRD: §7.1 (hari kerja tim), §7.5–7.7, §9 no. 5–6.
- Schema: `scope_work_items` (kolom hasil baru), `daily_progress`, `item_dependencies`, `teams.work_days`.
- Mesin: `app/smp/services/engine.py` (`compute_metrics`, `_schedule`, `_assign_float`, `_plan_buckets`).
- Layanan: `app/smp/services/timeline.py`, `app/smp/services/daily_progress.py`.
- Controller/tampilan: `app/smp/controllers/web.py`, `views/main/timeline.html`, `views/main/daily_progress.html`, `static/js/timeline.js`, `static/js/daily_progress.js`.
- Migrasi: `migrations/versions/0003_timeline_progress_dependencies.py`.

## 4. Keputusan
- Baseline disimpan sebagai kolom pada item (satu baseline aktif), bukan tabel riwayat; mengikuti pola cache hasil mesin yang sudah ada.
- Realisasi harian adalah entri tambahan di atas cut-off; `installed_to_date` tidak diubah mesin.
- Ketergantungan eksplisit dipakai untuk item yang memilikinya. Estafet implisit kemudian dihapus seluruhnya di [12](12-planning-dates-overlap.md): semua item memakai tanggal mulai sendiri.
- Kalender tim seragam tetap memakai rumus tertutup (hasil dan performa identik); kalender berbeda memakai simulasi hari demi hari. Effort = Σ tim-hari × 8, bukan `N × durasi × 8`, saat kalender berbeda.
- Task non-kuantitas (milestone/durasi) **ditunda**: kolom `qty_target` memiliki CHECK `> 0` sehingga perlu rebuild tabel SQLite; dikerjakan terpisah dengan verifikasi pada salinan DB asli.

## 5. Acceptance / DoD
- [x] Timeline menampilkan item, tanggal, baseline, deviasi, kritis, dan grafik dapat di-zoom.
- [x] Simpan baseline menyalin tanggal item dan menolak saat baseline terkunci.
- [x] Progres harian menurunkan sisa item, memperbarui durasi/bobot, dan menolak tim yang tidak dialokasikan serta volume melebihi sisa.
- [x] Ketergantungan FS menggeser tanggal mulai penerus, menandai jalur kritis (float 0), dan siklus ditolak.
- [x] Hari kerja per tim mengubah tanggal selesai (uji Senin-saja).
- [x] Uji: `tests/test_timeline.py` (6 kasus) + suite penuh hijau.
