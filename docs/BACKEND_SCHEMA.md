# BACKEND_SCHEMA — Sistem Monitoring Produktivitas Proyek (SMP), Fase 1

## 0. Header

| Field | Value |
| --- | --- |
| Status | draft — usulan agen, menunggu review pemilik produk |
| Owner | Pemilik produk |
| Reviewers | Pemilik produk; subagent `reviewer` |
| Last updated | 2026-12-03 |
| Version | v0.1 |
| DB engine & version | SQLite 3 (bawaan Python 3.11+), mode WAL |
| Related | [TRD.md](TRD.md), [PRD.md](PRD.md) |

Dokumen ini **berwenang atas makna** data: apa arti suatu kolom, nilai yang diizinkan, siapa yang boleh mengubahnya. **Migrasi Alembic berwenang atas struktur**; keduanya berubah dan ditinjau bersama.

## 1. Overview & purpose

Tiga kelompok tabel. (1) **Masukan** yang ditulis Admin: pengaturan proyek, kalender, katalog (Tim, Jenis Item), hierarki Area -> Cakupan -> Item Pekerjaan -> alokasi tim. (2) **Hasil** yang hanya ditulis mesin baseline setelah setiap perubahan: kolom hasil pada `scope_work_items` dan `daily_plan_buckets`. (3) **Akses**: `users`, `roles`, `permissions`, `role_permissions` (siap RBAC, Fase 1 hanya peran `ADMIN`). Model ini 13 tabel (PRD §10).

## 2. Conventions

- **Naming:** tabel jamak `snake_case`; kolom tunggal `snake_case`; foreign key `<tabel_tunggal>_id`.
- **Primary keys:** `id INTEGER` bertambah otomatis. Alasan: data kecil, satu basis data, tanpa replikasi.
- **Timestamps:** `created_at`, `updated_at` bertipe `TEXT` ISO-8601 UTC pada tabel masukan dan akses, termasuk `roles` dan `permissions`. Tabel hasil dan tabel penghubung tidak memakai timestamp (selalu ditulis ulang).
- **Dates:** `TEXT` `YYYY-MM-DD`, tanpa zona waktu. Tanggal = hari kalender lokal proyek.
- **Delete:** hapus permanen. Tabel yang dirujuk membatasi penghapusan (lihat §6); tidak ada soft delete.
- **Kuantitas desimal:** `INTEGER` berskala 10^-3 (seperseribu satuan), dibaca sebagai Python `Decimal`. Contoh: 370 Unit disimpan `370000`. Alasan: SQLite menyimpan `Numeric` sebagai float sehingga presisi hilang. *(usulan agen; disetujui pemilik produk 2026-12-03)*
- **Bobot:** `INTEGER` berskala 10^-6, satuannya persen. Contoh: 58,620690% disimpan `58620690`. Cache dibulatkan saat disimpan; angka yang ditampilkan dihitung dari effort, bukan dari cache. *(usulan agen)*
- **Boolean:** `INTEGER` `0` / `1`.
- **Enums:** `TEXT` + `CHECK` (SQLite tidak punya enum asli). Tabel lookup hanya untuk RBAC.
- **Foreign keys:** `ON DELETE` dinyatakan per relasi (§6). SQLite hanya menegakkan foreign key bila `PRAGMA foreign_keys = ON` dijalankan pada setiap koneksi — wajib diatur oleh aplikasi.

## 3. ERD

Derived view dari §4 dan §6; tabel-tabel itu yang berwenang. `project_settings` dan `project_calendar_exceptions` berdiri sendiri (tidak berelasi).

```mermaid
erDiagram
    ROLES ||--o{ USERS : "dimiliki"
    ROLES ||--o{ ROLE_PERMISSIONS : "memberi"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "diterima"
    FACILITY_AREAS ||--o{ SCOPES : "berisi"
    SCOPES ||--o{ SCOPE_WORK_ITEMS : "berisi"
    WORK_ITEM_TYPES ||--o{ SCOPE_WORK_ITEMS : "jenis item"
    WORK_ITEM_TYPES |o--o{ TEAMS : "tugas utama opsional"
    SCOPE_WORK_ITEMS ||--o{ WORK_ITEM_TEAM_ASSIGNMENTS : "dialokasikan"
    TEAMS ||--o{ WORK_ITEM_TEAM_ASSIGNMENTS : "ditugaskan"
    SCOPE_WORK_ITEMS ||--o{ DAILY_PLAN_BUCKETS : "rencana harian"
    TEAMS ||--o{ DAILY_PLAN_BUCKETS : "per tim"
```

