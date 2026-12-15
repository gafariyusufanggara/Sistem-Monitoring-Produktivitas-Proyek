---
version: "1.1"
name: "Sistem Monitoring Produktivitas Proyek (SMP) - Design System"
description: "Clean Enterprise Industrial SaaS untuk baseline planning proyek konstruksi. Tanpanya UI terlihat acak; bersamanya semua layar terbaca seperti satu produk."
colors:
  primary: "#4F46E5"
  on-primary: "#FDFCFF"
  secondary: "#047857"
  on-secondary: "#FFFFFF"
  warning: "#B45309"
  on-warning: "#FFFFFF"
  error: "#E11D48"
  on-error: "#FFFFFF"
  surface: "#F3F6FA"
  on-surface: "#0F172A"
  surface-container: "#FDFDFE"
  on-surface-container: "#0F172A"
  outline: "#CBD5E1"
  outline-variant: "#E2E8F0"
typography:
  display:
    fontFamily: "Inter, Segoe UI, system-ui, -apple-system, sans-serif"
    fontSize: "1.875rem"
    fontWeight: 800
    lineHeight: 1.2
  headline:
    fontFamily: "Inter, Segoe UI, system-ui, -apple-system, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.3
  title:
    fontFamily: "Inter, Segoe UI, system-ui, -apple-system, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.4
  body:
    fontFamily: "Inter, Segoe UI, system-ui, -apple-system, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Inter, Segoe UI, system-ui, -apple-system, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 500
    lineHeight: 1.4
  mono:
    fontFamily: "Consolas, 'Lucida Console', 'SFMono-Regular', monospace"
    fontSize: "0.875rem"
    fontWeight: 500
    lineHeight: 1.4
rounded:
  sm: "0.375rem"
  md: "0.5rem"
  lg: "0.75rem"
  xl: "1.5rem"
  full: "9999px"
spacing:
  xs: "0.25rem"
  sm: "0.5rem"
  md: "1rem"
  lg: "1.5rem"
  xl: "2rem"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.on-primary}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0.625rem 1rem"
  button-secondary:
    backgroundColor: "{colors.surface-container}"
    textColor: "{colors.on-surface-container}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0.625rem 1rem"
  card:
    backgroundColor: "{colors.surface-container}"
    textColor: "{colors.on-surface-container}"
    typography: "{typography.body}"
    rounded: "{rounded.lg}"
    padding: "1.5rem"
  input:
    backgroundColor: "{colors.surface-container}"
    textColor: "{colors.on-surface-container}"
    typography: "{typography.body}"
    rounded: "{rounded.md}"
    padding: "0.5rem 0.75rem"
  badge:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.on-surface}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "0.125rem 0.75rem"
  badge-warning:
    backgroundColor: "{colors.warning}"
    textColor: "{colors.on-warning}"
    typography: "{typography.label}"
    rounded: "{rounded.full}"
    padding: "0.125rem 0.75rem"
  sidebar-link:
    backgroundColor: "{colors.on-surface}"
    textColor: "{colors.surface}"
    typography: "{typography.label}"
    rounded: "{rounded.md}"
    padding: "0.5rem 0.75rem"
---

# Design System

> SMP = Sistem Monitoring Produktivitas Proyek (Fase 1: Baseline Planning).
> Sumber: `docs/PRD.md` (scope), `docs/sistem_desain_arsitektur_frontend_design_md.md` (token sumber, arsip),
> prototipe `prototype/` (layout + interaksi). Implementasi token: `prototype/css/tokens.css` (67 CSS custom properties).
> Sistem ini terkunci untuk semua layar. SOP `.opencode/sops/DESIGN_LAW.md` menang bila konflik.

## Overview

Bayangkan papan jadwal dinding kontraktor EPC: kertas putih bersih, tulisan tangan rapi, angka
digarisbawahi indigo. SMP adalah versi digitalnya. Pengguna utama adalah Admin yang menginput
baseline (Area, Cakupan, Item, Tim) lalu membaca laporan rencana setiap hari. Visualnya "Clean
Enterprise Industrial SaaS": kertas terang, teks slate pekat, aksen indigo hanya untuk tindakan
primer dan garis data. Sidebar gelap menjadi jangkar visual; workspace terang menjaga angka
rekayasa tetap mudah dipindai delapan jam sehari. Tidak ada dekorasi yang tidak membawa informasi.

