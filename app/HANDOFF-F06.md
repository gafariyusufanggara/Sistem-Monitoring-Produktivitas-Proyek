# Handoff — F06 Area & Pekerjaan

CLASS: D
VERIFY: PASS (qa-api PASS 86 tests, 86% line coverage, 6 smoke; qa-gate PASS 0 FAIL; qa-perf PASS LCP 212ms CLS 0 a11y 0 critical; ruff clean; mypy smp 20 file 0 galat; screenshot 1440/1280/768/320 + modal + kunci)
GRAPH: 1043 nodes (preflight.mjs, VERIFY-MODE: ask)
DELEGATION: tidak ada subagent — layar baru tapi polanya sudah jelas dari F03/F04 (controller+service+template+JS yang ada); mengikuti token & komponen prototipe yang sudah disalin. Mode verifikasi `ask`.

## What works

- Rute `GET /planning` (`smp/controllers/planning.py`) menampilkan Area → Cakupan → Item per Area, dengan tab pemilih Area, ringkasan area (cakupan, item, bobot, periode), serta pencarian klien di dalam area terpilih.
- CRUD **Area**: `POST /planning/areas`, `POST /planning/areas/<id>`, `POST /planning/areas/<id>/delete`. Kode sistem `AREA-01`, `AREA-02`, … otomatis.
- CRUD **Cakupan**: `POST /planning/scopes`, `/scopes/<id>`, `/scopes/<id>/delete`, `/scopes/<id>/move` (naik/turun). Nomor urut dijaga rapat `1..n` di dalam area; sisip/geser/hapus menomori ulang; kode sistem `SC-01`, `SC-02`, ….
- CRUD **Item**: `POST /planning/items`, `/items/<id>`, `/items/<id>/delete`. Isian: jenis, Qty Target, Terpasang S/D, Rencana Produksi per tim per hari, alokasi tim **aktif** saja (checkbox), tanggal mulai dengan **Kunci tanggal mulai** (manual override).
- Validasi FR6 di layanan: `Qty Target > 0`, `0 ≤ Terpasang ≤ Qty Target`, `Rencana Produksi > 0`, `Sisa > 0` wajib punya ≥1 tim aktif, jenis unik per cakupan. Galat menjawab **400** dengan pesan inline di modal.
- **Estafet per Area**: item sejenis di cakupan berurutan dimulai pada hari kerja pertama setelah item sejenis sebelumnya selesai; item jenis-baru butuh tanggal mulai (pertama per jenis di area). Kunci tanggal memutus rantai dan memakai tanggal manual.
- Item pertama proyek yang tersimpan menetapkan `project_settings.default_start_date` bila masih kosong.
- Setiap mutasi: simpan masukan → `engine.recalculate(session)` → `commit` satu transaksi (FR9). Galat di tengah → rollback + raise (mesin menangani).
- **Pratinjau FR11**: `POST /planning/items/preview` mengembalikan JSON (sisa, kapasitas, durasi, bobot, uom) memakai `engine.compute_metrics` yang sama dengan mesin — tidak ada rumus bobot di JavaScript. Modal memperbarui estimasi langsung saat mengetik/memilih tim.
- **Lock global**: `POST /planning/lock`. Saat `is_baseline_locked = 1`, semua POST mutasi menjawab **409** dan data tidak berubah; halaman menyembunyikan tombol ubah dan menampilkan notice terkunci.
- `qa-api.config.json` menambah smoke `GET /planning` (200, login redirect diikuti). 86 uji total (16 uji F06 baru).

## How to see it

1. `cd app` lalu dobel-klik `app.py` (atau `.venv\Scripts\python.exe app.py`).
2. Login `admin@smp.com` / `adminkso1234`.
3. Buka **Area & Pekerjaan** di sidebar (Perencanaan). Tambah Area → Tambah Cakupan → Tambah Item; lihat estimasi langsung di modal; coba kunci tanggal, geser cakupan, dan lock.

Bukti:

- `node .opencode/scripts/qa-api.mjs --dir app` → `PASS (86 tests, 86% line coverage, 6 smoke checks)` exit 0.
- `node .opencode/scripts/qa-gate.mjs app\smp\static --url http://127.0.0.1:8000/planning` → `qa-gate: PASS (0 FAIL, 0 REFLEX, 11 WARN)` exit 0.
- `node .opencode/scripts/qa-perf.mjs --url http://127.0.0.1:8000/planning` (data uji terisi) → `PASS LCP 212ms · CLS 0 · a11y 0 crit · console 0 · net 0 · overflow@320 false` exit 0.
- `ruff check smp tests` → All checks passed. `mypy smp` → Success: no issues found in 20 source files.
- Screenshot Playwright: 1440 (Area 1 & 2), 1280 modal pratinjau, 768 & 320 (kolom bertumpuk, tanpa overflow horizontal), modal item, kebab menu, dialog hapus, dan state terkunci.

## Not done

- Tombol/layar **Kunci Baseline di Dashboard** dan ringkasan bobot proyek: F07 (F06 hanya menyediakan endpoint `/planning/lock`).
- Laporan, ekspor, dan idle/overlap (FR14): F07/F08.
- Pencarian hanya di sisi klien untuk area terpilih; belum ada pencarian lintas area.
- Pratinjau belum menampilkan tanggal mulai/selesai perkiraan (hanya durasi hari kerja + bobot); penjadwalan penuh terjadi saat simpan lewat mesin.

## Risks

- **Beban hitung ulang tiap simpan.** Setiap mutasi memicu `recalculate` penuh (semua item + bucket). Cukup untuk skala Fase 1; proyek sangat besar bisa terasa lambat. Sesuai FR9 (tulis ulang penuh).
- **Nomor urut rapat bergantung flush bertahap**: sisip memakai `sequence_order` sementara lalu `_renumber`; jika dua admin menyimpan bersamaan, unique `(facility_area_id, sequence_order)` bisa bentrok. Single-user lokal, jadi risiko rendah; multi-user butuh penguncian transaksi.
- **Estafet hanya per Area** (PRD §8.3). Bila kelak rantai lintas area, `last_end_by_type` di mesin harus naik ke level proyek.
- **Tanggal mulai item jenis-baru** wajib diisi; bila user lupa, simpan ditolak 400 dengan pesan. Item pertama menetapkan `default_start_date` proyek.
- **qa-perf tanpa autentikasi**: terhadap DB kosong, `/planning` mengalihkan ke `/login`. Angka performa diambil dari DB uji terisi; tidak mengukur halaman login.
- `recalculate` me-`rollback` sesi saat galat; controller membuka `Session` baru per request sehingga aman, tetapi handler tidak boleh memakai sesi yang sama setelah galat.

## Next action

Lanjut **F07 — Laporan dan ringkasan** (`docs/implementations/07-laporan.md`): Dashboard + halaman laporan membaca dari `scope_work_items`/`daily_plan_buckets` (FR10/FR12), tombol Kunci Baseline memakai `POST /planning/lock`, ringkasan bobot proyek/area, dan grafik rencana progres.
