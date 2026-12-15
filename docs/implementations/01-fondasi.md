---
feature: fondasi
status: todo
depends-on: []
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 2d (perkiraan kasar, belum dikalibrasi)
---

# 01 — Fondasi data dan konfigurasi

## 1. Goal

Aplikasi Flask kosong bisa dijalankan, membaca konfigurasi dari environment, membuat 13 tabel lewat migrasi, dan mencatat log ke folder data.

## 2. Scope

- In: application factory `app.py`; konfigurasi `SMP_DATA_DIR`, `SMP_HOST`, `SMP_PORT`, `DATABASE_URL` dengan default mode lokal; model SQLAlchemy untuk 13 tabel; migrasi Alembic; salinan basis data sebelum migrasi; log rotasi di `logs/app.log`; satu rute `/health` sebagai titik cek `qa-api`.
- Out: login dan setup (F02), UI apa pun, `launcher.py` dan PyInstaller (F10), dan seed data prototipe.

## 3. Traceability

- TRD requirements: FR18 (migrasi otomatis dan salinan sebelum migrasi), FR20 (konfigurasi environment).
- TRD: §7 (penyimpanan), §10 (log), §11 (migrasi dan lokasi folder data).
- Tables: [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) §4 (13 tabel), §11 (migrasi).
- Screens / flow: tidak ada.

## 4. Dependencies

- Needs (before): keputusan kuantitas `INTEGER` 10^-3 sudah disetujui (2026-12-03).
- Unblocks (after): F02, F03, F04.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | TBD (dipecah saat fitur dimulai) | — | todo | - | agen |

## 6. Acceptance / DoD

- [ ] `alembic upgrade head` pada basis data kosong membuat 13 tabel sesuai `BACKEND_SCHEMA.md` §4 (diperiksa lewat daftar tabel dan kolom).
- [ ] Menjalankan migrasi dua kali tidak mengubah data (idempoten).
- [ ] Sebelum migrasi yang mengubah skema, berkas `backups/app-<tanggal-jam>.db` dibuat dan bisa dibuka sebagai basis data.
- [ ] Variabel `SMP_DATA_DIR` mengubah lokasi basis data, log, dan backup tanpa mengubah kode.
- [ ] Log rotasi menulis `logs/app.log`, batas 1 MB, 3 berkas (TRD §10).
- [ ] Berkas `qa-api.config.json` dibuat di root backend pada perubahan yang sama, dengan smoke 200 (`/health`), 400, 404, dan 401 (401 hanya dihapus bila API tanpa auth; fitur ini tidak punya auth, jadi 401 dicatat sebagai N/A dengan alasan di config).
- [ ] `ruff check` 0 galat (STACK.md).

## 7. Verify

- Perintah sesuai bagian Verify di `.opencode/STACK.md` (uji migrasi dan `ruff`).
- `node .opencode/scripts/qa-api.mjs --dir <backend-dir>` menampilkan PASS, exit 0.

## 8. Risks & notes

- Migrasi berjalan otomatis (FR18): kegagalan di tengah harus mengembalikan basis data dari salinan. Diuji sebelum F02.
- Backup pra-migrasi memakai aturan retensi 3 berkas (TRD §11).

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
