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
  surface-head: "#E2E8F3"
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
Pita kepala `{colors.surface-head}` (slate-indigo lembut, lebih gelap dari latar kerja) dipakai untuk
kepala tabel, kepala cakupan, kepala modal, dan kolom label tetap: permukaan ini harus terbaca
sebagai pita, bukan menyatu dengan latar halaman.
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

Skala teks dikunci oleh token di `app/smp/static/css/tokens.css`:

| Token | Ukuran | Dipakai untuk |
|---|---|---|
| `--fs-2xs` | 11px | metadata padat: satuan di kepala tabel matriks, badge tabel cakupan |
| `--fs-xs` | 12px | label field, catatan sel, sel tabel, teks bantuan |
| `--fs-sm` | 13px | isi tabel cakupan dan label panel |
| `--fs-base` | 14px | isi halaman dan paragraf deskripsi |
| `--fs-subtitle` | 15px | judul sub-kartu (kartu tim/jenis item) |
| `--fs-title` | 16px | judul kartu dan seksi |
| `--fs-lg` | 18px | judul modal |
| `--fs-page` | 24–32px (clamp) | judul halaman |

Bobot hanya 400/500/600/700/800; nilai 650 atau 750 tidak dipakai karena bergantung font sistem dan
membuat hierarki berbeda antar mesin. Judul halaman 700–800 dengan `letter-spacing:-0.03em`, judul kartu
700 dengan `-0.01em`.

Ritme ruang juga bertoken: `--card-pad` 20px (16px di bawah 768px) untuk padding kartu serta kepala dan
alas modal, `--card-gap` 16px antara kepala kartu dan isinya, `--section-gap` 24px (16px di bawah
768px) antar-seksi halaman. Inset di dalam kartu memakai `{spacing}` yang sama; tidak ada padding ganda
(kartu 20px ditambah padding anak 24px).

## Layout

Satu Application Shell: Fixed Left Sidebar selebar 260px plus Sticky Top Bar tinggi 64px.
Sidebar Fase 1 memakai tiga grup. **Ringkasan** berisi Dashboard, Rencana Progress, dan Rencana Kerja.
**Perencanaan** berisi Area & Pekerjaan, Timeline Proyek, Tim & Item Pekerjaan, dan Kalender Kerja.
Keempat halaman memakai urutan yang sama: judul dan penjelasan singkat, status baseline bila relevan,
pilihan konteks dan aksi, lalu data utama. Letakkan aksi di dekat objek yang diubah; hanya satu aksi
utama berwarna indigo dalam konteks yang sedang aktif. Ringkasan angka adalah informasi pendukung,
bukan pengganti daftar, Gantt, atau kalender. Pada layar sempit, kontrol membungkus tanpa mengubah
urutan baca; gulir mendatar, bila diperlukan, dibatasi pada tabel atau Gantt.
**Laporan** berisi Laporan Produktivitas. Tidak ada grup Data Master pada Fase 1.
RBAC tidak menjadi menu Fase 1 karena peran operasional hanya Admin. Pengguna dan hak akses masuk grup
Administrasi terpisah saat Fase 2 memerlukan peran lapangan. Top Bar menampilkan indikator realtime (Total Effort MH,
Bobot `100,00%` Auto, status Baseline Lock) dan tidak pernah tertutup konten. Workspace memakai
grid konten maksimal 1400px, padding `{spacing.lg}` antar kartu. Di 1280px KPI tampil satu baris,
di 768px dua kolom, di 320px satu kolom dengan tabel ditumpuk jadi kartu (sticky header tetap).
Setiap permukaan async wajib punya state kosong, memuat, dan galat (QUALITY_GATE).

## Elevation & Depth

Kedalaman dari dua alat saja: garis `1px {colors.outline-variant}` dan bayangan halus
`shadow-sm` pada kartu. Pemisahan kepala dari isi memakai pita `{colors.surface-head}`, bukan
bayangan kedua; pita itu tidak boleh sama dengan `{colors.surface}` agar kepala tidak menyatu
dengan latar halaman. Tidak ada jendela kaca, tidak ada bayangan bertingkat. Kartu berlapis di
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

