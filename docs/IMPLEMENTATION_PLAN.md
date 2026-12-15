# Implementation Plan — SMP Fase 1 (indeks)

Indeks satu halaman. Detail ada di `docs/implementations/NN-<fitur>.md`. Tugas per fitur dibuat saat fitur mulai (`docs/implementations/tasks/<fitur>/`).

## 0. Header

| Field | Value |
| --- | --- |
| Owner | Pemilik produk |
| Status | draft — menunggu review pemilik produk |
| Last updated | 2026-12-03 — Version v0.1 |
| Go-live | TBD (belum ada tanggal dari pemilik produk) |

## 1. Objectives & success measures

Menghasilkan aplikasi lokal Windows SMP Fase 1 yang memenuhi kriteria penerimaan PRD AC1–AC14 dan kebutuhan teknis TRD FR1–FR21.

- Ukuran sukses: 14 AC dan 21 FR masing-masing punya bukti (uji otomatis, uji alur, atau pemeriksaan build) yang tercatat di handoff.
- Pelacakan manfaat: TBD (belum ditentukan pemilik produk).

## 2. Scope & deliverables

- **In scope:** 10 layar dan 8 modul Fase 1 (`docs/APP_FLOW.md`), mesin baseline, laporan, ekspor, Salin Backup, dan build `SMP.exe` (`docs/TRD.md` §2).
- **Out of scope:** seluruh fitur Fase 2 (`docs/PRD.md` §3 dan §13), termasuk deploy web dan manajemen pengguna.
- **Deliverables yang bisa diperiksa pemilik:**
  1. Folder `SMP` berisi `SMP.exe` (onedir).
  2. Layar Dashboard dengan total bobot `100,00%` dan tombol Kunci Baseline.
  3. Laporan Kurva-S, Alur Tim, Area, Produktivitas, serta berkas CSV, Excel, dan SVG.
  4. Berkas salinan basis data hasil Salin Backup.

## 3. Phases & milestones

| Phase | Goal | Milestone (exit criteria) | Status |
| --- | --- | --- | --- |
| P1 | Fondasi dan akses | Login berjalan, migrasi 13 tabel jalan dari basis data kosong, katalog Tim dan Jenis Item tersimpan | todo |
| P2 | Mesin dan perencanaan | AC1–AC5 dan AC7 lulus uji `engine`; Area, Cakupan, Item tersimpan dan baseline bisa dikunci | todo |
| P3 | Laporan dan ekspor | AC8, AC9, dan AC14 terbukti; Dashboard menampilkan total bobot | todo |
| P4 | Rilis lokal | Smoke check TRD §11 lulus pada hasil build `SMP.exe` | todo |

## 4. Features (index)

| # | Feature | Spec file | Status | Depends on |
| --- | --- | --- | --- | --- |
| 01 | Fondasi data dan konfigurasi | [implementations/01-fondasi.md](implementations/01-fondasi.md) | todo | - |
| 02 | Setup awal, login, dan otorisasi | [implementations/02-auth.md](implementations/02-auth.md) | todo | 01 |
| 03 | Master Tim dan Jenis Item | [implementations/03-katalog.md](implementations/03-katalog.md) | done | 02 |
| 04 | Kalender kerja | [implementations/04-kalender.md](implementations/04-kalender.md) | done | 02 |
| 05 | Mesin baseline | [implementations/05-mesin-baseline.md](implementations/05-mesin-baseline.md) | done | 03, 04 |
| 06 | Area, Cakupan, Item, dan lock baseline | [implementations/06-area-item.md](implementations/06-area-item.md) | done | 05 |
| 07 | Laporan dan ringkasan | [implementations/07-laporan.md](implementations/07-laporan.md) | todo | 06 |
| 08 | Ekspor CSV, Excel, dan SVG | [implementations/08-ekspor.md](implementations/08-ekspor.md) | todo | 07 |
| 09 | Salin Backup | [implementations/09-salin-backup.md](implementations/09-salin-backup.md) | todo | 07 |
| 10 | Rilis lokal Windows | [implementations/10-rilis-lokal.md](implementations/10-rilis-lokal.md) | todo | 08, 09 |