## Colors

Aksen primer indigo dipakai hanya untuk tombol aksi utama (Tambah, Simpan, Ekspor), indikator rantai
estafet otomatis, dan garis Kurva-S. Hijau emerald dipakai hanya untuk selesai atau aktif
(Estimasi Tgl. Selesai, Baseline Locked, Sabtu Kerja Aktif). Amber hanya untuk peringatan
(Lintas Spesialisasi, banner Cut-Off, idle time). Rose hanya untuk hari libur (Minggu permanen,
Libur Nasional). Permukaan kertas terang `{colors.surface}` adalah latar workspace; kartu putih
`{colors.surface-container}` di atasnya; garis pemisah `{colors.outline-variant}` tipis tapi terlihat.
Sidebar memakai latar gelap `{colors.on-surface}` (`slate-900`) dengan teks terang di atasnya.

Kontras terhitung (WCAG 2.2 AA, ambang 4.5:1 untuk teks):

| Pasangan | Rasio |
|---|---|
| `{colors.on-primary}` di `{colors.primary}` | 6.15:1 |
| `{colors.on-secondary}` di `{colors.secondary}` | 5.96:1 |
| `{colors.on-warning}` di `{colors.warning}` | 4.72:1 |
| `{colors.on-surface}` di `{colors.surface}` | 14.25:1 |
| `{colors.on-surface}` di `{colors.surface-container}` | 16.10:1 |

Verdict: semua pasangan lolos AA untuk teks normal (4.5:1).

## Typography

Dua keluarga, dibagi tugas tegas. Inter (atau sistem UI) untuk semua label, judul, badge, teks
deskriptif. Mono sistem (`Consolas` / `SFMono-Regular`) untuk semua angka rekayasa: `Qty Target`,
`Terpasang S/D`, `Sisa Qty`, `Durasi`, `Bobot %`, `Jumlah Orang Tim`, `Kapasitas/Hari`.
Angka mono memakai `font-variant-numeric: tabular-nums` agar kolom sejajar saat mengedit berulang.
Judul modul memakai skala headline, angka KPI memakai display. Tidak ada label huruf besar
ter-track; label selalu sentence case satu tingkat lebih kecil dari teks utama.

## Layout

Satu Application Shell: Fixed Left Sidebar selebar 260px plus Sticky Top Bar tinggi 64px.
Sidebar Fase 1 memakai tiga grup. **Ringkasan** berisi Dashboard, Rencana Progress, dan Rencana Kerja.
**Perencanaan** berisi Area, Cakupan dan Item; Master Tim dan Jenis Item; serta Kalender Kerja.
**Laporan** berisi Laporan Produktivitas. Tidak ada grup Data Master pada Fase 1.
RBAC tidak menjadi menu Fase 1 karena peran operasional hanya Admin. Pengguna dan hak akses masuk grup
Administrasi terpisah saat Fase 2 memerlukan peran lapangan. Top Bar menampilkan indikator realtime (Total Effort MH,
Bobot `100,00%` Auto, status Baseline Lock) dan tidak pernah tertutup konten. Workspace memakai
grid konten maksimal 1400px, padding `{spacing.lg}` antar kartu. Di 1280px KPI tampil satu baris,
di 768px dua kolom, di 320px satu kolom dengan tabel ditumpuk jadi kartu (sticky header tetap).
Setiap permukaan async wajib punya state kosong, memuat, dan galat (QUALITY_GATE).

## Elevation & Depth

Kedalaman dari dua alat saja: garis `1px {colors.outline-variant}` dan bayangan halus
`shadow-sm` pada kartu. Tidak ada jendela kaca, tidak ada bayangan bertingkat. Kartu berlapis di
dalam kartu dilarang. Modal dialog memakai `::backdrop` gelap 50% dan elevation lebih tinggi dari
banner inline. Toast di kanan bawah tidak menggeser layout (fixed, pointer-events none di bungkus).

