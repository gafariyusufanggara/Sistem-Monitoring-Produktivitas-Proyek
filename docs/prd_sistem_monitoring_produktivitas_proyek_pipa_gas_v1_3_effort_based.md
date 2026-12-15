# Product Requirements Document (PRD)
<!-- ARSIP — sumber riset v1.3. Sudah dikonsolidasi ke docs/PRD.md (v2.1). Jangan jadikan acuan: rumus bobot, kalender Sabtu, dan lock sudah berubah. -->
## Sistem Monitoring Produktivitas Proyek Pipa Gas — Fase 1: Modul Perencanaan (Baseline Planning & Productivity Reporting)

* **Versi Dokumen:** 1.3 (Effort-Based Automatic Weighting & Simplified Team Model)
* **Status:** Siap untuk Desain Arsitektur Sistem & Pengembangan
* **Fokus Modul:** Manajemen Master Data (Tim Ringkas, Katalog Jenis Pekerjaan + Standar Man-Hours/Poin, Kalender Kerja), Hierarki Area & Cakupan, *Cut-Off* Progres Awal (`Terpasang S/D`), Pembobotan Otomatis Berbasis *Effort*, Penjadwalan Estafet (*Leveling*), serta Laporan Rencana Produktivitas & Visualisasi Alur Tim.

---

## 1. Latar Belakang & Tujuan Produk

### 1.1 Latar Belakang
Pada proyek konstruksi pipa gas yang sedang berjalan, pekerjaan terbagi ke dalam beberapa area fasilitas dan zona cakupan (*scope*) yang dikerjakan secara berurutan (estafet) oleh tim-tim lapangan. Agar pengukuran produktivitas tim akurat dan tidak terdistorsi oleh perbedaan harga material (seperti mahal/murahnya komponen *valve* atau pipa), sistem menerapkan pembobotan otomatis berbasis **Effort-Based (*Standar Man-Hours / Poin Kesulitan*)** yang dikombinasikan dengan pencatatan progres *cut-off* (`Terpasang S/D`) dan penjadwalan estafet antar-cakupan.

### 1.2 Tujuan Fase 1
1. Menyediakan struktur data hierarkis proyek dengan CRUD lengkap: **Area Fasilitas → Cakupan → Item Pekerjaan → Alokasi Tim**.
2. Mengakomodasi data *cut-off* proyek berjalan melalui pencatatan **`Terpasang S/D`** dan kalkulasi otomatis **`Sisa Qty`**.
3. Menghilangkan input bobot manual di tingkat Cakupan melalui **Pembobotan Otomatis Berbasis *Effort* (`Qty Target × Standar Man-Hours`)** sehingga total bobot seluruh proyek selalu presisi **100,00%** tanpa risiko salah hitung manual.
4. Mengotomatisasi perhitungan **Estimasi Tanggal Selesai** dan penjadwalan estafet (*sequential leveling*) antar-Cakupan berdasarkan kalender kerja proyek.
5. Menghasilkan laporan rencana produktivitas **Harian, Mingguan (Senin–Minggu), dan Bulanan** yang mencakup volume output, perolehan bobot beserta asal satuan & *Man-Hours*-nya, alur pergerakan tim (tabel & diagram visual Mermaid.js), deteksi *team idle time*, serta histogram kebutuhan personil.
6. Menyediakan fondasi arsitektur otorisasi berbasis peran (*RBAC-ready*) yang pada Fase 1 dioperasikan penuh oleh **Admin**, namun siap ditambahkan peran pengguna lapangan pada Fase 2.

### 1.3 Ruang Lingkup (Scope)

