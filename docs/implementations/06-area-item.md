---
feature: area-item
status: done
depends-on: [mesin-baseline]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 3d (perkiraan kasar, belum dikalibrasi)
---

# 06 — Area, Cakupan, Item, dan lock baseline

## 1. Goal

Admin menyusun Area → Cakupan → Item beserta alokasi tim. Setiap perubahan memicu hitung ulang (F05), dan Admin bisa mengunci seluruh baseline dengan satu saklar.

## 2. Scope

- In: CRUD Area (nama, deskripsi, kode `AREA-01` sistem); CRUD Cakupan (nama + kode `SC-01`; nomor urut internal otomatis, tanpa input Admin); CRUD Item (jenis, Qty Target, Terpasang S/D, Rencana Produksi, alokasi tim aktif, tanggal mulai dengan manual override); endpoint JSON pratinjau `POST /planning/items/preview` yang memanggil fungsi mesin; lock global `is_baseline_locked` dengan endpoint 409; modal dengan validasi inline.
- Out: layar ringkasan (F07); UI tombol Kunci Baseline di Dashboard (F07 menampilkan, F06 menyediakan endpoint).

## 3. Traceability

- PRD user stories: §7.3, §7.4, §8.3 (lock), AC7 (sebagian: penolakan saat terkunci), AC10 (penugasan tim aktif).
- TRD requirements: FR6, FR7, FR11, FR19 (sebagian: galat validasi di form).
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §5 langkah 5, §6 (keputusan item dan cakupan), §7 (galat dan terkunci), §8 (`/planning`).
- Tables: [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) §4 `facility_areas`, `scopes`, `scope_work_items`, `work_item_team_assignments`, `project_settings`.

## 4. Dependencies

- Needs (before): F05.
- Unblocks (after): F07.

## 5. Tasks (index)

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | Layanan planning (CRUD Area/Cakupan/Item, penomoran rapat, pratinjau, lock) | `app/smp/services/planning.py` | done | - | agen |
| T02 | Controller rute `/planning` + mutasi + pratinjau JSON | `app/smp/controllers/planning.py` | done | T01 | agen |
| T03 | Tampilan `planning.html` + `planning.js` (modal, kebab, pratinjau langsung) | `app/smp/views/main/planning.html` | done | T02 | agen |
| T04 | Uji F06 (16 kasus) + smoke `qa-api.config.json` | `app/tests/test_planning.py` | done | T02 | agen |

## 6. Acceptance / DoD

- [x] `Qty Target > 0`, `0 ≤ Terpasang S/D ≤ Qty Target`, `Rencana Produksi > 0` (FR6); pelanggaran menjawab 4xx dengan pesan di form.
- [x] Produksi harian wajib diisi untuk setiap tim terpilih; `NULL` pada alokasi hanya untuk data lama dan ikut fallback item. Kapasitas item = Σ produksi tim.
- [x] `Sisa Qty > 0` tanpa tim aktif ditolak saat simpan (APP_FLOW §6).
- [x] ~~Menggeser atau menghapus cakupan menjaga nomor urut tetap `1..n`~~ — digantikan [12](12-planning-dates-overlap.md): urutan tidak lagi manual.
- [x] ~~Manual override tanggal mulai memutus rantai estafet~~ — digantikan [12](12-planning-dates-overlap.md): semua item memakai tanggal mulai sendiri.
- [x] Tim Non-Aktif tidak tampil di pilihan alokasi (AC10).
- [x] Item dengan tim Non-Aktif yang masih teralokasi ditandai error, tanpa bucket (D10).
- [x] Pratinjau memakai fungsi mesin yang sama; tidak ada rumus bobot di JavaScript (FR11).
- [x] Saat `is_baseline_locked = 1`, POST yang mengubah data menjawab 409 dan data tidak berubah (FR7, AC7).
- [x] Layar lulus `qa-gate` (G4) dan screenshot G5 (termasuk state terkunci).
- [x] `qa-api.config.json` diperbarui untuk rute baru: smoke 200 (`/planning`), 400 (validasi via pytest), 404 (area tidak ada via pytest), 401 (tanpa session via pytest).

## 7. Verify

- `pytest` untuk validasi FR6, 409 saat terkunci, dan kesamaan hasil pratinjau dengan hasil simpan (FR11).
- `node .opencode/scripts/qa-api.mjs --dir <backend-dir>` menampilkan PASS.
- `node .opencode/scripts/qa-gate.mjs` menampilkan PASS untuk layar `/planning`.

## 8. Risks & notes

- Lock global diuji sebagai satu saklar: perubahan apa pun di modul manapun harus gagal saat terkunci. Uji tiap rute yang mengubah data.
- Endpoint pratinjau adalah satu-satunya JSON (TRD §8). Bentuk request dan response ditulis di tugas T01 saat fitur dimulai.

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