## Shapes

Kartu memakai radius besar `{rounded.lg}` agar terasa modern; tombol dan input memakai radius
sedang `{rounded.md}`; badge dan status memakai `{rounded.full}`. Sidebar header Cakupan
(`#1`, `#2`, `#3`) memakai gelap yang sama dengan sidebar agar urutan estafet terbaca sebagai satu
rantai. Tidak ada elemen sudut tajam selain garis penanda status; tidak ada radius 32px ke atas.

## Motion & Micro-interaction

Semua transisi 150-250ms dengan easing ease-out. Tidak ada animasi layout (width, height, top,
left); hanya opacity dan transform. Baris tabel yang berubah (misal bobot terhitung ulang) berkedip
subtle 150ms sebagai konfirmasi, bukan animasi perhatian. Semua gerak mematuhi
`prefers-reduced-motion: reduce` (konten tetap terlihat tanpa JS). Setiap kontrol interaktif punya
`:focus-visible` instan (outline 2px `{colors.primary}` offset 2px).

## Voice & Content Strategy

Bahasa Indonesia formal-teknis, konsisten dengan PRD: angka memakai koma desimal (`58,62%`), tanggal
`DD MMM YYYY`, unit ditulis sebagai satuan (`100 Unit`, `60 Joint`). Istilah domain selalu sama:
Area Fasilitas, Cakupan (Scope), Item Pekerjaan, Terpasang S/D, Sisa Qty, Bobot, Man-Hours, Estafet.
Tombol berbentuk kata kerja (`Tambah Item`, `Simpan Baseline`, `Unduh CSV`). Pesan galat menyatakan
sebab dan perbaikan dalam satu kalimat, tanpa minta maaf berlebihan. Tidak ada metrik, testimoni,
logo, atau gambar palsu.

## Components

**Button primer dan sekunder:** primer untuk satu tindakan utama per layar, sekunder untuk
batal dan aksi minor. Alt-text dan `aria-label` wajib berbeda antar tombol yang sama tampilannya.

**Card:** bungkus ringkasan per area, KPI, dan blok laporan. Judul memakai `{typography.title}`,
isi memakai `{typography.body}` atau `{typography.mono}` untuk angka. Kartu tidak boleh bersarang.

**Kartu metrik prototipe:** Dashboard, Rencana Progress, Rencana Kerja, Rencana Area,
dan Rencana Produktivitas berbagi permukaan, border, radius, dan bayangan `.card`.
Metrik memakai padding ringkas (12–16 px), label 12 px, nilai 16–20 px, serta satuan atau
keterangan 12 px. Gunakan angka tabular; tanggal boleh memakai font UI. Ringkasan per area pada Dashboard
memakai satu kartu per area tanpa kartu pembungkus. Daftar tim di dalam panel
memakai pemisah, bukan kartu dengan permukaan kedua.

**Ruang kerja katalog (grid kartu):** Halaman Tim & Item Pekerjaan memakai strip KPI empat kartu,
lalu satu kartu section yang memuat segmented control dua tab (Tim / Jenis Item) di tengah kepala kartu —
`role="tablist"`, `aria-selected` — pencarian, filter status, jumlah, dan tombol tambah. Di bawahnya grid
kartu responsif; tiap entitas adalah sub-kartu berbingkai tipis tanpa bayangan di dalam kartu section,
bukan kartu pembungkus kedua. Tiap entitas memuat identitas dan kode, status, atribut operasional (tugas
utama atau satuan), dua metrik ringkas (personel dan alokasi, atau volume target dan pemakaian), serta
menu kebab Edit/Hapus dengan `aria-label` berbeda per baris. Angka memakai mono tabular dan hanya dari
data nyata. Pada layar kecil grid menjadi satu kolom.