| Kategori | Cakupan Fitur |
| :--- | :--- |
| **In-Scope (Fase 1)** | • Autentikasi & Manajemen Pengguna dengan peran tunggal **Admin** (fondasi tabel *Role & Permission* disiapkan untuk ekspansi Fase 2).<br>• Master Tim ringkas (**Nama Tim**, **Jumlah Orang dalam Tim**, dan **Tugas Utama** sebagai label informasional) dengan penugasan fleksibel lintas jenis pekerjaan.<br>• Katalog Master Jenis Item Pekerjaan lengkap dengan **Satuan (UoM)** dan **Standar Man-Hours / Poin per Satuan**.<br>• Pengaturan Kalender Kerja Proyek (Sabtu default libur dengan opsi aktif per tanggal, Minggu pasti libur, dan input Hari Libur Nasional).<br>• CRUD Hierarki Area Fasilitas, urutan Cakupan, dan Item Pekerjaan per Cakupan dengan kalkulasi otomatis `Sisa Qty` dan `Bobot (%)`.<br>• Kalkulasi otomatis kapasitas tim, estimasi tanggal selesai (berbasis `Sisa Qty`), estafet jadwal antar-Cakupan (*cascade scheduling*), dan distribusi rencana harian (*daily bucketing*).<br>• Laporan Rencana Produktivitas (Harian, Mingguan Senin–Minggu, Bulanan), Rincian Transparansi Bobot (*Man-Hours* & Satuan), Diagram Alur Tim (Mermaid.js), Deteksi *Idle Time*, Histogram Tenaga Kerja, dan Ekspor CSV/SVG. |
| **Out-of-Scope (Fase 2)** | • Penambahan peran pengguna lapangan (*Site Admin / Field Inputter*) beserta pembatasan hak aksesnya.<br>• Input laporan progres harian aktual oleh tim lapangan (*Daily Progress Report*).<br>• Pengurangan otomatis `Sisa Qty` dari transaksi harian lapangan, analisis deviasi (*Variance*), dan Kurva-S Aktual vs Rencana. |

---

## 2. Arsitektur Pengguna & Hak Akses (User Roles)

### 2.1 Peran Aktif Fase 1: Admin
Pada Fase 1, hanya terdapat satu peran operasional yaitu **Admin** dengan hak akses penuh (*Full Access*) untuk:
* Mengelola akun pengguna dan parameter global proyek.
* Mengelola Master Tim, Katalog Jenis Item Pekerjaan (beserta Standar *Man-Hours*), dan Kalender Kerja.
* Melakukan CRUD struktur Area Fasilitas, urutan Cakupan, dan rencana Item Pekerjaan.
* Mengakses seluruh laporan rencana produktivitas, mengekspor laporan, dan melakukan *Baseline Lock / Unlock*.

### 2.2 Kesiapan Arsitektur Fase 2 (*Extensible RBAC*)
Skema basis data dan *middleware* otorisasi dibangun menggunakan pola **Role-Based Access Control (RBAC)** (`users` → `roles` → `permissions`). Penambahan peran baru pada Fase 2 (seperti *Tim Lapangan / Site Inputter* yang hanya menginput realisasi harian pada Cakupan yang ditugaskan) dapat dilakukan melalui konfigurasi hak akses tanpa merombak inti sistem.

---

## 3. Spesifikasi Fungsional

### 3.1 Master Tim Ringkas & Katalog Jenis Item Pekerjaan
* **Master Tim (Komposisi Ringkas & Penugasan Fleksibel):**
  * Tim dibuat secara terpusat sebagai entitas tetap tanpa pencatatan nama personil individu.
  * Atribut Master Tim: `Kode Tim`, `Nama Tim` (contoh: *Tim Support 01*, *Tim Welding A*), `Jumlah Orang dalam Tim` (angka bulat positif, contoh: `6` orang), `Tugas Utama` (merujuk ke Jenis Item Pekerjaan), dan `Status` (*Aktif / Non-Aktif*).
  * **Aturan Fleksibilitas:** Atribut `Tugas Utama` bersifat **informasional** (ditampilkan sebagai keterangan saat memilih tim), **bukan pembatas sistem**. Admin bebas menugaskan tim mana pun yang berstatus *Aktif* ke jenis item pekerjaan apa pun.
* **Katalog Master Jenis Item Pekerjaan:**
  * Mencatat daftar jenis pekerjaan proyek beserta bobot usahanya: `Nama Jenis Pekerjaan` (contoh: *Pipe Support*, *Pipe Welding*, *Pipe Erection*), `Satuan (UoM)` (contoh: *Unit*, *Joint*, *Meter*), dan **`Standar Man-Hours / Poin per Satuan`** (angka desimal lebih dari 0, contoh: *Pipe Support = 4 MH/Unit*, *Pipe Welding = 10 MH/Joint*).
  * Nilai `Standar Man-Hours` menjadi dasar tunggal bagi sistem untuk menghitung persentase bobot setiap item di seluruh Cakupan secara otomatis.