## 5. Dependencies & critical path

- Fitur 03 dan 04 berjalan paralel setelah 02. Keduanya masuk mesin 05.
- **Critical path:** 01 → 02 → 03 → 05 → 06 → 07 → 08 → 10. Fitur 04 tidak kritis (selesai sebelum 03 pun tidak mempercepat rilis).
- Fitur 09 tidak kritis, tetapi harus selesai sebelum 10.

```mermaid
flowchart LR
  F01 --> F02 --> F03 --> F05 --> F06 --> F07
  F02 --> F04 --> F05
  F07 --> F08 --> F10
  F07 --> F09 --> F10
  classDef crit fill:#ffe0b2,stroke:#e65100,stroke-width:2px;
  class F01,F02,F03,F05,F06,F07,F08,F10 crit
```

## 6. Risk register

Risiko eksekusi saja. Risiko produk: [PRD.md](PRD.md) §9. Risiko teknis: [TRD.md](TRD.md) §12.

| Risk | L | I | Trigger / contingency | Owner |
| --- | --- | --- | --- | --- |
| Estimasi fitur belum dikalibrasi | med | med | Fitur pertama lebih dari 2x estimasi: hitung ulang | Agen |
| Usulan agen belum disetujui (cache bobot 10^-6, endpoint pratinjau, kode berurutan) | low | high | Ditolak: ubah skema dan mesin sebelum F05 | Pemilik produk |
| PyInstaller atau antivirus memblokir `SMP.exe` | med | med | Gagal smoke check F10: pakai rencana B Python tertanam | Agen |

## 7. RACI

| Area | R | A | C | I |
| --- | --- | --- | --- | --- |
| Keputusan produk | Pemilik | Pemilik | Agen | Agen |
| Kode dan uji per fitur | Agen | Pemilik | reviewer | Pemilik |
| Bukti gerbang | Agen | Pemilik | - | Pemilik |

Verifikasi tidak didelegasikan. Agen menjalankan dan mencatat buktinya sendiri.

## 8. Resources & timeline

- Tim: 1 pemilik produk (review, keputusan), 1 agen implementasi.
- Estimasi kasar: sekitar 22 hari kerja agen (belum dikalibrasi). Tanggal dan go-live: TBD.

## 9. Gates (entry / exit / go-live / handoff)

| Gate | Criteria (must pass) | Evidence | Decision owner |
| --- | --- | --- | --- |
| Exit P1 | Login dan setup lulus AC12; migrasi 13 tabel dari basis kosong; katalog tersimpan | Hasil uji, `handoff.mjs` PASS, `qa-api` PASS untuk server | Pemilik produk |
| Exit P2 | AC1–AC5, AC7 lulus uji mesin; lock global menolak perubahan | Output pytest dan vektor uji AC1 (58,62% / 41,38%) | Pemilik produk |
| Exit P3 | AC8, AC9, AC14 terbukti; Dashboard total `100,00%` | Screenshot G5 dan berkas ekspor yang dibuka ulang | Pemilik produk |
| Go-live | Smoke check TRD §11 lulus pada hasil build | Catatan lima langkah smoke check | Pemilik produk |
| Handoff | Folder build, folder data, dan panduan singkat diserahkan | Handoff PASS, daftar berkas | Pemilik produk |

## 10. Cadence & change control

- Setiap akhir fase: agen menulis handoff (`CLASS:`, `VERIFY:`, `GRAPH:`, `DELEGATION:`) dan menjalankan `handoff.mjs`.
- Perubahan lingkup: keputusan baru di [PRD.md](PRD.md) §13 dan catatan di [audit-2026-12-03.md](audit-2026-12-03.md). `prototype/` tidak diubah.