- `facility_areas` 1-N `scopes`; `scopes` 1-N `scope_work_items`; `scope_work_items` N-M `teams` lewat `work_item_team_assignments`; `scope_work_items` 1-N `daily_plan_buckets` (per tim per tanggal).

## 4. Tables / data dictionary

"Diubah oleh": **Admin** = lewat form; **Mesin** = hanya `engine.py` saat hitung ulang; **Sistem** = kode aplikasi lain.

### users

- **Purpose:** akun masuk. Fase 1 berisi satu Admin.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| email | TEXT | no | | unique (case-insensitive) | Alamat surel untuk login | yes |
| password_hash | TEXT | no | | | Hash kata sandi (`werkzeug.security`); tidak pernah teks polos | no (rahasia) |
| role_id | INTEGER | no | | FK -> roles.id, restrict | Peran pengguna | no |
| is_active | INTEGER (0/1) | no | 1 | CHECK in (0,1) | `0` = tidak dapat login | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** halaman setup awal (membuat baris pertama); Fase 2: modul Administrasi.

### roles

- **Purpose:** daftar peran. Fase 1: satu baris `ADMIN`.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| name | TEXT | no | | unique | Kode peran (`ADMIN`) | no |
| description | TEXT | yes | | | Keterangan peran | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Sistem (migrasi/seed).

### permissions

- **Purpose:** daftar hak akses untuk RBAC Fase 2. Belum dipakai untuk keputusan akses di Fase 1.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| code | TEXT | no | | unique | Kode hak akses | no |
| description | TEXT | yes | | | Keterangan hak akses | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Sistem (migrasi/seed).

### role_permissions

- **Purpose:** penghubung peran <-> hak akses. Kosong di Fase 1 (Admin = akses penuh lewat nama peran).
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| role_id | INTEGER | no | | FK -> roles.id, cascade | Peran | no |
| permission_id | INTEGER | no | | FK -> permissions.id, cascade; unique (role_id, permission_id) | Hak akses | no |

- **Diubah oleh:** Sistem (migrasi/seed).

### project_settings

- **Purpose:** satu baris pengaturan proyek. Dibuat aplikasi saat basis data baru.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | 1 | PK, CHECK (id = 1) | Selalu 1 | no |
| name | TEXT | no | | | Nama proyek | no |
| default_start_date | TEXT (date) | yes | | | Tanggal mulai proyek = Tgl. Mulai item urutan ke-1 (PRD §7.4; menggantikan tanggal hard-code prototipe, D5); dipakai sebagai fallback bila item urutan ke-1 belum punya tanggal *(usulan agen; belum disetujui pemilik produk)* | no |
| is_baseline_locked | INTEGER (0/1) | no | 0 | CHECK in (0,1) | `1` = semua perubahan struktur ditolak (lock global, PRD §8.3) | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Admin (lock/unlock, tanggal mulai).

### facility_areas

- **Purpose:** Area Fasilitas (PRD §7.3). Penjadwalan item dihitung terpisah per area.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| code | TEXT | no | | unique | Kode sistem berurutan (`AREA-01`) | no |
| name | TEXT | no | | | Nama area | no |
| description | TEXT | yes | | | Keterangan area | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Admin (nama, deskripsi); Sistem (code).

### scopes

- **Purpose:** Cakupan dalam satu area (PRD §7.3). Tidak ada nomor urut manual dari Admin.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| facility_area_id | INTEGER | no | | FK -> facility_areas.id, cascade | Area induk | no |
| sequence_order | INTEGER | no | | CHECK >= 1; unique (facility_area_id, sequence_order) | Nomor internal (urutan dibuat) untuk memenuhi unique; tidak dipakai menjadwalkan dan tidak tampil sebagai "urutan" | no |
| code | TEXT | no | | unique | Kode sistem berurutan (`SC-01`) | no |
| name | TEXT | no | | | Nama cakupan | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Admin (nama); Sistem (code, nomor internal).

