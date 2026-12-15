---
feature: rilis-lokal
status: todo
depends-on: [ekspor, salin-backup]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 2d (perkiraan kasar, belum dikalibrasi)
---

# 10 — Rilis lokal Windows

## 1. Goal

Dobel-klik `SMP.exe` membuka browser di `127.0.0.1`. Data tersimpan di folder `data/` di dalam folder aplikasi, dengan nama berkas basis data mengikuti nama proyek; salin folder `data/` sebelum mengganti folder aplikasi.

## 2. Scope

- In: `app.py` (tentukan folder data, jalankan migrasi, jalankan `waitress`, buka browser); PyInstaller spec mode `onedir`; default folder data `data/` di samping executable (`SMP_DATA_DIR` memindahkannya); nama basis data mengikuti slug nama proyek saat setup; kunci session dibuat acak pada jalan pertama dan disimpan di folder data; lima smoke check TRD §11.
- Out: deploy web dan server Linux (Fase 2); installer MSI.

## 3. Traceability

- PRD user stories: §13 no. 10 (deployment), AC13.
- TRD requirements: FR17, FR18 (verifikasi migrasi di exe), FR20 (verifikasi default di exe).
- TRD: §4 (startup < 5 s, ukuran 30–50 MB), §11 (smoke check), §12 (risiko antivirus).
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §3 (entry point dobel-klik).

## 4. Dependencies

- Needs (before): F08, F09 (semua fitur sudah lengkap).
- Unblocks (after): go-live.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | TBD (dipecah saat fitur dimulai) | — | todo | - | agen |

## 6. Acceptance / DoD

- [ ] `SMP.exe` membuka browser di `127.0.0.1` dalam 5 detik (AC13, TRD §4).
- [ ] Folder data kosong: `/setup` tampil (smoke 2).
- [ ] Setelah setup, Dashboard tampil dengan total bobot 100,00% (smoke 3).
- [ ] Mulai ulang aplikasi: login tetap diminta dan data masih ada (smoke 4).
- [ ] Folder aplikasi diganti versi baru: data masih ada (smoke 5, AC13).
- [ ] Folder aplikasi hasil build 30–50 MB (TRD §4).
- [ ] Tidak ada koneksi keluar saat aplikasi berjalan (offline, TRD FR13).
- [ ] `handoff.mjs` PASS dengan bukti lima smoke check.

## 7. Verify

- Jalankan `SMP.exe` di komputer bersih dan catat lima smoke check.
- Ganti folder aplikasi, jalankan ulang, cek data.

## 8. Risks & notes

- Antivirus atau SmartScreen dapat menandai exe PyInstaller (TRD §12). Rencana B: Python tertanam dengan `start.bat`.
- Build dilakukan di mesin pengembang; uji di komputer kedua bila tersedia (TBD, belum dikonfirmasi pemilik).

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) · [STACK.md](../STACK.md)