**Kontrol grup Perencanaan:** Di desktop, pakai skala yang sama dengan Ringkasan: `.btn` untuk
aksi standar (`--control-h`, 38 px) dan `.btn-sm` untuk aksi ringkas (`--control-h-sm`, 32 px).
Tab, opsi menu, dan badge mengikuti komponen bersama sesuai perannya. Di layar sempit, pertahankan
target sentuh 44 px yang sudah ada. Pakai ikon 16 px untuk Tambah, Edit, Simpan, dan Hapus, tetap bersama label
teks. Tombol Batal tidak perlu ikon. Menu titik tiga memakai pola yang sama untuk Area & Pekerjaan
serta Katalog: buka dari pemicu, navigasi dengan panah, tutup dengan Escape dan kembalikan fokus ke
pemicu. Konfirmasi hapus memakai tombol bahaya dan fokus awal pada Batal. Modal membatasi tinggi
kartu pada viewport; isi bisa digulir tanpa menyembunyikan footer. Gunakan makro
`main/_planning_controls.html` untuk ikon dan aksi modal, serta `planning-menus.js` untuk menu aksi.
Aturan ukuran dan tata letak lintas halaman grup ada di `planning-group.css`; jangan menduplikasi
aturan tersebut per ID modal atau per kartu.

**Area & Pekerjaan:** Mulai dari pemilih area dan ringkasan area aktif. Di bawahnya, satukan judul
Cakupan pekerjaan, pencarian, dan Tambah Cakupan dalam satu baris alat. Tambah Area menjadi aksi
sekunder saat area tersedia, dan menjadi aksi utama saat belum ada area. Gunakan satu permukaan per
cakupan, dengan tabel item langsung di dalamnya dan Tambah Item di kepala cakupan. Pertahankan
urutan kolom, satuan, dan aksi baris saat tabel digulir; jangan menyembunyikan data penting.

**Timeline Proyek:** Satukan pemilih area dan aksi baseline dalam baris alat, dengan Simpan Baseline
sebagai aksi utama bila tersedia. Tampilkan status atau tanggal baseline dekat aksi tersebut. Legenda
menjelaskan Gantt tepat sebelum grid; jadwal saat ini, baseline, dan jalur kritis harus dapat dibedakan
tanpa hanya mengandalkan warna. Letakkan Ketergantungan Item setelah Gantt dan pisahkan penambahan
relasi dari aksi baseline. Gulir mendatar tetap di dalam area Gantt dan pertahankan konteks nama item.

**Ruang kerja katalog (grid kartu):** Halaman Tim & Item Pekerjaan mengutamakan dua tab (Tim / Jenis
Item) dengan `role="tablist"` dan `aria-selected`, lalu pencarian, filter, jumlah hasil, dan satu
aksi tambah sesuai tab aktif. Empat metrik katalog memakai kartu KPI yang sama dengan Ringkasan,
langsung di atas tab dan berjajar dalam satu baris di desktop. Kelompokkan pencarian, filter, dan
aksi tambah dalam satu baris alat. Letakkan jumlah hasil tepat di atas daftar. Tempatkan spesialisasi
dekat nama tim dan satuan dekat angka volume. Kartu menampilkan status, metrik terkait, serta menu kebab
Edit/Hapus dengan `aria-label` berbeda per entitas. Angka memakai mono tabular dan hanya dari data
nyata. Pada layar sempit, kontrol membungkus dan kartu menjadi satu kolom.

**Kalender Kerja:** Tampilkan 12 bulan untuk tahun terpilih, dengan tahun berjalan sebagai default.
Kelompokkan pemilih berlabel Tahun dan legenda dalam satu baris alat. Tambah Hari Libur menjadi aksi
utama bila tersedia. Daftar hari libur tahun terpilih tampil di atas grid, dengan keadaan kosong
bila belum ada. Saat baseline tidak terkunci, setiap baris daftar menyediakan aksi Hapus dengan
konfirmasi. Setiap bulan memakai satu kartu dengan jumlah hari kerja serta tujuh kolom hari.
Daftar libur di bawah kisi tanggal memberi konteks lokal tanpa mengambil alih hierarki kalender.
Grid menyesuaikan jumlah kolom tanpa gulir mendatar. Bedakan hari kerja, Sabtu kerja (K), Sabtu
libur (L), Minggu libur, dan hari libur tercatat (L) dengan teks atau penanda, bukan warna saja.
Sabtu dan hari libur tetap dapat dikelola dari tanggalnya saat baseline tidak terkunci.

**Kontrol pilihan:** Tab katalog, pilihan area, dan pilihan periode atau diagram mengikuti
ukuran label dan tinggi yang sama: label 12 px, tombol dalam grup 32 px, dan tinggi total grup 38 px —
sama dengan `.input` dan `.btn` (`--control-h`). Tombol kecil memakai `--control-h-sm` 32 px. Pilihan aktif memakai latar
indigo lembut, border indigo muda, dan teks indigo gelap. Gunakan `aria-selected` untuk
peran tab dan `aria-pressed` untuk tombol pilihan. Simpan tombol isi indigo untuk aksi utama.
Tombol kebab di kepala kartu memakai tinggi kontrol penuh; kebab di dalam baris tabel boleh 32 px.

