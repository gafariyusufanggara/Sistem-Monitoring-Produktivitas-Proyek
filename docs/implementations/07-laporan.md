---
feature: laporan
status: todo
depends-on: [area-item]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 5d (perkiraan kasar, belum dikalibrasi; fitur terbesar)
---

# 07 — Laporan dan ringkasan

## 1. Goal

Admin membaca lima halaman ringkasan dari tabel hasil: Dashboard, Rencana Progress (Kurva-S), Rencana Kerja (alur tim, Gantt, idle time, overlap), Rencana Area (jalur per jenis item), dan Rencana Produktivitas (matriks dan histogram personil).

## 2. Scope

- In: lima halaman GET yang hanya membaca tabel hasil; Kurva-S dan histogram dengan Plotly.js lokal; alur tim, Gantt, dan jalur area sebagai SVG hasil port JavaScript prototipe; deteksi idle time dan overlap (FR14); matriks harian, mingguan (Senin–Minggu), dan bulanan; Dashboard dengan total bobot, estimasi selesai, dan tombol Kunci/Buka Kunci; tabel data alternatif di bawah setiap chart (DESIGN.md).
- Out: ekspor (F08); tombol Salin Backup (F09).
- Urutan kerja: **Rencana Progress (Kurva-S) dibangun pertama** sebagai hero, lalu halaman lain.

## 3. Traceability

- PRD user stories: §9 (laporan dan visualisasi), §6 (navigasi Ringkasan), AC8, AC11.
- TRD requirements: FR12, FR13, FR14, FR16, FR19.
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §5 langkah 6–9, §8 (lima layar ringkasan).
- Tables: [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) §4 `daily_plan_buckets`, `scope_work_items` (baca saja); aturan periode dan idle di §5.

## 4. Dependencies

- Needs (before): F06.
- Unblocks (after): F08, F09.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | TBD (dipecah saat fitur dimulai) | — | todo | - | agen |

## 6. Acceptance / DoD

- [ ] GET lima halaman tidak menghitung ulang dan tidak menulis data (FR12).
- [ ] Filter area, tim, dan granularitas tidak mengubah data tersimpan (FR12).
- [ ] Kurva-S dimulai dari Bobot Terpasang (titik awal), berakhir 100,00% (PRD §8.1, D13).
- [ ] Matriks Senin–Minggu dan bulanan: total sama dengan `Sisa Qty` dan 100,00% (AC5).
- [ ] Idle time hanya dihitung untuk tim aktif; overlap terdeteksi (FR14).
- [ ] Tidak ada label MH atau effort di `templates/` dan `static/js/` di luar bundle Plotly (FR16).
- [ ] Halaman berjalan tanpa jaringan; 0 error konsol (FR13, AC11).
- [ ] Setiap permukaan async punya state kosong, memuat, dan galat (AC11).
- [ ] Setiap chart punya tabel data alternatif (DESIGN.md).
- [ ] Screenshot G5 untuk kelima halaman pada viewport 1280×800 dan 1920×1080 tanpa gulir horizontal (TRD §4).

## 7. Verify

- `pytest` untuk agregasi periode, idle time, dan overlap (vektor uji FR14).
- `node .opencode/scripts/qa-gate.mjs` menampilkan PASS untuk kelima halaman.
- Screenshot G5 dengan Playwright CLI setelah pemilik menyetujui browser pass (VERIFY mode `ask`).

## 8. Risks & notes

- Port SVG prototipe bisa membawa logika bobot lama (TRD §12). JS hanya menggambar dari data server.
- Ukuran fitur besar. Bila setelah Kurva-S dan Dashboard jumlah baris spesifikasi melebihi 200, pecah menjadi 07a dan 07b.

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