### work_item_types

- **Purpose:** Katalog Jenis Item Pekerjaan: nama dan satuan (PRD §7.1). Tidak menyimpan effort.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| code | TEXT | no | | unique | Kode diisi pengguna, unik tanpa membedakan kapitalisasi | no |
| name | TEXT | no | | | Nama jenis pekerjaan; boleh sama jika kode berbeda | no |
| default_uom | TEXT | no | | | Satuan (contoh: Unit, Joint, Meter) | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Admin (nama, satuan); Sistem (code).

### teams

- **Purpose:** Master Tim (PRD §7.1). Tidak memuat nama personil.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| code | TEXT | no | | unique (case-insensitive) | Kode Tim, diinput Admin | no |
| name | TEXT | no | | | Nama tim | no |
| headcount | INTEGER | no | | CHECK >= 1 | Jumlah orang dalam tim; dipakai untuk histogram personil | no |
| primary_work_item_type_id | INTEGER | yes | | FK -> work_item_types.id, set null | Tugas Utama; informasional saja, bukan pembatas penugasan | no |
| status | TEXT | no | 'ACTIVE' | CHECK in (ACTIVE, INACTIVE) | `INACTIVE` = tidak muncul di pilihan alokasi (§5) | no |
| work_days | TEXT(7) | no | '1111110' | pola '0'/'1', minimal satu '1' | Hari kerja tim, indeks 0 = Senin sampai 6 = Minggu; dipakai mesin untuk durasi item. Minggu tetap libur proyek | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Admin.

### scope_work_items

- **Purpose:** satu jenis pekerjaan dalam satu cakupan (PRD §7.4) beserta hasil hitung ulang untuk item itu.
- Columns (masukan):

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| scope_id | INTEGER | no | | FK -> scopes.id, cascade | Cakupan induk | no |
| work_item_type_id | INTEGER | no | | FK -> work_item_types.id, restrict; unique (scope_id, work_item_type_id) | Jenis item; paling banyak satu item per jenis per cakupan | no |
| qty_target | INTEGER (skala 10^-3) | no | | CHECK > 0 | Volume total item | no |
| installed_to_date | INTEGER (skala 10^-3) | no | 0 | CHECK >= 0 dan <= qty_target | Volume terpasang saat cut-off (opening). Realisasi harian di `daily_progress` ditambahkan mesin di atas nilai ini | no |
| daily_plan_per_team | INTEGER (skala 10^-3) | no | | CHECK > 0 | Fallback internal produksi per tim; UI mengisi nilai tiap tim di `work_item_team_assignments.daily_plan` | no |
| planned_start_date | TEXT (date) | no | | | Tanggal mulai item (dasar jadwal). Bila form kosong sistem memakai `project_settings.default_start_date`; item bermasalah tetap menyimpan nilai ini tetapi tidak dijadwalkan (§5) | no |
| is_start_date_overridden | INTEGER (0/1) | no | 0 | CHECK in (0,1) | Warisan skema; tidak lagi dipakai mesin karena setiap item memakai `planned_start_date` | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- Columns (hasil; **Mesin**):

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| remaining_qty | INTEGER (skala 10^-3) | no | | CHECK >= 0 | `qty_target - (installed_to_date + Σ daily_progress.qty)` | no |
| duration_full_workdays | INTEGER | no | | CHECK >= 0 | `ceil(qty_target / Σ rencana produksi tim)`; 0 bila tanpa tim | no |
| duration_workdays | INTEGER | no | | CHECK >= 0 | Durasi sisa: `ceil(remaining_qty / kapasitas harian)`; 0 bila `remaining_qty = 0` | no |
| effort_mh | INTEGER | no | | CHECK >= 0 | Internal: Σ tim-hari x 8. Kalender tim seragam = `jumlah tim x duration_full_workdays x 8`; kalender berbeda dihitung dengan simulasi per tim | no |
| installed_effort_mh | INTEGER | no | | CHECK >= 0 | Internal: `jumlah tim x (duration_full_workdays - duration_workdays) x 8`; titik awal Kurva-S | no |
| weight_percentage | INTEGER (persen x 10^6) | no | | | Cache tampilan: `effort_mh / total effort` | no |
| installed_weight_percentage | INTEGER (persen x 10^6) | no | | | Cache tampilan: `installed_effort_mh / total effort` | no |
| estimated_start_date | TEXT (date) | yes | | | Tanggal mulai hasil jadwal (tanggal item, digeser ketergantungan bila ada); `NULL` bila item bermasalah (§5) | no |
| estimated_end_date | TEXT (date) | yes | | | Tanggal selesai sisa pekerjaan; `NULL` bila item bermasalah (§5) | no |
| baseline_start_date | TEXT (date) | yes | | | Snapshot tanggal mulai saat Admin menyimpan baseline (tombol di Timeline) | no |
| baseline_end_date | TEXT (date) | yes | | | Snapshot tanggal selesai saat baseline disimpan; dipakai menghitung deviasi | no |
| total_float_days | INTEGER | yes | | CHECK >= 0 (bila tidak NULL) | Total float hari kerja dari backward pass CPM; `NULL` untuk item tanpa ketergantungan eksplisit | no |
| is_critical | INTEGER (0/1) | no | 0 | | `1` = item di jalur kritis (float 0) pada graf ketergantungan eksplisit | no |

