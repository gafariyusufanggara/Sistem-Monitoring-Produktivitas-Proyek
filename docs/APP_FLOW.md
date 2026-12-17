# APP_FLOW — Sistem Monitoring Produktivitas Proyek (SMP), Fase 1

## 0. Header

| Field | Value |
| --- | --- |
| Dokumen | Perjalanan pengguna seluruh aplikasi (kumpulan 8 alur tugas) |
| Type | user flow (task flow untuk tiap alur di §3) |
| Persona | Admin — satu-satunya peran operasional Fase 1 (PRD §5.1) |
| Covers (PRD) | §3 In-scope, §6 navigasi, §7–§9, AC1–AC14 |
| Status | draft — menunggu review pemilik produk |
| Last updated | 2026-12-03 — Version v0.1 |
| Related | [PRD.md](PRD.md) · [TRD.md](TRD.md) · [BACKEND_SCHEMA.md](BACKEND_SCHEMA.md) · [DESIGN.md](DESIGN.md) |

**Batas dokumen.** PRD memuat cerita pengguna; dokumen ini memuat **bagaimana pengguna bergerak** menyelesaikan satu tugas. Perilaku, bukan gaya visual (gaya di [DESIGN.md](DESIGN.md)). Rincian kolom/relasi data ada di [BACKEND_SCHEMA.md](BACKEND_SCHEMA.md) — dokumen ini hanya menautkan, tidak mendefinisikan ulang field. Jalur permintaan teknis (data flow) ada di [TRD.md](TRD.md) §5.

## 1. Goal & scope

- **Goal (outcome):** Admin menyusun baseline rencana Fase 1 — Tim, Jenis Item, Kalender, Area → Cakupan → Item beserta alokasi tim — lalu **mengunci baseline** dan membaca laporan rencana (Kurva-S, alur tim, produktivitas) serta mengekspornya. "Selesai" = baseline terkunci, total bobot `100,00%`, laporan dan ekspor tersedia.
- **In scope:** 10 permukaan aplikasi — Setup Awal, Login, Dashboard, Rencana Progress, Rencana Kerja, Rencana Area, Rencana Produktivitas, Area & Pekerjaan, Tim & Item Pekerjaan, Kalender Kerja.
- **Out of scope:** seluruh fitur Fase 2 — peran lapangan, manajemen pengguna & RBAC, Daily Progress Report aktual, deviasi Kurva-S aktual vs rencana, deploy web (PRD §13). Tidak ada alur untuk fitur tersebut di dokumen ini.

## 2. Preconditions & postconditions

- **Preconditions (umum):** aplikasi lokal berjalan (`SMP.exe` atau `python app.py`), browser terbuka di `127.0.0.1` (PRD AC13). Basis data baru → tabel `users` kosong → `/setup`.
- **Preconditions (perubahan data):** pengguna login sebagai Admin; baseline berstatus **Draft** (belum dikunci).
- **Postconditions (sukses):** perubahan tersimpan dalam **satu transaksi**, baseline dihitung ulang penuh, total bobot kembali `100,00%`, pengguna melihat toast konfirmasi dan baris yang berubah berkedip halus (DESIGN.md).
- **Postconditions (batal):** tidak ada yang tersimpan; form tetap terbuka dengan input utuh dan galat inline.
- **Postconditions (tinggalkan):** data yang sudah di-commit tetap ada di folder data; perubahan yang belum disimpan hilang saat halaman ditinggalkan (tidak ada autosave).

## 3. Entry points

| Entry point | Type | User context / intent | Landing screen |
| --- | --- | --- | --- |
| Dobel-klik `SMP.exe`, basis data kosong | direct | Pertama kali: buat akun Admin + nama proyek | `/setup` |
| Dobel-klik `SMP.exe`, sudah ada pengguna | direct | Kembali bekerja: harus login | `/login` |
| Setelah login berhasil | direct | Masuk ke ringkasan | `/` (Dashboard) |
| Sidebar grup **Ringkasan** | direct | Membaca laporan rencana | `/`, `/progress`, `/work-plan`, `/area-plan`, `/productivity` |
| Sidebar grup **Perencanaan** | direct | Menyusun/mengubah parameter baseline | `/planning`, `/catalog`, `/calendar` |
| Sidebar grup **Sistem** | direct | Mencadangkan basis data dan memulihkan dari berkas backup | `/sistem` |
| Tombol ekspor (Rencana Progress / Produktivitas) | direct | Mengunduh matriks/diagram | halaman terkait |