### 3.2 Pengaturan Kalender Kerja Proyek
Sistem menggunakan kalender kerja terpusat sebagai acuan hari kerja efektif:
* **Senin – Jumat:** Otomatis berstatus **Hari Kerja**.
* **Minggu:** Otomatis berstatus **Hari Libur** (permanen).
* **Sabtu (Default Libur / Opsional Masuk):** Secara default berstatus **Hari Libur**. Admin dapat mengaktifkan tanggal Sabtu tertentu sebagai **Hari Kerja Aktif** jika dijadwalkan masuk/lembur.
* **Hari Libur Nasional:** Admin dapat mendaftarkan tanggal merah / cuti bersama sebagai **Hari Libur** pengecualian.

### 3.3 Hierarki Area Fasilitas & Urutan Cakupan (*Leveling*)
* **Level 1 — Area Fasilitas:**
  * Kategori wilayah utama proyek, seperti **On Plot** dan **Off Plot** (serta area tambahan lain yang dapat dibuat melalui CRUD Area).
  * Jalur estafet penjadwalan Cakupan berdiri sendiri (**terpisah**) di dalam masing-masing Area Fasilitas.
* **Level 2 — Cakupan (Scope / Zone):**
  * Sub-zona di dalam sebuah Area Fasilitas (contoh: `CTI06`, `CTI07`, `CTI08`).
  * Setiap Cakupan memiliki **`Nomor Urut` (*Sequence Order*)** (1, 2, 3, dst.) di dalam Area Fasilitasnya yang dapat digeser naik/turun untuk menentukan urutan estafet pekerjaan.

### 3.4 Perencanaan Item Pekerjaan, Cut-Off & Pembobotan Otomatis
Di dalam setiap Cakupan, Admin dapat menambahkan, mengedit, atau menghapus **Item Pekerjaan** tanpa perlu mengisi bobot manual:

| Nama Field | Tipe Input | Sifat | Aturan & Perilaku Sistem |
| :--- | :--- | :--- | :--- |
| **Jenis Item Pekerjaan** | Pilihan (Master) | Wajib | Memilih dari Katalog Jenis Item Pekerjaan. Otomatis menarik `Satuan (UoM)` dan `Standar Man-Hours` yang terkunci di master. |
| **Qty Target** | Angka Desimal | Wajib | Total volume keseluruhan untuk item tersebut di Cakupan ini (harus lebih dari 0). |
| **Terpasang S/D** | Angka Desimal | Wajib (Default: `0`) | Total volume kumulatif yang **sudah terpasang** sebelum sistem mulai digunakan (*cut-off baseline*). Nilai antara `0` hingga `Qty Target`. |
| **Sisa Qty** | Angka Desimal | Otomatis (Read-Only) | Dihitung otomatis dari `Qty Target - Terpasang S/D`. Menjadi dasar perhitungan durasi sisa pekerjaan. |
| **Total Man-Hours Item** | Angka Desimal | Otomatis (Read-Only) | Dihitung otomatis dari `Qty Target × Standar Man-Hours`. |
| **Bobot Item (%)** | Angka Desimal | Otomatis (Read-Only) | **Dihitung otomatis** secara proporsional dari `Total Man-Hours Item / Total Man-Hours Seluruh Proyek × 100%`. Akumulasi seluruh proyek selalu **100,00%**. |
| **Rencana Produksi** | Angka Desimal | Wajib | Target output harian **per 1 tim** (contoh: diisi `6`, artinya 1 tim ditargetkan menyelesaikan 6 satuan/hari). |
| **Alokasi Tim** | Multi-Select Master Tim | Wajib (Jika `Sisa Qty` > 0) | Memilih 1, 2, 3, atau lebih Master Tim secara fleksibel tanpa terkunci pada `Tugas Utama`. Semua tim terpilih mulai di tanggal yang sama dengan kapasitas seragam sesuai `Rencana Produksi`. |
| **Total Kapasitas Harian** | Angka Desimal | Otomatis (Read-Only) | Hasil perkalian `Jumlah Tim Dialokasikan × Rencana Produksi`. |
| **Tgl. Mulai** | Tanggal | Manual / Otomatis | • **Cakupan urutan ke-1** (untuk item terkait): Diisi **manual**.<br>• **Cakupan urutan ke-2 dst.**: Terisi **otomatis** pada hari kerja efektif berikutnya setelah `Estimasi Tgl. Selesai` item yang sama di Cakupan sebelumnya (tersedia opsi *manual override*). |
| **Estimasi Tgl. Selesai** | Tanggal | Otomatis | Dihitung otomatis berdasarkan `Tgl. Mulai`, durasi dari `Sisa Qty`, dan `Kalender Kerja Proyek`. |