- **Diubah oleh:** Admin (masukan); Mesin (hasil).
- **Aturan jumlah tim:** "jumlah tim" = banyaknya tim **aktif** yang dialokasikan pada item itu (dihitung mesin dari `work_item_team_assignments` + `teams.status`), bukan `headcount`.
- **Kapasitas harian:** Σ produksi efektif tiap tim; efektif = `work_item_team_assignments.daily_plan` bila terisi, selain itu `scope_work_items.daily_plan_per_team`.

### work_item_team_assignments

- **Purpose:** tim mana yang mengerjakan suatu item (PRD §7.4 Alokasi Tim).
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| scope_work_item_id | INTEGER | no | | FK -> scope_work_items.id, cascade | Item | no |
| team_id | INTEGER | no | | FK -> teams.id, restrict; unique (scope_work_item_id, team_id) | Tim yang dialokasikan | no |
| daily_plan | INTEGER (skala 10^-3) | yes | NULL | CHECK `daily_plan > 0` (bila tidak NULL) | Produksi harian tim ini; UI mengisi untuk setiap tim terpilih. `NULL` = ikut fallback `scope_work_items.daily_plan_per_team` | no |

- **Diubah oleh:** Admin.

### daily_plan_buckets

- **Purpose:** rencana output per item, per tim, per hari kerja (PRD §8.3). Ditulis ulang penuh pada setiap hitung ulang.
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| scope_work_item_id | INTEGER | no | | FK -> scope_work_items.id, cascade | Item | no |
| team_id | INTEGER | no | | FK -> teams.id, restrict; unique (scope_work_item_id, team_id, plan_date) | Tim | no |
| plan_date | TEXT (date) | no | | | Hari kerja efektif | no |
| planned_qty | INTEGER (skala 10^-3) | no | | CHECK >= 0 | Output tim itu pada hari itu (Last-Day Capping: PRD §8.3) | no |
| planned_effort_mh | INTEGER | no | 8 | CHECK > 0 | Internal: 8 per tim per hari; hari terakhir tetap satu hari penuh | no |
| planned_weight_percentage | INTEGER (persen x 10^6) | no | | | Cache tampilan: `planned_effort_mh / total effort` | no |

- **Diubah oleh:** Mesin.
- **Jumlah per item:** Σ `planned_qty` semua bucket satu item = `remaining_qty`. Pembagian ke beberapa tim pada hari terakhir: TRD FR8.

### project_calendar_exceptions

- **Purpose:** pengecualian kalender per tanggal (PRD §7.2).
- Columns:

| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| calendar_date | TEXT (date) | no | | unique | Tanggal pengecualian; tidak berulang tiap tahun | no |
| day_type | TEXT | no | | CHECK in (INACTIVE_SATURDAY, NATIONAL_HOLIDAY) | Jenis pengecualian (§5) | no |
| description | TEXT | yes | | | Keterangan (contoh: nama hari libur) | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
| updated_at | TEXT | no | now | | Waktu terakhir diubah (UTC) | no |