## 4. Notation legend

Empat jenis node; **layar bukan node** — satu layar dapat memuat satu entry point, beberapa aksi, dan beberapa keputusan.

- **Entry** — titik mulai. **Action** — yang dilakukan pengguna (klik, isi, pilih, simpan). **Decision** — cabang pada kondisi. **End-state** — sukses, gagal, atau keluar.

## 5. Primary flow (happy path)

Penyusunan baseline end-to-end dalam satu sesi kerja. Alur rinci per tugas ada di §3 (peta masuk) dan §6–§9.

| # | Screen / state | User action | Advances via (hotspot) | Data shown / entered |
| --- | --- | --- | --- | --- |
| 1 | Setup Awal (`/setup`) | Isi Nama Proyek, Email, Kata Sandi | Tombol **Buat Akun Admin** | `project_settings.name`; `users.email`, `password_hash` |
| 2 | Login (`/login`) | Masukkan Email + Kata Sandi | Tombol **Masuk** | kredensial |
| 3 | Tim & Item Pekerjaan (`/catalog`) | Tambah Tim (kode, nama, jumlah orang, tugas utama, status); tambah Jenis Item (nama, satuan) | Segmented tab + tombol **Tambah** → modal **Simpan** | `teams.*`, `work_item_types.*` |
| 4 | Kalender Kerja (`/calendar`) | (opsional) liburkan Sabtu tertentu; tambah Libur Nasional | Klik tanggal → modal konfirmasi | `project_calendar_exceptions.*` |
| 5 | Area & Pekerjaan (`/planning`) | Tambah Area → Cakupan (nama) → Item (jenis, Qty Target, Terpasang S/D, Rencana Produksi, tim, tanggal mulai) | Tombol **Tambah** / menu kebab → modal **Simpan** | `facility_areas`, `scopes`, `scope_work_items`, `work_item_team_assignments` |
| 6 | Dashboard (`/`) | Periksa total bobot & estimasi selesai | — (baca) | bobot `100,00%`, estimasi selesai, ringkasan per area |
| 7 | Dashboard (`/`) | Kunci baseline | Tombol **Kunci Baseline** | `project_settings.is_baseline_locked = 1` |
| 8 | Rencana Progress (`/progress`) | Baca Kurva-S & matriks periode | Pilihan granularitas Harian/Mingguan/Bulanan | Kurva-S, matriks output, bobot periode/kumulatif |
| 9 | Rencana Produktivitas (`/productivity`) | Baca histogram personil & matriks | Pilihan periode + filter area | histogram personil, matriks harian/mingguan/bulanan |
| 10 | Rencana Progress / Produktivitas | Unduh | Tombol **Unduh CSV / Excel / SVG** | berkas unduhan |
| 11 | (end-state) | — | — | baseline terkunci; laporan dan ekspor tersedia |

## 6. Decision points

- Saat aplikasi dibuka: tabel `users` kosong → `/setup`; ada pengguna tetapi tanpa session → `/login`; sudah login → halaman tujuan.
- Saat menyimpan perubahan apa pun: baseline **terkunci** → ditolak (toast peringatan; HTTP 409 di server), tetap di halaman; **Draft** → simpan + hitung ulang penuh.
- Saat menyimpan Item: `Sisa Qty = 0` → boleh tanpa tim, status **Selesai (Pre-System)**, Tgl. Mulai = Estimasi Tgl. Selesai (PRD D6, §8.2); `Sisa Qty > 0` tanpa tim aktif → validasi gagal; item bermasalah (tim Non-Aktif masih teralokasi, delta D10) → item tersimpan tetapi **ditandai error** dan tidak dijadwalkan.
- Cakupan tidak punya nomor urut manual: daftar diurutkan menurut tanggal mulai hasil jadwal; menghapus cakupan langsung menghitung ulang jadwal.
- Saat `Terpasang S/D > 0`: titik awal Kurva-S = **Bobot Terpasang** (PRD §8.1); bila `0`, kurva mulai dari `0,00%`.
- Saat menghapus entitas yang masih dipakai (tim teralokasi; jenis item dipakai tim atau item): ditolak dengan alasan, atau minta lepaskan alokasi lebih dulu.
- Saat `E(total) = 0` (belum ada item): semua bobot `0,00%`, tidak ada galat.