## 12. Definition of done (project level)

- Semua 21 FR dan 14 AC punya bukti yang tercatat.
- Layar UI lulus `qa-gate` (G4) dan screenshot G5.
- Server lulus `qa-api` (smoke 200, 400, 404, dan 401).
- Smoke check TRD §11 lulus pada hasil build.

## 13. Links

- Specs: [PRD.md](PRD.md) · [TRD.md](TRD.md) · [APP_FLOW.md](APP_FLOW.md) · [BACKEND_SCHEMA.md](BACKEND_SCHEMA.md) · [DESIGN.md](DESIGN.md) · [STACK.md](STACK.md)

## 14. Fase berikutnya — bobot berbasis nilai kontrak per item (belum dikerjakan)

Status: **direncanakan**, di luar lingkup Fase 1. Catatan 2026-12-15. Bobot tetap memakai **effort (MH)** selama data nilai kontrak belum ada; implementasi saat ini sudah berjalan dan tidak perlu diubah.

**Keputusan arah.** Kalau nilai kontrak dipakai sebagai dasar bobot, pakai **nilai kontrak per item** dengan penyebut **jumlah nilai item yang dikelola aplikasi**, bukan nilai kontrak total proyek. Sebabnya: aplikasi ini hanya merencanakan progres pengerjaan item; progres dokumen dan lingkup lain tidak dilacak di sini. Memakai nilai kontrak proyek sebagai penyebut membuat Σ bobot < 100% dan merusak invarian 100,000000% yang diandalkan dashboard, kurva-S, area plan, produktivitas, serta `tests/test_engine.py::test_ac7_total_weight_stays_full`.

**Alasan effort tidak selamanya cukup.** `effort = n_teams × durasi × 8`, jadi bobot item naik saat tim ditambah meski pekerjaannya sama, dan kurva-S historis bergeser setiap qty atau `daily_plan` diubah. Nilai kontrak (BOQ) stabil dan bisa diaudit.

**Titik perubahan saat dikerjakan:**
1. Data — kolom `contract_value` (integer rupiah) di `scope_work_items`, migrasi, dan input di form Rencana Kerja.
2. Engine — `_assign_weights()` memakai basis nilai kontrak lewat `_ItemPlan`; durasi, jadwal, dan `effort_mh` tidak berubah karena effort tetap dipakai untuk penjadwalan.
3. Bagian terpasang dan bucket — `installed_weight = nilai × installed_to_date / qty_target`; bobot bucket harian proporsional `planned_qty`, sisa pembulatan diserap bucket terakhir.
4. Ekspor Excel — kolom `DASAR!B` berisi nilai kontrak (judul "NILAI KONTRAK (Rp)"); rumus BOBOT dan PROGRES tidak berubah.

**Aturan pengaman:**
- Dasar bobot adalah satu saklar tingkat proyek (EFFORT | KONTRAK), bukan pilihan per item. Item tanpa nilai akan berbobot 0 dan hilang dari kurva tanpa peringatan.
- Pindah ke mode kontrak hanya jika semua item punya nilai > 0; guard `total <= 0` sudah ada di mesin.
- Rupiah disimpan sebagai integer, jangan float, agar pembulatan 100% deterministik.
- Dasar bobot harus sama di aplikasi dan ekspor Excel; kalau hanya satu sisi diganti, angka layar dan Excel berbeda.
- Bila manajemen butuh angka level proyek, tambahkan setelan "porsi lingkup aplikasi terhadap proyek (%)" sebagai faktor tampilan (`progres app × porsi`), jangan disimpan ke bobot.

**Keputusan yang belum diambil:** pemicu/ambang kapan pindah mode, dan apakah nilai kontrak boleh diubah setelah progres berjalan (perubahan akan menggeser bobot seluruh item secara retroaktif).