- **Diubah oleh:** Admin.
### daily_progress
- **Purpose:** realisasi harian per item per tim (P2). Satu baris = satu tim mengerjakan satu item pada satu tanggal.
- Columns:
| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| scope_work_item_id | INTEGER | no | | FK -> scope_work_items.id, cascade; unique (item, tim, tanggal) | Item yang dikerjakan | no |
| team_id | INTEGER | no | | FK -> teams.id, restrict | Tim yang melapor; harus dialokasikan ke item itu | no |
| progress_date | TEXT (date) | no | | | Tanggal realisasi | no |
| qty | INTEGER (skala 10^-3) | no | | CHECK > 0 | Volume terpasang hari itu | no |
| note | TEXT | yes | | | Catatan singkat | no |
| created_at | TEXT | no | now | | Waktu dibuat (UTC) | no |
- **Diubah oleh:** Admin (input Progres Harian); Mesin membacanya saat hitung ulang.
### item_dependencies
- **Purpose:** ketergantungan eksplisit antar item (P3); item tanpa ketergantungan memakai tanggal mulainya sendiri.
- Columns:
| Column | Type | Null | Default | Constraint | Meaning | PII |
| --- | --- | --- | --- | --- | --- | --- |
| id | INTEGER | no | auto | PK | Identitas baris | no |
| predecessor_id | INTEGER | no | | FK -> scope_work_items.id, cascade; unique (predecessor, successor) | Item pendahulu | no |
| successor_id | INTEGER | no | | FK -> scope_work_items.id, cascade | Item penerus | no |
| dep_type | TEXT | no | 'FS' | CHECK in (FS, SS, FF, SF) | Tipe ketergantungan | no |
| lag_days | INTEGER | no | 0 | CHECK >= 0 | Tenggang dalam hari kerja | no |
- **Aturan:** kedua item harus dalam satu area fasilitas; siklus ditolak (validasi + `EngineError`); item penerus tanpa pendahulu terjadwal tidak dijadwalkan.

## 5. Enums & lookup values

| Field | Allowed values | Meaning of each | Set by |
| --- | --- | --- | --- |
| `teams.status` | `ACTIVE` / `INACTIVE` | Tampil di pilihan alokasi / tidak tampil dan tidak dihitung sebagai tim item (D10). Tampilan: "Aktif" / "Non-Aktif" | Admin |
| `project_calendar_exceptions.day_type` | `INACTIVE_SATURDAY` / `NATIONAL_HOLIDAY` | Sabtu tertentu diliburkan (hanya boleh tanggal Sabtu) / hari libur nasional (Senin–Sabtu; usulan agen - Minggu sudah libur) | Admin |
| `roles.name` | `ADMIN` | Akses penuh (satu-satunya peran Fase 1) | Sistem |
| `users.is_active` | `1` / `0` | Dapat login / ditolak saat login | Sistem (Fase 2: Admin) |
| `project_settings.is_baseline_locked` | `0` / `1` | Draft: perubahan dihitung ulang otomatis / Terkunci: semua perubahan struktur ditolak | Admin |
| `scope_work_items.is_start_date_overridden` | `0` / `1` | Warisan skema; tidak memengaruhi jadwal | — |

- **Turunan tanpa kolom** (dihitung saat baca atau saat hitung ulang, tidak disimpan):
  - Status item "Selesai (Pre-System)" = `remaining_qty = 0`.
  - Kapasitas harian item = jumlah tim aktif × `daily_plan_per_team`.
  - Item bermasalah (D10) = `remaining_qty > 0` dan tidak ada tim aktif yang dialokasikan.
  - Total effort proyek = Σ `effort_mh`; bobot tampilan = `effort_mh / total effort` (dibulatkan saat tampil).
  - Bila total effort = 0 (belum ada item): semua bobot 0,00% (PRD §8.1).
  - Item bermasalah: tanpa bucket dan `estimated_end_date = NULL` (PRD D10).
  - Bobot periode % dan kumulatif % (PRD §8.1), idle time, overlap, dan histogram personil (PRD §9) dihitung dari tabel hasil saat halaman dibaca; tidak disimpan.