## 7. Alternate & error paths

| Trigger | Path | Recovery / next step |
| --- | --- | --- |
| Belum ada pengguna, buka rute lain | Dialihkan ke `/setup` | Selesaikan setup → `/login` |
| Tanpa session / session kedaluwarsa (12 jam) | 302 ke `/login` | Login → kembali ke halaman tujuan |
| Kode Tim ganda / nama Jenis Item sudah ada | Galat inline di modal | Perbaiki nilai, input lain dipertahankan |
| `Jumlah Orang < 1`, `Qty Target ≤ 0`, `Rencana Produksi ≤ 0`, `Terpasang S/D > Qty Target` | Galat inline pada field, simpan ditolak | Perbaiki nilai sesuai pesan |
| `Sisa Qty > 0` tanpa tim aktif | Galat inline pada field alokasi tim | Pilih minimal 1 tim aktif |
| Baseline terkunci | Semua tombol ubah nonaktif ("Hanya baca"), toast peringatan | Hanya **Buka Kunci** dan logout yang aktif |
| Item bermasalah (D10) | Badge error di daftar item; tanpa bucket; tanggal selesai kosong | Perbaiki alokasi tim, hitung ulang |
| Galat server 4xx/5xx saat simpan | State galat + toast; data tidak berubah (transaksi dibatalkan) | Ulangi; bila tetap, periksa `logs/app.log` |
| Ekspor gagal / berkas kosong | Toast galat | Ulangi setelah halaman selesai dimuat |
| Hasil kosong (belum ada item) | State kosong + ajakan menuju Area & Pekerjaan; total bobot `0,00%` | Tambah item pertama |
| Jaringan/`waitress` tidak merespons | Halaman galat browser | Mulai ulang aplikasi; data aman di folder data |
| Pengguna menutup browser di tengah form | Perubahan belum tersimpan hilang | Buka ulang; input ulang |

## 8. Screen states

| Screen | Empty | Loading | Error | Success | Partial / permission (locked) |
| --- | --- | --- | --- | --- | --- |
| Setup Awal (`/setup`) | field kosong, tombol nonaktif sampai valid | tombol **Buat Akun Admin** memuat | galat inline (email tidak valid, sandi < 8) | redirect ke `/login` dengan toast | `/setup` → 404 bila `users` sudah ada |
| Login (`/login`) | form kosong | tombol **Masuk** memuat | "Email atau kata sandi salah" (tanpa membocorkan mana) | masuk ke Dashboard | — |
| Dashboard (`/`) | belum ada item → bobot `0,00%`, kartu area kosong | skeleton kartu | toast galat baca data | KPI + ringkasan per area | tombol **Kunci/Buka Kunci** sesuai status; **Salin Backup** tetap aktif |
| Rencana Progress (`/progress`) | belum ada bucket → kurva datar `0,00%` | skeleton chart + tabel | toast galat; tabel alternatif tetap tampil | Kurva-S + matriks | filter area/granularitas tetap aktif |
| Rencana Kerja (`/work-plan`) | belum ada penugasan → kanvas kosong + pesan | skeleton kanvas | toast galat | alur tim + Gantt + idle/overlap | filter area/tim aktif |
| Rencana Area (`/area-plan`) | belum ada item per area → lane kosong | skeleton lane | toast galat | lane per jenis item + rantai estafet | pilih area tetap aktif |
| Rencana Produktivitas (`/productivity`) | belum ada data → matriks kosong, histogram `0` | skeleton | toast galat | matriks + histogram + alur tim | filter periode/area aktif |
| Area & Pekerjaan (`/planning`) | belum ada area → state kosong + **Tambah Area** | skeleton daftar | galat inline / toast | daftar area → cakupan → item ter-update | terkunci → "Hanya baca", tombol tambah/kebab disembunyikan |
| Tim & Item Pekerjaan (`/catalog`) | grid kartu kosong + **Tambah** | skeleton grid | galat inline / toast | grid kartu tim/jenis item | terkunci → kartu tanpa kebab, label "Hanya baca" |
| Kalender Kerja (`/calendar`) | kalender tahun berjalan tanpa pengecualian | skeleton grid | toast galat | grid 12 bulan + daftar libur | terkunci → tanggal tidak dapat diklik-ubah |

