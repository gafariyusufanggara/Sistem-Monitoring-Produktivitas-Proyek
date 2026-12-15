# Handoff — F05 Mesin baseline

CLASS: B
VERIFY: PASS (qa-api PASS 70 tests, 90% line coverage, 5 smoke; engine.py 99% baris; ruff clean; mypy smp 18 file 0 galat)
GRAPH: 915 nodes (preflight.mjs, VERIFY-MODE: ask)
DELEGATION: tidak ada subagent — mesin murni, satu area fitur (engine.py + test_engine.py), spec `docs/implementations/05-mesin-baseline.md` sudah jelas.

## What works

- `smp/services/engine.py` — mesin hitung ulang deterministik tanpa Flask, satu fungsi publik `recalculate(session) -> RecalcResult`.
- Fase 1 per item: `Sisa Qty = Qty Target - Terpasang S/D`; `Durasi Penuh = ceil(Qty Target / (N tim aktif x Rencana Produksi))`; `Durasi Sisa = ceil(Sisa / kapasitas)`, `0` bila sisa `0`.
- Effort internal `E = N(tim aktif) x Durasi Penuh x 8`; `E(terpasang) = N x (Durasi Penuh - Durasi Sisa) x 8`; `E(rencana) = N x Durasi Sisa x 8`. Effort tidak pernah ditampilkan.
- Bobot item memakai metode sisa terbesar sehingga `Σ weight_percentage = 100_000_000` (100,000000%) **tepat**; `installed_/planned_weight_percentage` dibulatkan biasa. Semua cache disimpan sebagai persen x 10^6.
- Fase 2 penjadwalan per Area menurut `sequence_order` cakupan, estafet hanya antar jenis item yang sama (`last_end_by_type`), skip logic bila cakupan perantara tidak punya jenis itu; `is_start_date_overridden` memutus rantai dan memakai tanggal manual.
- Tanggal mulai/selesai menghormati Kalender Kerja: melewati Minggu, Sabtu non-aktif, dan Libur Nasional lewat `next_working_day` dari `smp/services/calendar.py` (dikonversi ke peta `tanggal -> day_type` string).
- Daily bucketing dengan Last-Day Capping: hari terakhir menerima sisa; tiap hari dibagi ke tiap tim (pembagian bulat, sisa ke tim urutan lebih awal). `Σ planned_qty = Sisa Qty`.
- Item `Sisa Qty = 0`: durasi 0, tanpa bucket, `estimated_end_date = Tgl. Mulai` (selesai Pre-System), rantai estafet tetap berlanjut.
- Item bermasalah (D10: sisa > 0 tanpa tim aktif): tanpa bucket, `estimated_end_date = NULL`, tidak menggeser estafet.
- `recalculate` menulis ulang penuh `daily_plan_buckets` dan kolom hasil `scope_work_items` (sisa, durasi penuh/sisa, effort, installed effort, bobot, tanggal selesai). Tidak `commit`; pemanggil yang menyimpan. Galat di tengah -> `rollback` + raise (FR9).

## How to see it

Mesin murni tanpa layar. Bukti lewat uji:

1. `cd app` lalu `.venv\Scripts\python.exe -m pytest tests -q --cov=smp --cov-report=term` (dari `app/`).
2. Atau `node .opencode/scripts/qa-api.mjs --dir app` dari root.

Bukti:

- `qa-api --dir app` → `PASS (70 tests, 90% line coverage, 5 smoke checks)` exit 0.
- `pytest tests/test_engine.py --cov=smp.services.engine` → 9 lulus; `engine.py` 99% baris (2 baris tersisa: guard `_ceil_div(b<=0)` dan `EngineError` tanggal mulai kosong, keduanya tak terjangkau lewat API normal).
- `ruff check smp tests` → All checks passed. `mypy smp` → Success: no issues found in 18 source files.

Vektor uji (di `tests/test_engine.py`):

- AC1: Support 100/6/1tim -> 136 MH, Welding 60/5/1tim -> 96 MH, total 232 MH, 58,62% / 41,38%, Σ = 100,000000%.
- AC2: sisa 0 -> durasi 0, tanpa bucket, `estimated_end_date` = tanggal mulai.
- AC3: 3 hari kerja mulai Jum 14 Agu 2026 melewati Sabtu libur + Minggu + Libur Nasional 17 Agu -> selesai 19 Agu; bucket 14, 18, 19.
- AC4: item sejenis urutan ke-3 mulai hari kerja pertama setelah item urutan ke-1 selesai (cakupan ke-2 tanpa jenis itu dilewati).
- AC5: WI_1 prototipe 390/20 -> sisa 370; 62 hari; bucket berakhir 4 (61x6+4 = 370).
- AC7: tambah tim / ubah Rencana Produksi / ubah Qty Target -> Σ bobot tetap 100,000000%.
- Distribusi multi-tim hari terakhir (13,001 -> 1.501 & 1.500).
- Rollback: galat di tengah penulisan bucket mengembalikan masukan & hasil ke keadaan ter-commit.

## Not done

- Belum dipanggil dari mana pun: integrasi ke rute (panggil saat simpan item/area/cakupan + `commit` satu transaksi) adalah tugas **F06** (TRD §5 langkah 3).
- UI pratinjau `POST /planning/items/preview` (FR11) belum ada — milik F06.
- Idle time dan overlap (FR14) sengaja di luar F05 (F07).
- `planned_weight_percentage` per bucket diisi bobot 1 hari (`8/Etotal`) yang seragam; bucket detail per tim/baris untuk laporan adalah konsumsi F07.

## Risks

- **Estafet hanya per Area.** PRD §8.3 "satu Area Fasilitas". Bila suatu saat area bisa berbagi rantai, `last_end_by_type` harus naik ke level proyek.
- **Tanggal mulai item pertama** diambil dari `scope_work_items.planned_start_date`; bila kosong memakai `project_settings.default_start_date`. F06 harus menjamin salah satunya terisi saat simpan (sesuai BACKEND_SCHEMA: bila kosong sistem mengisi `default_start_date`).
- **Pembagian sisa antar tim** memakai pembagian bulat pada skala 10^-3; bila `N tim x Rencana Produksi` tidak membagi rata `Sisa`, tim urutan lebih awal menerima 1 unit-skala lebih (maks 1 per hari). Selisih ≤ 1 skala (0,001), di bawah presisi tampil.
- **Tidak ada cache**: hitung ulang membangun seluruh bucket tiap panggilan; untuk proyek besar biayanya tumbuh linear terhadap jumlah hari x item x tim. Sesuai FR9 (tulis ulang penuh), cukup untuk skala Fase 1.
- `recalculate` me-`rollback` sesi saat galat; pemanggil **tidak boleh** memakai sesi yang sama setelah galat tanpa membuka transaksi baru (F06: buka sesi baru / tangani di level request).

## Next action

Lanjut **F06 — Area & Pekerjaan** (`/planning`, `docs/implementations/06-area-item.md`): CRUD Area -> Cakupan (nomor urut rapat) -> Item (jenis, Qty Target, Terpasang S/D, Rencana Produksi, alokasi tim aktif, tanggal mulai + override), endpoint pratinjau `POST /planning/items/preview` yang memanggil mesin ini, dan lock global (409). Setiap mutasi: simpan masukan -> `engine.recalculate()` -> `commit` dalam satu transaksi.