## 6. Relationships & referential actions

| From | To | Cardinality | On delete | On update |
| --- | --- | --- | --- | --- |
| users.role_id | roles.id | N-1 | restrict | cascade |
| role_permissions.role_id | roles.id | N-1 | cascade | cascade |
| role_permissions.permission_id | permissions.id | N-1 | cascade | cascade |
| scopes.facility_area_id | facility_areas.id | N-1 | cascade (cakupan, item, alokasi, bucket ikut terhapus) | cascade |
| scope_work_items.scope_id | scopes.id | N-1 | cascade (alokasi dan bucket ikut terhapus) | cascade |
| scope_work_items.work_item_type_id | work_item_types.id | N-1 | restrict (Jenis Item yang dipakai tidak dapat dihapus) | cascade |
| teams.primary_work_item_type_id | work_item_types.id | N-1 | set null | cascade |
| work_item_team_assignments.scope_work_item_id | scope_work_items.id | N-1 | cascade | cascade |
| work_item_team_assignments.team_id | teams.id | N-1 | restrict (Tim yang masih dialokasikan harus dilepas dulu) | cascade |
| daily_plan_buckets.scope_work_item_id | scope_work_items.id | N-1 | cascade | cascade |
| daily_plan_buckets.team_id | teams.id | N-1 | restrict | cascade |

## 7. Constraints & indexes

| Table | Constraint / Index | Columns | Why |
| --- | --- | --- | --- |
| project_settings | CHECK `id = 1` | id | Tepat satu baris |
| users | unique (case-insensitive) | email | Satu akun per surel |
| roles | unique | name | Nama peran tunggal |
| permissions | unique | code | Kode hak akses tunggal |
| role_permissions | unique | (role_id, permission_id) | Tidak ada pasangan ganda |
| facility_areas | unique | code | Kode sistem tunggal |
| scopes | unique | (facility_area_id, sequence_order) | Nomor internal tunggal per area |
| scopes | unique | code | Kode sistem tunggal |
| work_item_types | unique | code | Kode sistem tunggal |
| work_item_types | unique | name | Nama jenis pekerjaan tunggal (keputusan pemilik produk 2026-12-03) |
| teams | unique (case-insensitive) | code | Kode Tim unik (PRD §7.1) |
| teams | CHECK `headcount >= 1` | headcount | Jumlah orang positif |
| scope_work_items | unique | (scope_id, work_item_type_id) | Satu item per jenis per cakupan |
| scope_work_items | CHECK `qty_target > 0` | qty_target | PRD §7.4 |
| scope_work_items | CHECK `installed_to_date >= 0 AND installed_to_date <= qty_target` | installed_to_date | PRD §7.4 |
| scope_work_items | CHECK `daily_plan_per_team > 0` | daily_plan_per_team | PRD §7.4 |
| work_item_team_assignments | unique | (scope_work_item_id, team_id) | Tim sekali per item |
| work_item_team_assignments | index | (team_id) | Mencari item dan idle time per tim |
| daily_plan_buckets | unique | (scope_work_item_id, team_id, plan_date) | Satu bucket per tim per hari |
| daily_plan_buckets | index | (plan_date) | Matriks harian, Kurva-S, histogram |
| daily_plan_buckets | index | (team_id, plan_date) | Alur tim dan overlap |
| project_calendar_exceptions | unique | calendar_date | Satu pengecualian per tanggal |

- Aturan yang tidak dapat dinyatakan sebagai CHECK dan ditegakkan aplikasi: `INACTIVE_SATURDAY` hanya pada tanggal Sabtu; `NATIONAL_HOLIDAY` hanya Senin–Sabtu (Minggu selalu libur; usulan agen); `Sisa Qty > 0` wajib minimal satu tim aktif saat disimpan.

## 8. Normalization & denormalization decisions