> State **empty / loading / error** wajib ada untuk setiap permukaan async (PRD AC11, DESIGN.md). Chart selalu punya tabel data alternatif semantik (DESIGN.md).

## 9. Data per step (yang dilihat / diisi pengguna)

| Step / alur | Reads (sumber) | Writes / submits | Catatan validasi |
| --- | --- | --- | --- |
| Setup Awal | status `users` kosong | `project_settings.name`; `users(email, password_hash, role_id=ADMIN)`; basis data dinamai ulang `data/<slug-proyek>.db` + `data/database.json` | email unik & valid; sandi ≥ 8; hanya sekali (lalu `/setup` 404) |
| Login | `users` (email, `password_hash`, `is_active`) | session cookie | `is_active = 0` → ditolak |
| Tambah/ubah Tim | `teams` | `teams(code, name, headcount, primary_work_item_type_id, status)` | `code` unik; `headcount ≥ 1`; tugas utama informasional |
| Tambah/ubah Jenis Item | `work_item_types` | `work_item_types(name, default_uom)`; `code` sistem | `name` unik; satuan wajib |
| Kalender (Sabtu/libur) | `project_calendar_exceptions` | `(calendar_date, day_type, description)` | Minggu tidak dapat diubah; `INACTIVE_SATURDAY` hanya untuk Sabtu |
| Tambah/ubah Area | `facility_areas` | `facility_areas(name, description)`; `code` sistem | nama wajib; kode berurutan `AREA-01` |
| Tambah/ubah Cakupan | `scopes` | `scopes(name)`; `code` sistem | nama wajib; urutan internal otomatis |
| Tambah/ubah Item (manual override tanggal mulai: centang lalu isi Tgl. Mulai; PRD AC4) | `work_item_types`, `teams` (aktif) | `scope_work_items(qty_target, installed_to_date, daily_plan_per_team, planned_start_date, is_start_date_overridden)`; `work_item_team_assignments` | `qty_target > 0`; `0 ≤ terpasang ≤ qty_target`; `daily_plan_per_team > 0`; `Sisa Qty > 0` → ≥ 1 tim aktif |
| Pratinjau Item (live) | hasil mesin via endpoint pratinjau (TRD FR11) | — (read-only) | angka pratinjau = hasil mesin setelah simpan |
| Dashboard (baca) | `scope_work_items` (hasil), `project_settings` | — (kecuali **Salin Backup**, **Kunci/Buka Kunci**) | total bobot `100,00%`; MH tidak ditampilkan |
| Buat Backup | berkas basis data di folder data | berkas salinan `backups/manual-<tanggal-jam>.db` | tanpa mengubah data (PRD AC14) |
| Rencana Progress / Produktivitas (baca) | `daily_plan_buckets`, kolom hasil `scope_work_items` | — (kecuali ekspor) | filter tidak mengubah data tersimpan |
| Ekspor | tabel hasil (baseline sama dengan tampilan) | berkas CSV/Excel/SVG | isi berkas = tampilan |

> Man-Hours (`effort_mh`, `installed_effort_mh`, `planned_effort_mh`) **tidak pernah** ditampilkan di layar mana pun (PRD §8.1, TRD FR16). Yang tampil hanya bobot %, satuan, hari kerja, dan personil.

## 10. Diagram

**Derived view** — cermin tabel §3, §5–§9; tabel yang berwenang. Bila berbeda, tabel menang.

**(a) Navigasi utama & gerbang masuk:**

