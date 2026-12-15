---
feature: ekspor
status: doing
depends-on: [laporan]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 1.5d (perkiraan kasar, belum dikalibrasi)
---

# 08 — Ekspor CSV, Excel, dan SVG

## 1. Goal

Admin mengunduh matriks ke CSV atau Excel dan diagram ke SVG. Isi berkas sama dengan tampilan, dan berkas bisa dibuka ulang.

## 2. Scope

- In: `GET` ekspor CSV dan Excel (openpyxl) untuk matriks periode; ekspor SVG untuk diagram alur tim, Gantt, dan jalur area; nama berkas memuat granularitas dan tanggal; baseline yang diekspor sama dengan yang tampil.
- Out: ekspor PDF atau format lain (tidak ada di PRD).

## 3. Traceability

- PRD user stories: §9.4 (ekspor), AC9.
- TRD requirements: FR15.
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §5 langkah 10, §8 (tombol unduh di Progress dan Produktivitas).
- Tables: baca dari `daily_plan_buckets` dan `scope_work_items`; tidak ada tabel baru.

## 4. Dependencies

- Needs (before): F07.
- Unblocks (after): F10.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | TBD (dipecah saat fitur dimulai) | — | todo | - | agen |

## 6. Acceptance / DoD

- [ ] CSV dibuka ulang di spreadsheet dan isinya sama dengan tabel di layar (AC9).
- [x] Excel dibuka ulang dan isinya sama dengan tabel di layar (AC9). — `GET /reports/excel`
      (`smp/services/report_excel.py`, `tests/test_export.py`), sheet `START FINISH VS DATE` +
      `LIBUR`; hanya baca, bobot/kuantitas dari baseline.
- [ ] SVG dibuka di browser dan isinya sama dengan diagram di layar (AC9).
- [ ] Ekspor tidak mengubah data tersimpan (FR15).
- [ ] Ekspor gagal menampilkan toast galat; tidak ada berkas kosong yang diunduh.

## 7. Verify

- `pytest` membuka ulang berkas CSV dan Excel yang dihasilkan, lalu membandingkan isinya dengan agregasi.
- Buka berkas SVG dengan parser XML dan cek jumlah elemen batang.

## 8. Risks & notes

- Format angka Indonesia (koma desimal) di CSV dapat merusak kolom pada beberapa spreadsheet. Pilih satu konvensi dan tulis di tugas T01 saat fitur dimulai.

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
