# PRD — Sistem Monitoring Produktivitas Proyek

> Nama Sistem: **Sistem Monitoring Produktivitas Proyek** (nama generik; domain studi kasus Pipa Gas).
>
> Fase 1: Modul Perencanaan (Baseline Planning & Productivity Reporting)
>
> - **Versi:** 2.2 — target Fase 1: aplikasi lokal Windows untuk 1 pengguna (setup awal menggantikan CLI). Sebelumnya 2.1 — keputusan audit `docs/audit-2026-12-03.md`: Sabtu default kerja, lock baseline global, bobot tim-hari × 8 MH, login + Admin dari setup awal. Sebelumnya 2.0 (konsolidasi dari v1.3).
> - **Status:** Siap desain development — prototipe `prototype/` selesai dan dibekukan; perbedaan dengan prototipe tercatat di §13.
> - **Sumber:** `docs/DESIGN.md` (sistem visual), `docs/STACK.md` (stack), prototipe `prototype/`, arsip `docs/prd_sistem_monitoring_produktivitas_proyek_pipa_gas_v1_3_effort_based.md` (v1.3) dan `docs/sistem_desain_arsitektur_frontend_design_md.md`.
> - **Stack:** Flask + Jinja + SQLite (`docs/STACK.md`). Render di server, form POST + redirect, JS vanilla per halaman, tanpa build step.

---

## Daftar isi

