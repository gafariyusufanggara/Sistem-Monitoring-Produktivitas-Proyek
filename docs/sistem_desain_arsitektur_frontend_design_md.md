# Design System & Frontend Architecture (`design.md`)
<!-- ARSIP — desain awal. Sudah digantikan docs/DESIGN.md + docs/PRD.md §6. Jangan jadikan acuan: menu RBAC, JetBrains Mono, Mermaid, dan format 100.00% sudah tidak berlaku. -->
## GasPipe Control — Sistem Monitoring Produktivitas Proyek Pipa Gas (Fase 1)

---

## 1. Filosofi Desain & Struktur Layout
* **Layout Utama (*Application Shell*):** Menggunakan kombinasi **Fixed Left Sidebar** (`slate-900`) untuk navigasi antar-modul utama (*Dashboard Baseline*, *Area, Cakupan & Item*, *Master Tim & Jenis Item*, *Kalender Kerja & RBAC*, dan *Laporan Produktivitas*) serta **Sticky Top Bar** yang menampilkan indikator *real-time* **Total Effort Proyek (Man-Hours)**, **Bobot Proyek (`100.00%` Auto)**, dan status **Baseline Lock**.
* **Karakter Visual:** *Clean Enterprise Industrial SaaS* — memadukan ketegasan data rekayasa konstruksi EPC dengan hierarki kartu modern (`rounded-2xl`, `border-slate-200`, `shadow-sm`) yang bersih dan mudah dipindai.
* **Tipografi Terstruktur:**
  * `Inter` untuk label navigasi, judul cakupan, status badge, dan teks deskriptif.
  * `JetBrains Mono` (`font-variant-numeric: tabular-nums`) untuk seluruh angka rekayasa (`Qty Target`, `Terpasang S/D`, `Sisa Qty`, `Standar Man-Hours`, `Bobot %`, `Jumlah Orang Tim`, dan `Kapasitas/Hari`).

---

## 2. Palet Warna Semantik
| Token | Warna Tailwind | Fungsi di Antarmuka |
| :--- | :--- | :--- |
| **Canvas** | `slate-50` (`#F8FAFC`) | Latar belakang workspace utama. |
| **Sidebar & Scope Header** | `slate-900` (`#0F172A`) | Navigasi utama kiri dan header kartu urutan Cakupan (`#1`, `#2`, `#3`). |
| **Primary Brand Accent** | `indigo-600` (`#4F46E5`) | Tombol aksi utama CRUD, indikator rantai estafet otomatis, dan garis Kurva-S. |
| **Completion & Active Sat** | `emerald-600` (`#059669`) | Badge *Estimasi Tgl. Selesai*, status *Baseline Locked*, dan Sabtu Kerja Aktif. |
| **Cross-Specialty & Alert** | `amber-600` (`#D97706`) | Penanda tim *Lintas Spesialisasi*, banner *Cut-Off*, dan deteksi *Team Idle Time*. |
| **Holiday / Off-Day** | `rose-600` / `rose-50` | Penanda hari Minggu (libur permanen) dan Hari Libur Nasional. |

---

## 3. Arsitektur Perhitungan Otomatis (*Effort-Based Weighting*) & Modul CRUD

### 3.1 Master Tim Ringkas & Katalog Jenis Item (*Effort Definition*)
* **Master Tim (`masterTeams`):** Disederhanakan tanpa pencatatan nama personil individu. Hanya menyimpan `Kode Tim`, `Nama Tim`, `Jumlah Orang dalam Tim` (integer), `Tugas Utama` (label informasional, bukan pengunci penugasan), dan `Status`.
* **Katalog Jenis Item (`workItemTypes`):** Menjadi *Single Source of Truth* untuk **Satuan (UoM)** dan **Standar Man-Hours / Poin per Satuan**. Perubahan standar *Man-Hours* di katalog otomatis menghitung ulang bobot seluruh item terkait di semua Cakupan.

### 3.2 Hierarki Perencanaan (`Area Fasilitas → Cakupan → Item Pekerjaan`)
* **Tanpa Input Bobot Manual:** Form modal tambah/edit Item Pekerjaan di Cakupan tidak memiliki kolom input bobot manual. Admin cukup menginput `Qty Target`, `Terpasang S/D`, `Rencana Produksi/Tim/Hari`, dan memilih tim.
* **Kalkulasi Dua Tahap (*Two-Pass Engine*):**
  1. *Pass 1 (Project Effort Sum):* Menghitung `itemEffort = qtyTarget × standardManHours` untuk setiap item dan menjumlahkannya menjadi `totalProjectEffort`.
  2. *Pass 2 (Proportional Weight & Leveling):* Menghitung `weightPct = (itemEffort / totalProjectEffort) × 100`, menghitung `Estimasi Tgl. Selesai` estafet antar-Cakupan, dan memecah distribusi harian (`dailyBuckets`) dengan *Last-Day Capping*.

### 3.3 Laporan Produktivitas & Proyeksi Sumber Daya
1. **Ringkasan Item & Transparansi Bobot (*Effort Breakdown*):** Matriks agregasi **Harian / Mingguan (Senin–Minggu) / Bulanan**, grafik Kurva-S Baseline, dan panel rincian yang menampilkan `Output Satuan × Standar MH = Effort (MH)` serta konversi otomatisnya ke persentase bobot proyek.
2. **Alur Pergerakan Tim (Mermaid.js) & Idle Time:** Render otomatis diagram *Flowchart* perpindahan tim dan *Gantt* linimasa, disertai deteksi otomatis celah hari kerja kosong (*Team Idle Time*).
3. **Histogram Kebutuhan Tenaga Kerja (*Manpower Plan*):** Menghitung puncak kebutuhan personil aktif per periode berdasarkan akumulasi `Jumlah Orang dalam Tim` yang terjadwal.