**Kalender Kerja:** Langsung tampilkan grid Januari–Desember untuk tahun berjalan. Pemilih tahun diletakkan di kanan baris legenda, tanpa teks jumlah bulan. Setiap bulan memakai satu kartu dengan jumlah hari kerja efektif dan tujuh kolom hari, plus daftar libur nasional bulan itu di bawah grid (sengaja menduplikasi ringkasan tahun). Grid menyesuaikan jumlah kolom dengan ruang yang tersedia tanpa gulir horizontal. Daftar libur nasional tahun terpilih tampil sebagai satu strip di atas grid (dengan keadaan kosong bila belum ada). Merah berarti hari libur — Sabtu yang diliburkan (L) dan libur nasional (N); Minggu tetap netral. Sabtu dan libur nasional tetap dapat dikelola dari tanggalnya.

**Kontrol pilihan:** Tab katalog, pilihan area, dan pilihan periode atau diagram mengikuti
ukuran label dan tinggi minimum yang sama (12 px dan 36 px). Pilihan aktif memakai latar
indigo lembut, border indigo muda, dan teks indigo gelap. Gunakan `aria-selected` untuk
peran tab dan `aria-pressed` untuk tombol pilihan. Simpan tombol isi indigo untuk aksi utama.

**Table:** memakai `<table>` semantik dengan `<thead>`, `<th scope>`, `<caption>`. Checkbox baris
untuk seleksi massal. Baris header sticky dalam wadah `overflow: auto` dengan `tabindex="0"` dan
`role="region"`, label kolom disuntik via `::before` pada layar kecil (kontainer < 600px menjadi
kartu bertumpuk).

**Modal dialog:** `<dialog>` native dengan `showModal()`, judul `aria-labelledby`, tombol batal
dengan `autofocus` pada aksi destruktif. Field bobot tidak ada; form item hanya `Qty Target`,
`Terpasang S/D`, `Rencana Produksi`, memilih tim, dengan pratinjau Sisa / Man-Hours / Bobot realtime.

**Sidebar dan top bar:** link sidebar `{components.sidebar-link}` dengan status aktif indigo. Sidebar tidak menampilkan identitas pengguna; nav-nya menggulir sendiri bila menu bertambah, sementara kepala sidebar tetap di tempat. Identitas pengguna diringkas menjadi tombol avatar dan peran di ujung kanan top bar; klik tombol itu membuka menu akun berisi avatar, peran, email, dan aksi Keluar. Email hanya tampil di dalam menu, bukan di top bar.

**Badge dan status:** badge `{components.badge}` untuk label; status selesai (emerald), lintas
spesialisasi (amber), libur (rose). Simbol tidak boleh hanya warna; selalu ada teks atau ikon.

**Kurva-S, Gantt, Histogram:** Kurva-S memakai garis indigo 2px di atas sumbu slate-200; Gantt
memakai batang indigo dengan penanda estafet; histogram manpower memakai batang slate dengan puncak
disorot indigo. Setiap chart wajib punya tabel data alternatif semantik di bawahnya.

**Kurva-S rencana proyek:** area di bawah garis memakai isian indigo transparan yang memudar ke
bawah (bukan ungu-biru). Titik awal S/D digambar berlubang, periode puncak bobot memakai cincin
gelap, dan legendanya selalu tampil di atas chart. Periode yang dipilih ditandai garis vertikal
indigo dan titik bertebal, dengan tabel matriks yang menyorot baris sama. Header matriks memakai
dua tingkat: baris kelompok kolom ("Output pekerjaan", "Perolehan bobot") lalu baris kolom.

## Do's and Don'ts

Do:

- Baca PRD fase aktif sebelum menambah layar.
- Memakai token untuk semua warna dan font.
- Menulis angka rekayasa dengan mono tabular-nums.
- Menyediakan tabel alternatif untuk setiap chart.
- Menulis satu aksi primer per layar.

Don't:

- Menambah kolom bobot manual di form item.
- Memakai CDN untuk font atau chart (bundle lokal, offline kantor).
- Memakai gradient ungu-biru, kartu di dalam kartu, eyebrow, atau dot status dekoratif.
- Memakai tabel untuk layout.
- Memakai `transition: all` atau animasi lebar/tinggi.