- **Normal form target:** 3NF untuk tabel masukan.
- **Denormalisasi yang disengaja:** kolom hasil pada `scope_work_items` dan seluruh `daily_plan_buckets`. Alasan: laporan dan dashboard membaca hasil tanpa menghitung ulang (TRD FR12). Kolom hasil dimiliki mesin; rute tidak menulisnya.
- **Kolom hasil ditulis ulang penuh:** setiap hitung ulang menghapus semua bucket dan menulis ulang semua kolom hasil dalam transaksi yang sama dengan perubahan masukan (TRD FR9). Tidak ada pembaruan bertahap.
- **Bobot sebagai cache:** `weight_percentage`, `installed_weight_percentage`, dan `planned_weight_percentage` adalah cache tampilan. Total dan laporan dihitung dari `effort_mh`, bukan dijumlahkan dari cache, agar Σ bobot tepat 100% (TRD FR10).
- **Trade-off:** konsistensi dijamin transaksi; biayanya waktu hitung ulang penuh pada setiap mutasi (target TRD §4).

## 9. Data classification, retention & compliance

| Table / column | Classification | Holds personal data? | Retention | Deletion |
| --- | --- | --- | --- | --- |
| users.email | PII | yes | selama akun ada | hapus baris (Fase 2) |
| users.password_hash | rahasia | no | selama akun ada | hapus baris |
| seluruh tabel lain | internal | no (tim tanpa nama personil) | selama umur proyek | hapus sesuai §6 |

- **Regulatory:** tidak ada regulasi khusus (dikonfirmasi pemilik produk 2026-12-03).
- **Backup & recovery:** mode lokal = salin folder data (PRD §13 no. 10). Aplikasi menyalin basis data ke folder `backups` sebelum setiap migrasi, 3 berkas terakhir disimpan (TRD §11). Tombol **Salin Backup** di Dashboard menyalin basis data atas permintaan pengguna (PRD §3, AC14).

## 10. Traceability

| Table | Requirement (PRD) | Notes |
| --- | --- | --- |
| users | §3, §5.1, AC12 | dibuat setup awal |
| roles, permissions, role_permissions | §5.2, T6 | RBAC Fase 2 |
| project_settings | §8.3, D2, D5 | lock global, tanggal mulai |
| facility_areas | §7.3 | jadwal dihitung terpisah per area |
| scopes | §7.3 | kode & nama; urutan dari tanggal |
| work_item_types | §7.1, AC10 | tanpa effort |
| teams | §7.1, AC10, §9.3 | `headcount` untuk histogram |
| scope_work_items | §7.4, §8.1, §8.2, AC1–AC5, D6, D13 | masukan + hasil |
| work_item_team_assignments | §7.4, AC10 | |
| daily_plan_buckets | §8.3, AC5, AC8, D14 | tabel hasil |
| project_calendar_exceptions | §7.2, AC6, D1 | |

## 11. Migrations & versioning

- **Tool:** Alembic di atas SQLAlchemy 2.0 (STACK.md).
- Migrasi adalah otoritas struktur; dokumen ini diubah dalam perubahan yang sama.
- **Migrasi pertama:** `0001_initial` (13 tabel + seed `roles.ADMIN` + satu baris `project_settings`).
- **Latest migration:** belum ada (belum ada kode).
- **Rollback:** `alembic downgrade` di dev. Pada aplikasi lokal: pulihkan berkas backup basis data (TRD §11).
- **Destructive-change policy:** perluas-dulu-baru-kontraksi; migrasi harus bisa dijalankan pada basis data versi N-1 tanpa kehilangan data.

## 12. Freshness & change log

| Version | Date | Author | Change |
| --- | --- | --- | --- |
| v0.1 | 2026-12-03 | agen | Model awal |

- Last updated: 2026-12-03 - Schema version: 0 (belum ada migrasi)

## 13. Open questions

Tidak ada pertanyaan terbuka. Jawaban pemilik produk (2026-12-03):

- Q4: sisa hari terakhir dibagi merata ke semua tim, sisa pembagian ke tim urutan lebih awal (aturan di TRD FR8).
- Q5: kuantitas berskala 10^-3 - diputuskan.
- Q7: `work_item_types.name` harus unik (§7).
## 14. Links

- Upstream: [TRD.md](TRD.md) - [PRD.md](PRD.md)
- Stack: [STACK.md](STACK.md)