---

## 4. Logika Kalkulasi & Aturan Bisnis (Business Rules)

### 4.1 Rumus Pembobotan Otomatis Berbasis Effort (*Man-Hours*)
1. **Total Effort Item ($E_{\text{item}}$):**
   $$E_{\text{item}} = \text{Qty Target} \times \text{Standar Man-Hours per Satuan}$$
2. **Total Effort Seluruh Proyek ($E_{\text{total}}$):**
   $$E_{\text{total}} = \sum_{k=1}^{M} E_{\text{item}, k}$$
3. **Bobot Item Otomatis ($\text{Bobot}_k$):**
   $$\text{Bobot}_k\text{ (\%)} = \left( \frac{E_{\text{item}, k}}{E_{\text{total}}} \right) \times 100\%$$
4. **Bobot per 1 Satuan Fisik:**
   $$\text{Bobot per Satuan (\%)} = \frac{\text{Bobot}_k\text{ (\%)}}{\text{Qty Target}_k} = \left( \frac{\text{Standar Man-Hours}_k}{E_{\text{total}}} \right) \times 100\%$$
5. **Bobot Awal (*Cut-Off*) & Kontribusi Bobot Periode:**
   $$\text{Bobot Awal (\%)} = \text{Terpasang S/D} \times \text{Bobot per Satuan (\%)}$$
   $$\text{Bobot Periode (\%)} = \text{Output Rencana Periode (Satuan)} \times \text{Bobot per Satuan (\%)}$$

**Contoh Simulasi Pembobotan Otomatis:**
* Proyek memiliki dua item:
  1. `CTI06 — Pipe Support`: `Qty Target = 100 Unit`, Standar = `4 MH/Unit` → Total Effort = **`400 MH`**.
  2. `CTI06 — Pipe Welding`: `Qty Target = 60 Joint`, Standar = `10 MH/Joint` → Total Effort = **`600 MH`**.
* Total Effort Proyek = $400 + 600 = \mathbf{1.000\text{ MH}}$.
* Sistem otomatis menetapkan bobot:
  * `CTI06 — Pipe Support` = $400 / 1.000 = \mathbf{40,00\%}$ (atau **`0,400%/Unit`**).
  * `CTI06 — Pipe Welding` = $600 / 1.000 = \mathbf{60,00\%}$ (atau **`1,000%/Joint`**).
  * Total akumulasi otomatis = **`100,00%`**.

### 4.2 Rumus Sisa Pekerjaan, Durasi & Tanggal Selesai
1. **Perhitungan `Sisa Qty`:**
   $$\text{Sisa Qty} = \text{Qty Target} - \text{Terpasang S/D}$$
   * *Kasus Khusus (`Sisa Qty = 0`):* Status item ditandai **Selesai (Pre-System)** dengan durasi `0 hari`, dan rantai estafet langsung diteruskan ke Cakupan berikutnya.
2. **Total Kapasitas Produksi Harian:**
   $$\text{Total Kapasitas Harian} = N_{\text{tim}} \times R_{\text{produksi}}$$
3. **Kebutuhan Hari Kerja (Durasi Sisa Pekerjaan):**
   $$\text{Durasi Kerja (Hari)} = \lceil \frac{\text{Sisa Qty}}{\text{Total Kapasitas Harian}} \rceil$$
4. **Penentuan `Estimasi Tgl. Selesai`:**
   * `Tgl. Mulai` dihitung sebagai **Hari Kerja ke-1**. Sistem menghitung maju sebanyak `Durasi Kerja` hari dengan **melewati seluruh hari Minggu, hari Sabtu yang tidak diaktifkan, dan tanggal Libur Nasional**.