**Table:** memakai `<table>` semantik dengan `<thead>`, `<th scope>`, `<caption>`. Checkbox baris
untuk seleksi massal. Baris header sticky dalam wadah `overflow: auto` dengan `tabindex="0"` dan
`role="region"`, label kolom disuntik via `::before` pada layar kecil (kontainer < 600px menjadi
kartu bertumpuk). Tabel per cakupan di Area & Pekerjaan memakai satu kartu per cakupan (jarak
antar-kartu 1rem, header cakupan berlatar `{colors.surface-head}`), header tabel per cakupan tanpa
pita abu, baris rapat 12–13 px, angka rata kanan dengan mono tabular, dan kolom status membaca satuan
(`8 Unit/hari`, `4 Unit/tim`). Tanggal memakai rentang ringkas `5–23 Jan 2026`; angka dan satuan
tidak diulang di dua kolom berbeda.

**Modal dialog:** `<dialog>` native dengan `showModal()`, judul `aria-labelledby`, tombol batal
dengan `autofocus` pada aksi destruktif. Field bobot tidak ada; form item hanya `Qty Target`,
`Terpasang S/D`, `Rencana Produksi`, memilih tim, dengan pratinjau Sisa / Man-Hours / Bobot realtime.
Pratinjau menempel (*sticky*) di kolom kanan saat isi modal digulir, dan menampilkan satu kalimat
petunjuk sebelum data cukup untuk dihitung.

**Produksi tim:** panel produksi harian hanya muncul untuk tim yang dicentang. Tiap baris berisi nama
tim dan jumlah orang di kiri, input angka rata kanan dengan satuan di dalam field (mis. `5 Unit`), dan
kaki panel berisi total kapasitas (`17,5 Unit/hari`). Satuan mengikuti jenis pekerjaan yang dipilih;
saat satu tim dilepas, barisnya hilang dan nilainya tidak dikirim.

**Sidebar dan top bar:** link sidebar `{components.sidebar-link}` dengan status aktif indigo. Sidebar tidak menampilkan identitas pengguna; nav-nya menggulir sendiri bila menu bertambah, sementara kepala sidebar tetap di tempat. Identitas pengguna diringkas menjadi tombol avatar dan peran di ujung kanan top bar; klik tombol itu membuka menu akun berisi avatar, peran, email, dan aksi Keluar. Email hanya tampil di dalam menu, bukan di top bar.

**Notifikasi dan guard:** Peringatan sistem memakai `.notice` dengan satu ikon fungsional di kiri
(`i-alert`, `i-lock`, `i-check`) dan satu blok isi. Notifikasi satu baris cukup berisi paragraf;
notifikasi yang punya rincian memakai `.notice-title` (14 px/700) lalu paragraf 13 px dan daftar 13 px
dengan jarak 4–6 px. Padding mengikuti `--card-pad` supaya ikon duduk sejajar teks kartu di bawahnya,
tanpa bayangan: border 1 px dan latar tint sudah cukup. Guard tidak pernah memblokir simpan; teks
menyebut apa yang harus disesuaikan. Jarak ke blok tetangga minimal `--card-gap` 16 px, tidak boleh
menempel pada kartu di bawahnya.

**Grup tumpang tindih jadwal:** Penugasan yang bentrok dibungkus satu bingkai, bukan bingkai tint yang
memuat kartu kedua. Label "Tumpang tindih" menjadi pita kepala 12 px/600 di dalam bingkai, lalu tiap
penugasan menjadi baris datar tanpa border, radius, atau bayangan sendiri, dipisah garis rambut.
Hover tetap memberi latar indigo lembut.

**Badge dan status:** badge `{components.badge}` untuk label; status selesai (emerald), lintas
spesialisasi (amber), libur (rose). Simbol tidak boleh hanya warna; selalu ada teks atau ikon.

**Kode entitas:** kode sistem (`SC-01`, `AREA-01`, `SUP-01`) tidak pernah tampil telanjang. Gunakan
chip dua segmen: label kecil "Kode" berlatar netral + nilai mono di segmen indigo lembut, dengan
`title` dan `aria-label` yang menyebut jenis entitasnya. Nama entitas tetap menjadi teks utama;
kode adalah rujukan sekunder untuk laporan, bukan pengganti nama. Di tabel, kode boleh menjadi
teks meta di bawah nama, tetap dengan awalan "Kode".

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