```mermaid
flowchart TD
  E1(["Dobel-klik SMP.exe"]) --> D0{"users kosong?"}
  D0 -->|ya| S1["Setup Awal /setup"]
  D0 -->|tidak| S2["Login /login"]
  S1 -->|"Buat Akun Admin"| S2
  S2 -->|"Masuk"| DB["Dashboard /"]
  DB --> RG["Ringkasan"]
  DB --> PR["Perencanaan"]
  RG --> P1["Rencana Progress /progress"]
  RG --> P2["Rencana Kerja /work-plan"]
  RG --> P3["Rencana Area /area-plan"]
  RG --> P4["Rencana Produktivitas /productivity"]
  PR --> M1["Tim & Item Pekerjaan /catalog"]
  PR --> M2["Kalender Kerja /calendar"]
  PR --> M3["Area & Pekerjaan /planning"]
  DB --> SYS["Sistem /sistem"]
  SYS -->|"Buat Backup"| BAK["Berkas backup dibuat"]
  SYS -->|"Pulihkan"| RST["Restore menunggu restart"]
  P1 -->|"Unduh"| EXP["CSV / Excel / SVG"]
  P4 -->|"Unduh"| EXP
```

**(b) Alur perubahan data → hitung ulang → laporan:**

```mermaid
flowchart TD
  A(["Admin di layar Perencanaan"]) --> B["Buka modal tambah/ubah"]
  B --> C{"Baseline terkunci?"}
  C -->|ya| X1["Tolak: toast + Hanya baca"]
  C -->|tidak| D["Isi form + pratinjau live"]
  D --> F{"Validasi lolos?"}
  F -->|tidak| G["Galat inline; input dipertahankan"]
  G --> D
  F -->|ya| H["Simpan: satu transaksi"]
  H --> I["Mesin hitung ulang baseline penuh"]
  I --> J["Tulis ulang tabel hasil; bobot ke 100,00%"]
  J --> K["303 redirect + toast sukses"]
  K --> L["Baca laporan / ekspor dari tabel hasil"]
  L --> END1(["Selesai"])
  X1 --> END2(["Kembali ke layar"])
```

## 11. Accessibility & edge considerations

- **Keyboard / screen reader:** setiap alur dapat diselesaikan tanpa tetikus; modal `<dialog>` memindahkan fokus ke judul/aksi, `Esc` menutup, fokus kembali ke pemicu; `:focus-visible` instan (DESIGN.md). Tab katalog memakai `role="tablist"` + `aria-selected`; tombol pilihan `aria-pressed`.
- **Reduced motion / layar kecil:** transisi hanya opacity/transform dan patuh `prefers-reduced-motion`; tabel menjadi kartu bertumpuk di bawah 600px tanpa gulir horizontal (1280×800 dan 1920×1080 jadi target NFR).
- **Salinan galat & kosong (bahasa polos):** mis. "Nama cakupan wajib diisi.", "Sisa Qty masih ada — pilih minimal satu tim aktif.", "Belum ada item pekerjaan. Tambah Area lalu Item untuk mulai." Pesan menyebut sebab + perbaikan dalam satu kalimat (DESIGN.md).
- **Offline:** seluruh aset (font, Plotly.js) lokal; alur tidak bergantung jaringan (TRD FR13).

## 12. Open questions

Tidak ada pertanyaan terbuka. Keputusan yang memengaruhi alur sudah dijawab pemilik produk 2026-12-03:

- Setup Awal = **akun + nama proyek** (email, kata sandi, nama proyek); Tanggal Mulai Proyek diambil dari Tgl. Mulai item urutan ke-1. Nama proyek tidak diubah di Fase 1 *(usulan agen; belum disetujui pemilik produk)*.
- Sisa hari terakhir item multi-tim dibagi **merata**, sisa pembagian ke tim urutan lebih awal (TRD FR8) — memengaruhi tampilan bucket di Rencana Kerja.
- Backup & Restore ada di grup **Sistem** (PRD AC14, TRD FR21–FR22), bukan tombol di Dashboard. Restore diterapkan saat aplikasi start berikutnya, setelah backup `pre-restore` dibuat dan diverifikasi.
- Session 12 jam; kata sandi minimal 8 karakter (TRD §4).

## 13. Links

- Upstream: [PRD.md](PRD.md) · [TRD.md](TRD.md)
- Data: [BACKEND_SCHEMA.md](BACKEND_SCHEMA.md)
- Visual: [DESIGN.md](DESIGN.md)
- Stack: [STACK.md](STACK.md)
- Log keputusan: [audit-2026-12-03.md](audit-2026-12-03.md)
