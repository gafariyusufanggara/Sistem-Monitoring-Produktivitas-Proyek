---
feature: mesin-baseline
status: done
depends-on: [katalog, kalender]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 3d (perkiraan kasar, belum dikalibrasi)
---

# 05 — Mesin baseline

## 1. Goal

Satu fungsi Python murni menghitung ulang seluruh baseline proyek (durasi, tanggal, estafet, bucket harian, effort, dan bobot) lalu menulis ulang tabel hasil dalam satu transaksi.

## 2. Scope

- In: `engine.py` tanpa Flask; `recalculate()` yang menulis ulang `daily_plan_buckets` dan kolom hasil `scope_work_items`; kuantitas bilangan bulat berskala 10^-3 dengan `Decimal` di batas masukan; effort bilangan bulat `8 × N × hari`; bobot dihitung dari effort, bukan dari bobot tersimpan; cache bobot disimpan sebagai persen × 10^6; item bermasalah (tim Non-Aktif masih teralokasi, D10) tanpa bucket dan tanpa menggeser estafet; uji vektor AC1–AC5 dan AC7 (bagian mesin).
- Out: UI, endpoint pratinjau (F06), idle time dan overlap (F07).

## 3. Traceability

- PRD user stories: §8.1–§8.3, AC1–AC5, AC7 (bagian mesin).
- TRD requirements: FR8, FR9, FR10; FR11 memakai fungsi ini (dipasang di F06).
- Screens / flow: tidak ada layar. Dipanggil dari [APP_FLOW.md](../APP_FLOW.md) §9 (setiap mutasi).
- Tables: [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) §4 `scope_work_items` (hasil), `daily_plan_buckets`; aturan di §5 dan §7.

## 4. Dependencies

- Needs (before): F03 (jenis item), F04 (kalender).
- Unblocks (after): F06.

## 5. Tasks (index)


| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | Mesin hitung ulang murni: sisa, durasi, effort, bobot, estafet, bucket harian | `app/smp/services/engine.py` | done | - | agen |
| T02 | Uji vektor AC1–AC5, AC7, distribusi multi-tim, rollback | `app/tests/test_engine.py` | done | T01 | agen |

## 6. Acceptance / DoD

- [x] AC1: Support 136 MH → 58,62%, Welding 96 MH → 41,38%, total 232 MH dan 100,00% (uji persis).
- [x] AC2: `Sisa Qty = 0` → durasi 0, status Selesai (Pre-System), bobot 0%.
- [x] AC3: tanggal selesai melewati Minggu, Sabtu libur, dan Libur Nasional.
- [x] AC4 (bagian estafet): item urutan ke-2+ mulai hari kerja pertama setelah item sejenis selesai; skip logic bekerja.
- [x] AC5: total bucket harian = `Sisa Qty` pada item yang di-cap (vektor seed prototipe WI_1: 370 = 61×6+4).
- [x] AC7 (bagian mesin): mengubah tim, Rencana Produksi, atau Qty Target mengembalikan total bobot ke 100,00%.
- [x] Σ bobot item = 100,00% untuk seluruh vektor uji (FR10).
- [x] Kegagalan di tengah hitung ulang mengembalikan data dan tabel hasil ke keadaan semula (FR9).
- [x] `mypy` pada `engine.py` dan `models.py` 0 galat; cakupan uji `engine.py` ≥ 90% baris (TRD §4).

## 7. Verify

- `pytest` untuk vektor AC1–AC5, AC7, dan uji rollback transaksi.
- `mypy` dan `coverage` sesuai `STACK.md` Verify.

## 8. Risks & notes

- Drift pembulatan (D14): prototipe menjumlah 95,1316 vs 95,1475. Mesin baru tidak membulatkan per bucket.
- Usulan agen belum disetujui: skala 10^-3 sudah disetujui, tetapi cache bobot 10^-6 masih usulan (TRD §6). Bila ditolak, F05 berubah.

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
