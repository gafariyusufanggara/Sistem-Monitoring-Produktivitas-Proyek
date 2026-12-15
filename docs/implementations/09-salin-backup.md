---
feature: salin-backup
status: todo
depends-on: [laporan]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 0.5d (perkiraan kasar, belum dikalibrasi)
---

# 09 — Salin Backup

## 1. Goal

Admin menekan satu tombol di Dashboard dan mendapat salinan basis data di folder `backups`. Salinan itu bisa dipulihkan dengan menyalin kembali berkasnya.

## 2. Scope

- In: tombol **Salin Backup** di Dashboard; salinan `backups/smp-<tanggal-jam>.db` di dalam folder data; toast konfirmasi dengan nama berkas; galat jika folder tidak bisa ditulis.
- Out: pemulihan lewat UI (pemulihan = salin kembali berkas); retensi otomatis salinan manual (lihat §8).

## 3. Traceability

- PRD user stories: §13 no. 11 (keputusan), AC14.
- TRD requirements: FR21.
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §3 (tombol Salin Backup), §5 (tidak ada langkah khusus; tombol di Dashboard), §9 (Salin Backup).
- Tables: tidak ada tabel baru; salinan berasal dari berkas basis data.

## 4. Dependencies

- Needs (before): F07 (Dashboard), F01 (lokasi folder data).
- Unblocks (after): F10.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | TBD (dipecah saat fitur dimulai) | — | todo | - | agen |

## 6. Acceptance / DoD

- [ ] Klik tombol membuat berkas salinan di `backups` (AC14).
- [ ] Berkas salinan bisa dibuka sebagai basis data SQLite dan memuat 13 tabel.
- [ ] Salinan dibuat dengan API backup SQLite, bukan salin berkas mentah saat ada transaksi terbuka.
- [ ] Tombol tidak mengubah data tersimpan.
- [ ] Folder tidak bisa ditulis: toast galat dan tidak ada berkas kosong.

## 7. Verify

- `pytest` membuat salinan, membukanya, dan menghitung tabel.
- Uji manual: klik tombol, lalu buka berkas dengan alat SQLite.

## 8. Risks & notes

- **Terbuka:** retensi salinan manual belum ditetapkan. TRD §11 mengatur 3 berkas hanya untuk backup pra-migrasi. Usulan agen: salinan manual tidak dihapus otomatis. Pemilik produk perlu menyetujui.

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