### 4.3 Aturan Estafet Antar-Cakupan & *Daily Bucketing*
* **Estafet Berbasis Jenis Item & Area Fasilitas:** Rantai estafet menghubungkan jenis Item Pekerjaan yang sama di dalam satu Area Fasilitas sesuai `Nomor Urut` Cakupan, dengan *Skip Logic* otomatis jika Cakupan di tengah urutan tidak memiliki item tersebut.
* **Last-Day Capping:** Pada distribusi harian (`daily_plan_buckets`), hari kerja terakhir menerima sisa volume aktual ($\text{Sisa Qty} - \sum_{i=1}^{D-1} \text{Output}_i$) agar penjumlahan harian, mingguan (Senin–Minggu), dan bulanan selalu presisi 100% sama dengan `Sisa Qty` dan `Sisa Bobot (%)`.
* **Auto Re-Balancing & Baseline Lock:** Selama status Area Fasilitas masih *Draft*, penambahan atau perubahan `Qty Target` item baru otomatis menyeimbangkan ulang persentase bobot seluruh proyek agar tetap `100,00%`. Setelah status **Baseline Locked** diaktifkan, perubahan struktur dikunci.

---

## 5. Spesifikasi Modul Laporan Rencana Produktivitas & Visualisasi

1. **Periode Agregasi Kalender Standar:** **Harian**, **Mingguan (Senin – Minggu)**, dan **Bulanan**.
2. **Laporan Ringkasan Item & Transparansi Bobot (*Effort-Based*):**
   * Menampilkan tabel matriks output satuan, `+ Bobot Periode (%)`, `Kumulatif (%)`, grafik **Kurva-S Baseline**, serta panel **Transparansi Bobot** yang menjelaskan rincian: `Jumlah Satuan × Standar Man-Hours = Effort Periode (MH)` dan konversinya ke persentase bobot proyek.
3. **Laporan Ringkasan Plan Tim, *Idle Time*, & Visual Alur (Mermaid.js):**
   * Merender diagram visual alur pergerakan tim (**Flowchart** dan **Gantt Chart**) menggunakan **Mermaid.js**, tabel kronologis jadwal tim (menampilkan status *Tugas Utama* vs *Lintas Spesialisasi*), serta deteksi otomatis celah hari kosong (*Team Idle Time*).
4. **Laporan Histogram Tenaga Kerja (*Manpower Plan*):**
   * Menghitung puncak kebutuhan personil aktif per hari, minggu, dan bulan dari akumulasi **`Jumlah Orang dalam Tim`** pada Master Tim yang terjadwal bekerja.
5. **Ekspor Laporan:** Mendukung ekspor data matriks ke **CSV/Excel** dan unduh diagram alur tim ke format **SVG**.

---

## 6. Model Entitas Data Konseptual

* `users`, `roles` (Fase 1: `ADMIN`), `permissions`, `role_permissions` *(RBAC-ready untuk Fase 2)*
* `facility_areas`: `id`, `code`, `name`, `description`, `is_baseline_locked`
* `scopes`: `id`, `facility_area_id`, `sequence_order`, `code`, `name`
* `work_item_types`: `id`, `code`, `name`, `default_uom`, `standard_man_hours` *(kunci perhitungan bobot otomatis berbasis effort)*
* `scope_work_items`: `id`, `scope_id`, `work_item_type_id`, `qty_target`, `installed_to_date`, `remaining_qty`, `total_effort_mh` *(computed)*, `weight_percentage` *(computed)*, `daily_plan_per_team`, `planned_start_date`, `is_start_date_overridden`, `estimated_end_date`
* `teams`: `id`, `code`, `name`, `headcount` *(jumlah orang)*, `primary_work_item_type_id` *(informasional)*, `status`
* `work_item_team_assignments`: `id`, `scope_work_item_id`, `team_id`
* `daily_plan_buckets`: `id`, `scope_work_item_id`, `team_id`, `plan_date`, `planned_qty`, `planned_effort_mh`, `planned_weight_percentage`
* `project_calendar_exceptions`: `id`, `calendar_date`, `day_type` (`ACTIVE_SATURDAY` | `NATIONAL_HOLIDAY`), `description`