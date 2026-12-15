---
feature: katalog
status: done
depends-on: [auth]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 2d (perkiraan kasar, belum dikalibrasi)
---

# 03 — Master Tim dan Jenis Item

## 1. Goal

Admin mengelola Master Tim dan Katalog Jenis Item dari satu layar. Data ini menjadi bahan alokasi item pada F06.

## 2. Scope

- In: CRUD Tim (kode, nama, jumlah orang, tugas utama informasional, status Aktif/Non-Aktif); CRUD Jenis Item (nama unik, satuan); kode Jenis Item dibuat sistem `WT-01`; tampilan grid kartu dengan strip KPI, segmented tab Tim/Jenis Item, pencarian, dan filter status (DESIGN.md).
- Out: alokasi tim ke item (F06); effort dan standar MH (tidak ada, PRD §13 no. 6).

## 3. Traceability

- PRD user stories: §7.1 (Master Tim dan Katalog), AC10 (sebagian: tim Non-Aktif).
- TRD requirements: FR4, FR16 (tidak ada label MH di UI), FR19 (toast dan state).
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §3 (Perencanaan), §5 langkah 3, §7 (galat kode ganda), §8 (`/catalog`).
- Tables: [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) §4 `teams`, `work_item_types`. Kode Jenis Item berurutan (D15).

## 4. Dependencies

- Needs (before): F02 (login dan CSRF).
- Unblocks (after): F05, F06.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | Rute `/catalog`, CRUD tim + jenis item, lock baseline | `app/smp/controllers/catalog.py`, `app/smp/services/catalog.py` | done | - | agen |
| T02 | Tampilan grid kartu, tab, filter, modal | `app/smp/views/main/catalog.html`, `app/smp/static/js/catalog.js` | done | T01 | agen |
| T03 | Uji validasi dan lock | `app/tests/test_catalog.py` | done | T01 | agen |

## 6. Acceptance / DoD

- [ ] Kode Tim ganda (tidak peka huruf besar) ditolak dengan pesan di modal (`teams.code`).
- [ ] Jumlah orang kurang dari 1 ditolak (FR4).
- [ ] Nama Jenis Item yang sama dengan item lain ditolak (keputusan pemilik, skema §7).
- [ ] Kode Jenis Item diberikan sistem berurutan `WT-01`, `WT-02` (D15).
- [ ] Tim berstatus Non-Aktif tercatat dan tidak muncul di daftar pilihan alokasi (AC10, diuji penuh di F06).
- [ ] Tidak ada kata atau label MH/effort di `templates/` dan `static/js/` (FR16).
- [ ] Saat baseline terkunci, tombol ubah nonaktif dan teks "Hanya baca" tampil (APP_FLOW §8).
- [ ] Layar lulus `qa-gate` (G4) dan screenshot G5.

## 7. Verify

- `pytest` untuk validasi FR4 dan kode berurutan.
- `rtk grep` atau `graphify query` untuk 0 label MH (FR16) sesuai `STACK.md` Verify.
- `node .opencode/scripts/qa-gate.mjs` menampilkan PASS.

## 8. Risks & notes

- Kode Tim dipilih Admin (unik), sedangkan kode Area, Cakupan, dan Jenis Item dibuat sistem (PRD §7.1). Keduanya berbeda by design.

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