1. [Ringkasan](#1-ringkasan)
2. [Tujuan & sukses Fase 1](#2-tujuan--sukses-fase-1)
3. [Ruang lingkup](#3-ruang-lingkup)
4. [Istilah & definisi](#4-istilah--definisi)
5. [Peran pengguna](#5-peran-pengguna)
6. [Arsitektur informasi & navigasi](#6-arsitektur-informasi--navigasi)
7. [Spesifikasi fungsional](#7-spesifikasi-fungsional)
8. [Aturan bisnis & rumus](#8-aturan-bisnis--rumus)
9. [Laporan & visualisasi](#9-laporan--visualisasi)
10. [Model data](#10-model-data)
11. [Perilaku antarmuka (IV)](#11-perilaku-antarmuka-iv)
12. [Kriteria penerimaan](#12-kriteria-penerimaan)
13. [Di luar lingkup (Fase 2) & keputusan](#13-di-luar-lingkup-fase-2--keputusan)
14. [Tautan dokumen](#14-tautan-dokumen)

---

## 1. Ringkasan

Sistem web internal untuk membangun **baseline rencana** produktivitas proyek konstruksi pipa gas. Pekerjaan terbagi ke **Area Fasilitas** dan **Cakupan** (*scope*) yang dijadwalkan dari tanggal mulai dan ketergantungan antar item, dikerjakan oleh beberapa tim lapangan. Sistem mencatat progres proyek berjalan sebagai ***cut-off* awal** (`Terpasang S/D`) dan menghitung **bobot otomatis berbasis effort** (`Jumlah Tim × Hari Kerja × 8 MH`) agar bobot total proyek selalu **100,00%** tanpa input manual, serta menjadwalkan tiap item dari tanggal mulai dan kalender kerja.

Fase 1 hanya mencakup perencanaan + laporan rencana. Input progres harian aktual, analisis deviasi, dan Kurva-S aktual adalah Fase 2.

## 2. Tujuan & sukses Fase 1

| # | Tujuan | Sukses bila |
| --- | --- | --- |
| T1 | Struktur hierarkis proyek terkelola penuh | Area → Cakupan → Item → Alokasi Tim dapat dibuat/diubah/dihapus tanpa rekayasa manual |
| T2 | *Cut-off* proyek berjalan tercatat | `Terpasang S/D` dapat dicatat per item dan `Sisa Qty` terhitung otomatis |
| T3 | Bobot otomatis & presisi | Total bobot semua item = `100,00%` setiap saat, tanpa kolom input bobot manual |
| T4 | Jadwal otomatis dari tanggal | Estimasi tanggal selesai dihitung dari tanggal mulai item + produksi tim, melewati hari non-kerja; ketergantungan item menggeser mulai bila perlu |
| T5 | Laporan rencana lengkap | Laporan harian/mingguan/bulanan + alur tim + idle time + histogram personil terbit dari baseline |
| T6 | Fondasi RBAC siap Fase 2 | Skema `users → roles → permissions` ada; Fase 1 dioperasikan peran tunggal Admin |

## 3. Ruang lingkup

### In-scope (Fase 1)

- Autentikasi login + RBAC-ready. Peran aktif: **Admin (full access)**. Akun Admin pertama dibuat lewat halaman **setup awal** saat aplikasi pertama kali dijalankan (`flask seed-admin` tetap tersedia untuk dev/CLI); manajemen pengguna dan tabel role/permission disiapkan untuk Fase 2.
- **Bentuk Fase 1: aplikasi lokal Windows untuk 1 pengguna** — satu folder aplikasi (Python + Flask dibundel, server `waitress`), dobel-klik → browser terbuka; tanpa instalasi dan tanpa internet. Data dan konfigurasi disimpan **di luar bundle** agar tidak hilang saat aplikasi diperbarui. Deploy web multi-pengguna bersama fitur peran = Fase 2, dengan kode yang sama (§13).
- **Master Tim Ringkas** — `Kode Tim`, `Nama Tim`, `Jumlah Orang dalam Tim`, `Tugas Utama` (informasional), `Status` Aktif/Non-Aktif.
- **Katalog Jenis Item Pekerjaan** — `Kode Unik Item`, `Nama Jenis Pekerjaan`, `Satuan (UoM)`. Tidak ada Standar Man-Hours per jenis item (§8.1).
- **Kalender Kerja** — Senin–Sabtu kerja; Minggu libur permanen; Sabtu default kerja (bisa diliburkan per tanggal); Hari Libur Nasional dapat didaftarkan.
- **CRUD Area Fasilitas, Cakupan (dengan `Nomor Urut`), dan Item Pekerjaan** per cakupan, termasuk *cut-off* `Terpasang S/D`, `Sisa Qty` otomatis, dan bobot otomatis.
- **Kalkulasi otomatis**: kapasitas tim, durasi sisa, estimasi tanggal selesai, penjadwalan dari tanggal + ketergantungan item, distribusi rencana harian (*daily bucketing*), bobot effort tim-hari × 8 MH.
- **Laporan**: matriks harian/mingguan (Senin–Minggu)/bulanan, transparansi bobot (satuan & %), Kurva-S baseline, diagram alur tim (flowchart + gantt), deteksi *idle time*, histogram personil.
- **Ekspor**: CSV/Excel (matriks) dan SVG (diagram).
- **Backup & Restore** — halaman **Sistem → Backup & Restore**: backup manual menyalin basis data ke folder `backups` di folder data; restore dari berkas backup ditandai sebagai *pending* dan diterapkan saat aplikasi dibuka kembali, dengan backup `pre-restore` otomatis (keputusan 11).

### Out-of-scope (Fase 2)

- Peran `Site Admin / Field Inputter` + pembatasan hak akses.
- Input Daily Progress Report aktual oleh tim lapangan.
- Pengurangan `Sisa Qty` dari transaksi harian, analisis deviasi (*variance*), Kurva-S aktual vs rencana.

## 4. Istilah & definisi

| Istilah | Arti |
| --- | --- |
| **Area Fasilitas** | Wilayah utama (contoh: *On Plot*, *Off Plot*). Jadwal item dihitung **terpisah per area**. |
| **Cakupan (Scope)** | Sub-zona dalam area (contoh: `CTI06`, `CTI07`, `CTI08`). Tidak punya nomor urut manual; urutan tampil mengikuti tanggal mulai hasil jadwal. |
| **Item Pekerjaan** | Satu jenis pekerjaan dalam satu cakupan (contoh: `CTI06 — Pipe Welding`). |
| **Terpasang S/D** | Volume kumulatif sudah terpasang **sebelum** baseline dibuat (*cut-off*). |
| **Sisa Qty** | `Qty Target − Terpasang S/D`. Dasar durasi sisa pekerjaan. |
| **Man-Hours (MH)** | Satuan effort. **1 tim bekerja 1 hari kerja = 8 MH**, sama untuk semua jenis pekerjaan (tidak per jenis item). |
| **Bobot (%)** | Persentase kontribusi effort item terhadap total effort proyek (pangsa tim-hari). Selalu hasil hitung, tidak diinput. |
| **Estafet** | Cakupan ke-2 dst. otomatis mulai di hari kerja pertama setelah item sejenis selesai di cakupan sebelumnya. |

## 5. Peran pengguna

### 5.1 Admin (satu-satunya peran operasional Fase 1)

Full access: kelola akun & parameter proyek, Master Tim, Katalog Jenis Item, Kalender Kerja, CRUD Area/Cakupan/Item, *Baseline Lock/Unlock*, akses + ekspor semua laporan.

### 5.2 Kesiapan RBAC Fase 2

`users → roles → permissions` (`role_permissions`). Fase 2 (peran lapangan) cukup lewat konfigurasi hak akses tanpa merombak inti. Fondasi ini tidak menjadi menu operasional pada Fase 1 karena hanya ada satu peran aktif. Saat Fase 2 dimulai, pengelolaan akun dan izin ditempatkan pada modul Administrasi yang terpisah dari Kalender Kerja.

## 6. Arsitektur informasi & navigasi

Satu *Application Shell*: **Fixed Left Sidebar** (`slate-900`) + **Sticky Top Bar**.

| Grup | Modul (label sidebar prototipe) | Isi pokok |
| --- | --- | --- |
| Ringkasan | Dashboard | Estimasi selesai proyek; bobot proyek (`100,00% Auto`); status + tombol Kunci Baseline (global); ringkasan per area; daftar Master Tim. Man-Hours tidak ditampilkan |
| Ringkasan | Rencana Progress | Kurva-S baseline; matriks output per periode; transparansi bobot |
| Ringkasan | Rencana Kerja | Alur pergerakan tim; Gantt jadwal tim; idle time; penanda overlap dan penugasan lintas spesialisasi |
| Ringkasan | Rencana Area | Rencana Area: jalur (*lane*) per jenis item per area, cakupan urut tanggal, penanda jadwal |
| Ringkasan | Rencana Produktivitas | Matriks harian/mingguan/bulanan; transparansi bobot; alur tim; histogram personil |
| Perencanaan | Area & Pekerjaan | CRUD Area berdasarkan nama (kode dibuat sistem); CRUD Cakupan berdasarkan nama + urutan naik/turun (kode dibuat sistem); CRUD Item Pekerjaan per cakupan |
| Perencanaan | Tim & Item Pekerjaan | Master Tim ringkas; Katalog Jenis Item |
| Perencanaan | Kalender Kerja | Kalender interaktif (Senin–Sabtu kerja; Minggu libur; Sabtu dapat diliburkan per tanggal); Hari Libur Nasional |
| Sistem | Backup & Restore | Backup manual basis data; pulihkan dari berkas backup saat aplikasi dibuka kembali; info lokasi data dan log |

Fase 1 tidak memiliki grup **Data Master** maupun **Laporan**. Tim, Jenis Item, dan Kalender Kerja berada langsung di bawah **Perencanaan** karena ketiganya mengatur parameter yang membentuk baseline; Rencana Produktivitas berada di **Ringkasan**. Grup **Sistem** berisi Backup & Restore dan diletakkan di bawah sidebar karena bukan alur kerja harian. RBAC tidak tampil sebagai menu Fase 1; pengguna dan hak akses ditempatkan pada modul Administrasi saat Fase 2 memerlukan peran lapangan.

Karakter visual (dari `DESIGN.md`): *Clean Enterprise Industrial SaaS*; `Inter` untuk UI; keluarga `Consolas` dengan `tabular-nums` untuk semua angka rekayasa; kartu dengan garis outline halus dan bayangan ringan, radius sesuai token `docs/DESIGN.md` (implementasi: `prototype/css/tokens.css`).

## 7. Spesifikasi fungsional

### 7.1 Master Tim Ringkas & Katalog Jenis Item

**Master Tim** — entitas terpusat tanpa nama personil individu.

| Field | Aturan |
| --- | --- |
| `Kode Tim` (contoh: *Tim Support 01*, *Tim Welding A*) | Unik |
| `Nama Tim` | Wajib |
| `Jumlah Orang dalam Tim` | Bulat positif (contoh: `6`) |
| `Tugas Utama` | Merujuk Jenis Item; **informasional saja** — ditampilkan saat memilih tim, **bukan pembatas penugasan** |
| `Status` | `Aktif` / `Non-Aktif` |
| `Hari Kerja` | Pilihan Senin–Minggu; default Senin–Sabtu (Minggu tetap libur proyek). Dipakai mesin saat menghitung durasi item |

**Katalog Jenis Item** — *single source of truth* nama dan satuan. Tidak menyimpan effort: 1 tim-hari = 8 MH untuk semua jenis (§8.1).

| Field | Aturan |
| --- | --- |
| `Nama Jenis Pekerjaan` (contoh: *Pipe Support*, *Pipe Welding*, *Pipe Erection*) | Wajib |
| `Satuan (UoM)` (contoh: *Unit*, *Joint*, *Meter*) | Wajib |

**Kode entitas.** `Kode Tim` diinput Admin dan unik. Kode Area, Cakupan, dan Jenis Item dibuat sistem otomatis dan hanya ditampilkan — Admin tidak pernah mengetiknya.

Perubahan jumlah tim, `Rencana Produksi`, `Qty Target`, atau `Terpasang S/D` pada sebuah item **otomatis menghitung ulang durasi, effort, dan bobot** semua item di semua cakupan.

### 7.2 Kalender Kerja

| Hari | Default | Pengecualian (Admin) |
| --- | --- | --- |
| Senin–Jumat | Hari Kerja | — |
| Minggu | Libur (permanen) | Tidak dapat diaktifkan |
| Sabtu | Hari Kerja | Tanggal tertentu diliburkan sebagai `INACTIVE_SATURDAY` |
| Libur Nasional | — | Ditambahkan sebagai `NATIONAL_HOLIDAY` |

### 7.3 Hierarki Area → Cakupan

- **Area Fasilitas**: CRUD bebas berdasarkan nama (contoh: *On Plot*, *Off Plot*); kode dibuat sistem. Penjadwalan berjalan **terpisah** per area.
- **Cakupan**: hanya `Nama` (kode `SC-xx` dibuat sistem). Tidak ada nomor urut manual; daftar dan timeline mengikuti tanggal mulai hasil jadwal.

### 7.4 Item Pekerjaan, *Cut-Off* & Pembobotan Otomatis

Admin tidak pernah mengetik bobot. Form item tidak berisi kolom bobot manual.

| Field | Tipe | Sifat | Aturan |
| --- | --- | --- | --- |
| **Jenis Item Pekerjaan** | Dropdown master | Wajib | Menarik `Satuan (UoM)` terkunci dari katalog |
| **Qty Target** | Desimal | Wajib, `> 0` | Volume total item di cakupan ini |
| **Terpasang S/D** | Desimal | Wajib, default `0`, `0 ≤ … ≤ Qty Target` | Volume kumulatif sudah terpasang (*cut-off*) |
| **Sisa Qty** | Desimal | Otomatis (read-only) | `Qty Target − Terpasang S/D` |
| **Total Kapasitas Harian** | Desimal | Otomatis (read-only) | `Σ Rencana Produksi tiap tim dialokasikan` |
| **Durasi (Hari Kerja)** | Bulat | Otomatis (read-only) | `⌈ Sisa Qty ÷ Total Kapasitas Harian ⌉`; `0` bila `Sisa Qty = 0` |
| **Bobot Item (%)** | Desimal | Otomatis (read-only) | Dari effort tim-hari internal (§8.1); akumulasi = `100,00%`. Effort/Man-Hours tidak ditampilkan |
| **Rencana Produksi** | Desimal | Wajib, `> 0` | Target output **per 1 tim / hari** (contoh: `6` = 1 tim → 6 satuan/hari); diisi untuk setiap tim yang dipilih |
| **Alokasi Tim** | Multi-select Master Tim | Wajib bila `Sisa Qty > 0` | 1+ tim aktif, fleksibel tanpa terkunci `Tugas Utama`; semua tim mulai tanggal sama, kapasitas tiap tim dapat berbeda |
| **Tgl. Mulai** | Tanggal | Manual / Otomatis | Urutan ke-1: manual. Urutan ke-2 dst.: otomatis (hari kerja pertama setelah item sejenis selesai sebelumnya); tersedia *manual override* (`is_start_date_overridden`) |
| **Estimasi Tgl. Selesai** | Tanggal | Otomatis | Dari `Tgl. Mulai` + durasi `Sisa Qty` + Kalender Kerja |

Pratinjau langsung (*live preview*) di form — sama dengan prototipe: `Volume item`, `Sisa Qty`, `Kapasitas (N tim)`, `Estimasi Durasi`, `Bobot (%)` terhitung begitu field berubah. Man-Hours tidak ditampilkan.

### 7.5 Timeline & Baseline
- **Timeline** menampilkan Gantt per item: batang jadwal saat ini, garis baseline, garis hari ini, penanda item kritis, dan kolom deviasi hari kerja terhadap baseline. Filter per area; skala Hari/Minggu/Bulan.
- **Simpan Baseline** menyalin tanggal mulai/selesai hasil hitung ke `baseline_start_date`/`baseline_end_date` pada semua item. Baseline hanya dapat disimpan/dihapus saat baseline belum dikunci.
- **Deviasi** = selisih hari kerja antara `baseline_end_date` dan tanggal selesai saat ini (positif = terlambat).
### 7.6 Progres Harian
- **Progres Harian** mencatat realisasi per item, per tim, per tanggal (volume + catatan opsional). Entri untuk item, tim, dan tanggal yang sama diperbarui, bukan digandakan.
- Tim harus dialokasikan ke item tersebut; volume tidak boleh melebihi sisa item.
- **Terpasang efektif = Terpasang S/D (cut-off) + Σ realisasi harian.** Mesin memakai nilai ini untuk sisa, durasi, effort, dan bobot; menghapus entri otomatis menghitung ulang.
- Tabel Realisasi vs Rencana menampilkan target, cut-off, realisasi, terpasang, sisa, dan persentase volume per item.
### 7.7 Ketergantungan Item & Kalender Tim
- Item dapat diberi **ketergantungan eksplisit** FS/SS/FF/SF dengan lag hari kerja. Setiap item tanpa ketergantungan dijadwalkan dari tanggal mulainya sendiri; tidak ada rantai estafet implisit. Tanggal mulai item berlaku sebagai batas "tidak lebih awal" bila item punya ketergantungan.
- Ketergantungan hanya dalam satu area fasilitas; siklus ditolak; penerus hanya dijadwalkan bila pendahulunya terjadwal.
- **Jalur kritis** dihitung dengan backward pass CPM: total float (hari kerja) dan penanda kritis untuk item yang berada pada graf ketergantungan eksplisit.
- **Hari kerja per tim** dapat berbeda (mis. tim 6 hari vs 5 hari). Bila kalender tim seragam, durasi = `⌈sisa ÷ Σ kapasitas⌉`; bila berbeda, mesin menyimulasikan hari kerja tiap tim.

## 8. Aturan bisnis & rumus

### 8.1 Pembobotan effort-based (tim-hari × 8 MH)

Setiap tim bekerja **8 jam per hari kerja pada semua jenis item**. Effort tidak bergantung pada jenis pekerjaan, dan **Man-Hours tidak ditampilkan di UI** — yang tampil hanya bobot %, satuan, hari kerja, dan personil. MH murni nilai internal perhitungan. Form item tidak berisi kolom bobot maupun effort.

**Langkah 1 — durasi** (aturan tanggal di §8.2):

```
Kapasitas/Hari(item) = Σ Rencana Produksi(tim)
Durasi Penuh(item)   = ⌈ Qty Target / Kapasitas/Hari ⌉     (bila N(tim) > 0)
Durasi Sisa(item)    = ⌈ Sisa Qty / Kapasitas/Hari ⌉       (0 bila Sisa Qty = 0)
```

Rencana Produksi tiap tim dapat berbeda (mis. Tim A `5`, Tim B `3` → kapasitas `8`) dan wajib diisi untuk setiap tim yang dipilih. Effort tetap dihitung per tim-hari: semua tim dianggap bekerja sampai item selesai.

**Langkah 2 — effort (internal, tidak ditampilkan):**

```
E(item)            = N(tim) × Durasi Penuh(item) × 8           (seluruh item: terpasang + sisa)
E(terpasang, item) = N(tim) × (Durasi Penuh − Durasi Sisa) × 8  (titik awal Kurva-S)
E(sisa, item)      = N(tim) × Durasi Sisa(item) × 8
E(total)           = Σ E(item)                                  (semua item, semua area)
```

**Langkah 3 — bobot:**

```
Bobot(item) %            = E(item) / E(total) × 100%
Bobot terpasang(item) %  = E(terpasang, item) / E(total) × 100%
Bobot 1 hari item %      = N(tim) × 8 / E(total) × 100%         (sama setiap hari item terjadwal)
Bobot periode %          = Σ (hari terjadwal item dalam periode) × Bobot 1 hari item %
Kumulatif %              = Σ Bobot terpasang + Σ Bobot periode sebelumnya  → 100,00%
```

Aturan agar tidak menyesatkan:

- Bobot harian seragam **per hari kerja item**, bukan per satuan: hari terakhir yang di-*cap* (*Last-Day Capping*, §8.3) tetap bernilai satu hari kerja penuh.
- `Bobot terpasang` adalah estimasi effort pekerjaan yang sudah terpasang sebelum *cut-off*, dihitung dengan laju yang sama dengan sisa pekerjaan.
- Item tanpa tim (hanya boleh saat `Sisa Qty = 0`): `E = 0`, bobot `0%`, status Selesai (Pre-System).
- `E(total) = 0` (belum ada item) → semua bobot `0,00%`.
- Semua `E` bilangan bulat (`8 × N × hari`), jadi Σ bobot tepat `100%`; pembulatan hanya terjadi saat tampil (2 desimal).

**Contoh** — Pipe Support: Qty Target `100 Unit`, Terpasang `0`, Sisa `100 Unit`, Rencana Produksi `6/tim/hari`, 1 tim → Durasi Penuh = Sisa = `⌈100/6⌉ = 17` hari → `E = 1 × 17 × 8 = 136 MH`. Pipe Welding: Sisa `60 Joint`, `5/tim/hari`, 1 tim → Durasi `12` hari → `E = 96 MH`. `E(total) = 232 MH`.
Sistem menetapkan: Support `58,62%`, Welding `41,38%`; total `100,00%` otomatis. Contoh ini juga dipakai sebagai data uji (lihat §12).

### 8.2 Sisa, durasi & tanggal selesai

```
Sisa Qty            = Qty Target − Terpasang S/D
Total Kapasitas/Hari = Σ Rencana Produksi(tim)
Durasi (hari kerja)  = ⌈ Sisa Qty / Total Kapasitas/Hari ⌉
```

- `Sisa Qty = 0` → status **Selesai (Pre-System)**, durasi `0`, bobot `0%` bila tim sudah dilepas (§8.1); Tgl. Mulai = Estimasi Tgl. Selesai (hari kerja efektif yang sama).
- Item dengan `Sisa Qty > 0` tanpa tim aktif ditolak saat simpan (§7.4) dan tidak pernah masuk perhitungan.
- `Estimasi Tgl. Selesai`: maju `Durasi` hari kerja efektif dari `Tgl. Mulai` (hari ke-1), **melewati** Minggu, Sabtu non-aktif, dan Libur Nasional.
- `Tgl. Mulai` setiap item = tanggal mulai item itu sendiri (hari kerja efektif); item dengan ketergantungan memakai `max(tanggal mulai, aturan pendahulu)`.

### 8.3 Jadwal per tanggal, *daily bucketing*, *baseline lock*

- **Jadwal** dihitung per item dari tanggal mulai + produksi tim; ketergantungan eksplisit (FS/SS/FF/SF + lag) menggeser item penerus. Nomor urut cakupan tidak memengaruhi jadwal.
- ***Last-Day Capping***: hari kerja terakhir menerima sisa volume (`Sisa Qty − Σ output hari sebelumnya`) agar total harian = mingguan (Senin–Minggu) = bulanan = `Sisa Qty` dan total bobot presisi sama.
- **Auto re-balancing**: selama status **Baseline Draft**, setiap perubahan (item, tim, kalender, tanggal, ketergantungan) otomatis menghitung ulang jadwal dan menyeimbangkan bobot ke `100,00%`. **Baseline Locked** adalah satu saklar global untuk seluruh proyek: semua perubahan struktur di semua modul ditolak; hanya Admin yang dapat membuka kunci.

## 9. Laporan & visualisasi

1. **Ringkasan Item & Transparansi Bobot** — matriks agregasi **Harian / Mingguan (Senin–Minggu) / Bulanan** (output satuan, `+ Bobot Periode %`, `Kumulatif %`); grafik **Kurva-S Baseline** (titik awal `Bobot Terpasang (S/D)`); panel rincian bobot per item. Man-Hours dihitung internal dan tidak ditampilkan.
2. **Alur Pergerakan Tim** — diagram flowchart + gantt perjalanan tim antar-cakupan (filter per area), tabel kronologis, penanda *Tugas Utama* vs *Lintas Spesialisasi*; deteksi **Team Idle Time** (celah hari kerja kosong per tim); banner peringatan bila tim terjadwal tumpang tindih (*overlap*).
3. **Histogram Tenaga Kerja (*Manpower Plan*)** — puncak personil aktif per hari/minggu/bulan dari akumulasi `Jumlah Orang dalam Tim` yang terjadwal + tabel rincian.
4. **Ekspor** — matriks ke **CSV/Excel**; diagram ke **SVG**.
5. **Timeline Proyek** — Gantt per item, baseline vs jadwal saat ini, jalur kritis, dan tabel ketergantungan (FS/SS/FF/SF + lag).
6. **Progres Harian** — input realisasi per tim, tabel Realisasi vs Rencana, dan daftar entri terbaru (bisa dihapus).

> **Catatan diagram:** Prototipe menggambar alur tim dan Gantt sebagai **SVG mandiri**. Keputusan library ada di §13 no. 2; rincian teknis di `docs/TRD.md`.

## 10. Model data

Ringkasan tabel. Tipe kolom, relasi, dan aturan ada di `docs/BACKEND_SCHEMA.md`.

```
users, roles (Fase 1: ADMIN), permissions, role_permissions           -- RBAC-ready Fase 2
project_settings:        id (satu baris), name, default_start_date, is_baseline_locked (global), updated_at
facility_areas:        id, code (sistem), name, description
scopes:                id, facility_area_id, sequence_order (internal), code (sistem), name
work_item_types:       id, code (sistem), name, default_uom
scope_work_items:      id, scope_id, work_item_type_id, qty_target, installed_to_date,
                       remaining_qty, duration_full_workdays, duration_workdays (sisa), effort_mh,
                        installed_effort_mh, weight_percentage, installed_weight_percentage (computed, internal),
                       daily_plan_per_team, planned_start_date, is_start_date_overridden,
                       estimated_end_date
teams:                 id, code, name, headcount, primary_work_item_type_id (informasional), status
work_item_team_assignments: id, scope_work_item_id, team_id
daily_plan_buckets:    id, scope_work_item_id, team_id, plan_date, planned_qty,
                       planned_effort_mh (8 × N tim, internal), planned_weight_percentage
project_calendar_exceptions: id, calendar_date, day_type (INACTIVE_SATURDAY | NATIONAL_HOLIDAY), description
```

## 11. Perilaku antarmuka (IV)

- Login wajib → *Application Shell* (Sidebar + status baseline: badge Draft/Terkunci + tombol `Kunci Baseline` global). Akun Admin pertama dibuat lewat halaman setup awal (`flask seed-admin` untuk dev/CLI). Di aplikasi lokal, dobel-klik membuka browser otomatis. Man-Hours tidak ditampilkan di mana pun.
- Modal tambah/edit untuk Area, Cakupan, Tim, Jenis Item, dan Item Pekerjaan — tanpa kolom bobot/effort manual; *live preview* di form item seperti prototipe (§7.4).
- Badge/status: *Estimasi Tgl. Selesai* (emerald), *Lintas Spesialisasi* + *Idle Time* (amber), Minggu/Libur Nasional (rose), ketergantungan item (indigo). Palette & tipografi detil di `docs/DESIGN.md`.
- Toast konfirmasi untuk aksi CRUD/lock; state kosong (*empty*), memuat (*loading*), dan galat (*error*) wajib ada untuk setiap permukaan async (lint QUALITY_GATE).

## 12. Kriteria penerimaan

| ID | Kriteria |
| --- | --- |
| AC1 | Bobot contoh §8.1 terhitung persis: Support `136 MH / 58,62%`, Welding `96 MH / 41,38%`, total `232 MH` dan `100,00%` |
| AC2 | `Sisa Qty = Qty Target − Terpasang S/D`; kasus `Sisa Qty = 0` berstatus Selesai (Pre-System) |
| AC3 | Estimasi tanggal melewati Minggu, Sabtu non-aktif, dan Libur Nasional; `Durasi = ⌈Sisa Qty / Σ Rencana Produksi tim⌉` |
| AC4 | Estafet: cakupan urutan ke-2+ mulai hari kerja pertama setelah item sejenis selesai; *skip logic* bekerja; *manual override* tersedia |
| AC5 | *Last-Day Capping*: total bucket harian = `Sisa Qty` dan `Sisa Bobot (%)` presisi |
| AC6 | Kalender: Minggu libur permanen dan tidak dapat diaktifkan; Sabtu default kerja dan dapat diliburkan per tanggal (`INACTIVE_SATURDAY`) |
| AC7 | Perubahan jumlah tim / Rencana Produksi / Qty Target saat Draft mengembalikan total bobot ke `100,00%`; Baseline Locked (global) menolak semua perubahan struktur |
| AC8 | Laporan harian/mingguan/bulanan + Kurva-S + transparansi bobot + alur tim + idle time + histogram terbit dari satu baseline |
| AC9 | Ekspor CSV/Excel (matriks) dan SVG (diagram) menghasilkan berkas yang dapat dibuka ulang |
| AC10 | Tim Non-Aktif tidak muncul di pilihan alokasi; penugasan bebas dari `Tugas Utama` (label informasional) |
| AC11 | Setiap permukaan async punya state empty / loading / error; zero console error (QUALITY_GATE G5) |
| AC12 | Halaman tanpa session dialihkan ke `/login`; belum ada pengguna → halaman setup membuat akun Admin pertama (`flask seed-admin` untuk dev/CLI); password disimpan sebagai hash, tidak pernah polos |
| AC13 | Aplikasi lokal Windows: dobel-klik `SMP.exe` membuka browser di `127.0.0.1`; data dan kunci session tersimpan di folder data **di luar bundle** dan tetap ada setelah aplikasi diperbarui |
| AC14 | Halaman **Sistem → Backup & Restore** membuat berkas `manual-<tanggal-jam>.db` di folder `backups`; restore dari berkas itu ditandai *pending*, diterapkan saat aplikasi start berikutnya dengan backup `pre-restore` otomatis, dan berkas rusak atau berskema lebih baru ditolak tanpa mengubah data |

## 13. Di luar lingkup (Fase 2) & keputusan

- Fase 2: peran lapangan, manajemen pengguna & RBAC, Daily Progress Report aktual, deviasi & Kurva-S aktual vs rencana, serta **deploy web** (multi-pengguna di server) dengan kode yang sama seperti aplikasi lokal.

**Keputusan (audit 2026-12-03, lihat `docs/audit-2026-12-03.md` §D):**

1. **Stack** — Flask + Jinja + SQLite, render di server, form POST + redirect, JS vanilla per halaman tanpa build step (`docs/STACK.md`).
2. **Library diagram** — alur tim, Gantt, dan jalur area diport dari SVG/JS prototipe (JavaScript vanilla); Kurva-S dan histogram memakai Plotly.js berkas lokal. Mermaid tidak dipakai di Fase 1. Tanpa CDN (`docs/STACK.md`; rincian di `docs/TRD.md`).
3. **Satuan & pembulatan** — kuantitas disimpan sebagai bilangan bulat berskala (tanpa float) dan effort bilangan bulat; tampilan bobot 2 desimal % format Indonesia (`58,62%`); kunci di `engine.py` (`docs/BACKEND_SCHEMA.md` §2).
4. **Kalender** — Sabtu default **kerja**, libur per tanggal (`INACTIVE_SATURDAY`). Mengikuti prototipe.
5. **Baseline Lock** — **global**, satu saklar untuk seluruh proyek (`project_settings.is_baseline_locked`). Mengikuti prototipe.
6. **Effort** — tanpa Standar Man-Hours per jenis item; `E = Jumlah Tim × Durasi × 8 MH` (§8.1).
7. **Auth Fase 1** — login; akun Admin pertama dibuat lewat halaman setup awal (`flask seed-admin` untuk dev/CLI); manajemen pengguna → Fase 2.
8. **Prototipe** — `prototype/` selesai dan dibekukan: acuan tampilan dan interaksi, bukan kode produksi. Perbedaan di bawah **tidak** dibalik ke prototipe; dilekatkan saat implementasi.
9. **Man-Hours internal** — tidak ditampilkan di UI mana pun (prototipe sudah benar). Bobot = pangsa tim-hari; konstanta `standardManHours` di seed prototipe **bukan** acuan.
10. **Deployment** — Fase 1 = **aplikasi lokal Windows untuk 1 pengguna**: PyInstaller `onedir` + `waitress` di `127.0.0.1`, browser terbuka otomatis, data & konfigurasi di luar bundle. Login tetap dipakai di mode lokal (tidak ada mode tanpa login) agar perilaku auth identik dengan web. Deploy web + peran pengguna = Fase 2, kode sama, hanya konfigurasi yang berbeda.
11. **Backup & Restore** — backup manual dan restore berada di halaman **Sistem → Backup & Restore**, bukan tombol di Dashboard. Backup menyalin basis data ke `backups/manual-<tanggal-jam>.db` memakai SQLite backup API sehingga konsisten walau aplikasi sedang berjalan. Restore baru diterapkan saat aplikasi start berikutnya (sebelum migrasi dan sebelum server menyala) agar tidak ada koneksi terbuka ke berkas yang diganti; backup `pre-restore-*` dibuat otomatis. Menyalin folder `data/` saat aplikasi tertutup tetap sah sebagai jalur cadangan manual.

**Delta prototipe → development (wajib dilekatkan saat implementasi):**

| # | Prototipe (`prototype/`) | Development |
| --- | --- | --- |
| D1 | `calendar.js` Sabtu kerja, libur via `inactiveSaturdays` | Sama; simpan sebagai `project_calendar_exceptions.day_type = INACTIVE_SATURDAY` |
| D2 | `isGlobalLocked` di memori | `project_settings.is_baseline_locked`, tombol Kunci Baseline global |
| D3 | `engine.js` bobot dari `standardManHours` (seed `4/10/0,5…`), jenis baru hard-code `4` | Bobot dari tim-hari × 8 MH (§8.1); kolom/field Standar MH dihapus dari seed dan engine |
| D4 | Form Jenis Item tanpa Standar MH | Sama (tanpa perubahan) |
| D5 | `manualStartDate \|\| '2026-11-05'` hard-code di `engine.js` | `project_settings.default_start_date` |
| D6 | Item `Sisa Qty = 0`: mulai > selesai | Mulai = selesai (§8.2) |
| D7 | Hanya `exportCsv` | CSV + Excel (openpyxl) + SVG (AC9) |
| D8 | Demo login tanpa password | Login + session + hash + AC12 |
| D9 | Man-Hours tidak ditampilkan di UI | Sama — MH internal saja (keputusan 9) |
| D10 | `engine.js` tidak memfilter tim Non-Aktif saat hitung | Tim Non-Aktif yang masih dialokasikan → item ditandai error dan tidak dijadwalkan sampai diperbaiki |
| D11 | `test/engine.test.js` AC1–AC5 dengan Standar MH | pytest AC1–AC14 dengan vektor uji baru (§12) |
| D12 | *Live preview* item: bobot = `Qty Target × standardManHours` | Bobot dari tim-hari × 8 MH (§8.1); kolom pratinjau tetap sama |
| D13 | Bobot terpasang = `Terpasang S/D × bobot per satuan` | `N × (Durasi Penuh − Durasi Sisa) × 8` (§8.1); titik awal Kurva-S tetap ada |
| D14 | Σ bobot bucket 95,1316 vs 95,1475 (drift `toFixed(4)` per bucket, ditutup `Math.min`) | Eksak: effort bulat `8 × N × hari`, pembulatan hanya saat tampil |
| D15 | Kode otomatis dari stempel waktu (`AREA-123456`, `SC-…`) | Kode berurutan per entitas: `AREA-01`, `SC-01`; kode jenis item diisi pengguna dan unik, nama boleh sama |

**Masih terbuka (jawab di dokumen desain development):**

Tidak ada. NFR disetujui pemilik produk 2026-12-03 (`docs/TRD.md` §4); build aplikasi lokal ada di `docs/TRD.md` §11; server web Linux dibahas saat Fase 2.

## 14. Tautan dokumen

- `docs/TRD.md` — kebutuhan teknis, arsitektur, NFR (draft)
- `docs/APP_FLOW.md` — perjalanan pengguna (alur setup, login, CRUD, lock, laporan, ekspor) (draft)
- `docs/BACKEND_SCHEMA.md` — model data: tabel, kolom, relasi, migrasi (draft)
- `docs/STACK.md` — stack terpilih dan struktur backend
- `docs/DESIGN.md` — design system (token + aturan UI); implementasi token `prototype/css/tokens.css`
- `docs/audit-2026-12-03.md` — audit docs dan log keputusan
- `prototype/` — prototipe interaktif selesai (acuan tampilan, bukan kode produksi)
- Arsip, bukan acuan: `docs/prd_sistem_monitoring_produktivitas_proyek_pipa_gas_v1_3_effort_based.md` (riset v1.3), `docs/sistem_desain_arsitektur_frontend_design_md.md` (desain awal)
