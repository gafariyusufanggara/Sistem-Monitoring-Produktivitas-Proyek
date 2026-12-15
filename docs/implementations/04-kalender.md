---
feature: kalender
status: done
depends-on: [auth]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 1.5d (perkiraan kasar, belum dikalibrasi)
---

# 04 — Kalender kerja

## 1. Goal

Admin melihat kalender tahun berjalan, meliburkan Sabtu tertentu, dan menambah Libur Nasional. Fungsi hari kerja efektif yang dihasilkan dipakai mesin baseline (F05).

## 2. Scope

- In: grid 12 bulan dengan pemilih tahun; Minggu selalu libur dan tidak bisa diubah; Sabtu default kerja, bisa diliburkan per tanggal (`INACTIVE_SATURDAY`); Libur Nasional per tanggal (`NATIONAL_HOLIDAY`); rentang tahun 2025–2027 yang melebar mengikuti tahun berjalan (prototipe, keputusan pemilik); fungsi `is_working_day(date)` dan `next_working_day(date)` dalam modul Python murni.
- Out: pengulangan tahunan otomatis (tidak ada, PRD §7.2); perhitungan durasi (F05).

## 3. Traceability

- PRD user stories: §7.2 (Kalender Kerja), AC6.
- TRD requirements: FR5.
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §5 langkah 4, §7 (Sabtu, Minggu), §8 (`/calendar`).
- Tables: [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) §4 `project_calendar_exceptions`; aturan di §5 (enum `day_type`).

## 4. Dependencies

- Needs (before): F02.
- Unblocks (after): F05.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | Rute `/calendar`, service kalender, validasi hari kerja | `app/smp/controllers/calendar.py`, `app/smp/services/calendar.py` | done | - | agen |
| T02 | Tampilan grid 12 bulan, pemilih tahun, legenda, modal libur | `app/smp/views/main/calendar.html`, `app/smp/static/js/calendar.js` | done | T01 | agen |
| T03 | Uji `is_working_day` / `next_working_day` dan rute kalender | `app/tests/test_calendar.py` | done | T01 | agen |

## 6. Acceptance / DoD

- [x] Minggu tidak dapat diubah; percobaan mengubahnya ditolak (AC6).
- [x] `INACTIVE_SATURDAY` pada hari bukan Sabtu ditolak (FR5).
- [x] Sabtu yang diliburkan tidak dihitung sebagai hari kerja oleh `next_working_day` (uji unit).
- [x] Pilihan tahun di luar rentang 2025–2027 menyesuaikan tahun berjalan (`Math.min` / `Math.max` pada prototipe, dicatat di TRD FR5).
- [x] Layar lulus `qa-gate` (G4) dan screenshot G5.

## 7. Verify

- `pytest` untuk `is_working_day` dan `next_working_day`, termasuk Sabtu libur dan Libur Nasional.
- `node .opencode/scripts/qa-gate.mjs` menampilkan PASS.

## 8. Risks & notes

- Tanggal disimpan `YYYY-MM-DD` tanpa zona waktu (TRD §12). Uji tahun pergantian dan Sabtu terakhir bulan.

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
