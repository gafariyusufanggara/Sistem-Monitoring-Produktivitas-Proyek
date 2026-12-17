---
feature: planning-dates-overlap
status: done
depends-on: [area-item, mesin-baseline, timeline-progress-dependencies]
owner: agen (eksekusi); pemilik produk (review)
priority: should
estimate: 1d (perkiraan kasar, belum dikalibrasi)
---
# 12 — Area & Pekerjaan berbasis tanggal + guard tumpang tindih

## 1. Goal
Menghapus nomor urut cakupan sebagai pengatur jadwal. Setiap item dijadwalkan dari tanggal mulainya sendiri dan ketergantungan eksplisit; daftar cakupan, Rencana Area, dashboard, dan Timeline mengikuti tanggal hasil jadwal. Tim yang terjadwal ganda pada hari yang sama ditampilkan sebagai peringatan.

## 2. Scope
- In:
  - Hapus input `Urutan pengerjaan` dan aksi Pindah ke atas/bawah dari `/planning`.
  - Hapus rantai estafet implisit di mesin: `Tgl. Mulai` item = tanggal item (atau default proyek), bukan "setelah item sejenis sebelumnya".
  - Tanggal mulai diisi per tim terpilih. Tanggal mulai internal item mengikuti tanggal tim paling awal; kalender dan ketergantungan menentukan tanggal efektif.
  - Guard tumpang tindih: deteksi tim yang punya bucket di dua item pada tanggal yang sama; tampil sebagai banner peringatan pada `/planning` (tidak memblokir simpan).
  - Urutan tampil cakupan di `/planning`, `/area-plan`, dashboard, dan `/timeline` = tanggal mulai hasil jadwal.
  - Label item memakai kode cakupan (`SC-01`) yang stabil, bukan nomor urut.
- Out: leveling/penugasan otomatis, pemblokiran simpan saat konflik, ekspor MS Project.

## 3. Traceability
- PRD: §4 (istilah), §7.3, §7.4, §7.7, §8.2, §8.3, §9.
- Mesin: `app/smp/services/engine.py` (`_schedule`, `estimate_end_date`, `_plan_sort_key`).
- Layanan: `app/smp/services/planning.py` (`save_scope`, `save_item`, `team_conflicts`, `planning_view`), `timeline.py`, `areaplan.py`, `dashboard.py`, `daily_progress.py`, `workplan.py`.
- Controller/tampilan: `app/smp/controllers/planning.py`, `views/main/planning.html`, `static/js/planning.js`, `views/main/area_plan.html`, `static/js/areaplan.js`, `views/main/dashboard.html`, `static/js/timeline.js`.
- Uji: `app/tests/test_planning.py`, `app/tests/test_engine.py`.

## 4. Keputusan
- **Jadwal murni dari tanggal**: estafet implisit dihapus. Konsekuensi: item sejenis di cakupan berbeda tidak lagi otomatis berurutan; Admin mengatur lewat tanggal atau ketergantungan FS/SS/FF/SF.
- **Tanggal item sebagai batas bawah** untuk item dengan ketergantungan: mulai = `max(aturan pendahulu, tanggal item)`, sehingga tanggal tidak bisa "menarik" item lebih awal dari pendahulunya.
- **Kolom `scopes.sequence_order` dipertahankan** hanya karena unique constraint lama dan kompatibilitas migrasi; nilainya otomatis (max+1) dan tidak dipakai menjadwalkan.
- **Guard tumpang tindih bersifat peringatan**, bukan blokir: tanggal lapangan masih bisa berubah, dan Admin perlu melihat konflik sebelum memutuskan.
- **Deteksi konflik memakai `daily_plan_buckets`**, bukan rentang tanggal kasar, sehingga hari libur/akhir pekan tidak menghasilkan false positive.

## 5. Acceptance / DoD
- [x] Form Cakupan hanya berisi nama; tidak ada nomor urut atau aksi geser.
- [x] Item baru wajib punya tanggal mulai (atau default proyek); item tanpa tanggal ditolak 400.
- [x] Dua item di cakupan berbeda memakai tanggal mulai masing-masing; urutan cakupan tidak menggeser jadwal.
- [x] Cakupan di `/planning` diurutkan menurut tanggal mulai, bukan urutan pembuatan.
- [x] Tim yang dipakai dua item pada hari yang sama memunculkan banner "Tumpang tindih jadwal tim terdeteksi"; simpan tetap berhasil.
- [x] Panel "Produksi Tim per Hari" muncul untuk setiap tim yang dicentang, tersembunyi dan tidak wajib saat tim dilepas; nilainya ikut dikirim ke pratinjau.
- [x] Uji: `pytest -q` 171 lulus; `ruff check smp tests migrations` bersih; `node --check` untuk JS yang berubah bersih.

## 6. Polish UI/UX (lanjutan)
- **Kode tidak ambigu:** kode sistem tampil sebagai chip dua segmen "Kode | SC-01" (planning, Tim, dan Jenis Item), dengan `title` dan teks pembaca layar "Kode cakupan/tim/jenis item". Nama entitas tetap teks utama.
- **Panel produksi tim:** hanya muncul untuk tim yang dicentang; tiap baris memuat nama + jumlah orang, input angka rata kanan dengan satuan di dalam field, dan total kapasitas di kaki panel. Satuan mengikuti jenis pekerjaan.
- **Pratinjau menempel:** kolom "Estimasi sebelum simpan" sticky saat modal digulir dan punya kalimat petunjuk saat data belum lengkap.
- **Label konflik & ketergantungan** memakai nama cakupan, bukan kode telanjang (`Cakupan 1 · Support`).
- **Tabel per cakupan:** setiap cakupan tetap satu kartu, dengan header berlatar, header tabel ringan, baris 55 px, kolom angka rata kanan, `Sisa volume` + catatan target/terpasang, `Kapasitas harian` ber-satuan `/hari` dan `per tim`, serta rentang tanggal ringkas (`5–23 Jan 2026`) lewat filter `tgl_range`.

## 7. Pita kepala (surface-head)
- **Masalah:** kepala cakupan dan sebagian kepala tabel memakai `--surface`, yaitu warna latar halaman, sehingga di dalam kartu putih terbaca sebagai lubang/ruang kosong, bukan kepala.
- **Token baru:** `--surface-head:#E2E8F3` (slate-indigo, lebih gelap dari `--surface`) di `tokens.css`; didokumentasikan di `docs/DESIGN.md` bagian Colors, Elevation, dan Table.
- **Pemakaian:** `.scope-head`, `.area-workspace-top`, `table.grid thead th`, kepala matriks Rencana Progress, kepala/alas modal (`.modal-head.light`, `.modal-foot`), `.cat-surface .rtabs`, kolom label tetap (`.assignment-team`, `.ap-lane-label`), `.tg-head`, dan `.gantt-labels-head`.
- **Detail:** tab area non-aktif di atas pita kembali putih; chip kode di kepala cakupan memakai garis `--outline` agar tidak melebur; `tbody th` tetap transparan supaya kolom label baris tidak ikut berwarna; garis pemisah kepala memakai `--outline`.
- **Timeline:** tinggi baris gantt dinaikkan (item 34 → 42 px, grup 32 → 40 px) karena label nama + meta sebelumnya terpotong.
- **Uji:** `pytest -q` 171 lulus; `ruff check` bersih; `node --check timeline.js` bersih; cek visual 1440 px dan 390 px pada Area & Pekerjaan, Tim & Item, Rencana Area, Rencana Kerja, Rencana Progress, Progres Harian, Timeline.

## 8. Normalisasi spacing dan tipografi

Sebelumnya ukuran teks dan padding ditulis ad-hoc per komponen (judul 34 px di timeline, 32 px di halaman lain; kartu 24/20/16 px; tabel 11/12/13 px; heading tanpa style memakai default browser 17–21 px). Sekarang semuanya mengacu ke satu skala.

- **Token tipografi** di `tokens.css`: `--fs-2xs` 11px, `--fs-xs` 12px, `--fs-sm` 13px, `--fs-base` 14px, `--fs-subtitle` 15px, `--fs-title` 16px, `--fs-lg` 18px, `--fs-page` clamp(1.5rem, 1.15rem + 1vw, 2rem).
- **Skala heading** di `base.css`: `h1` `--fs-page`/800/-0.03em, `h2` `--fs-title`/700, `h3` `--fs-subtitle`/700, `h4` `--fs-base`/700. Sebelumnya `h1`–`h4` tak ter-style sehingga hanya mengandalkan default browser.
- **Token ruang**: `--card-pad` 20px (16px ≤768px) untuk padding kartu, kepala/alas modal, dan inset kepala-kartu; `--card-gap` 16px antara kepala kartu dan isinya lewat `.card-head{margin-bottom}`; `--section-gap` 24px (16px ≤768px) untuk `gap` `.view`.
- **Bobot font** hanya 400/500/600/700/800; semua `650` dan `750` dihapus karena bergantung font sistem dan membuat hierarki beda antar mesin.
- **Kepala halaman seragam**: judul 32px/800 di semua halaman (`.tg-header` timeline ikut), deskripsi 14px/1.5 maksimum 68ch, tanpa padding vertikal ad-hoc.
- **Kartu**: tabel 12px (tabel cakupan 13px), `#teamAssignTable`/`#manpowerTable` 12px, `.card-title` 16px/700/-0.01em, `.card-sub` 12px/1.45.
- **Form Progres Harian**: field memakai `gap` baris 2rem dengan `.field-help`/`.field-error` `position:absolute` supaya pesan error tidak menggeser field sebelahnya saat muncul.
- **Katalog**: inset `.cat-surface-head`, `.cat-toolbar`, `.catalog-grid` memakai `var(--card-pad)` (mobile ikut 16px), bukan `0.875rem` tetap.
- **Uji:** `pytest -q` 171 lulus; `ruff check smp tests migrations` bersih; `node --check` 12 berkas JS bersih; pengukuran 1440px dan 390px di 11 halaman: judul 32px/800, kartu 20px (16px mobile), tabel 12–13px, `gap` halaman 24px (16px mobile), tanpa overflow horizontal.

## 9. Notifikasi, guard, dan perataan kontrol

Keluhan berikutnya: kartu peringatan tumpang tindih terasa menempel dan isinya tidak rapi, beberapa tombol tidak sejajar, dan ada kartu di dalam kartu.

- **Komponen notice/guard.** `.notice` sekarang grid dua kolom (ikon 18 px + isi), padding `0.875rem var(--card-pad)` sehingga ikon sejajar teks kartu di bawahnya, tanpa bayangan. Varian isi: satu paragraf, atau `.notice-title` 14/700 + paragraf 13 px + `ul` 13 px (`gap` 4 px, `margin-top` 6 px). Ikon baru `#i-alert` dan `#i-info` di sprite `base.html`; semua notice (Area & Pekerjaan, Rencana Kerja, kunci baseline di Tim & Item dan Kalender, Sistem, Login, Setup) memakai markup yang sama.
- **Ritme kartu peringatan.** `.planning-scopes` sebelumnya `gap:0` sehingga notice menempel tepat di atas kartu cakupan. Sekarang jarak antar blok memakai `--card-gap` 16 px di atas dan bawah notice; terukur `guidance → notice = 16`, `notice → kartu = 16`.
- **Satu tinggi kontrol.** Token baru `--control-h` 38 px, `--control-h-sm` 32 px. `.input`, `.btn`, kebab kepala kartu memakai 38 px; `.btn-sm` 32 px; grup tab/segmented 32 px dalam bingkai 38 px. Override khusus dashboard (44 px) dihapus, dan input pencarian/select yang tadinya 36 px kini 38 px.
- **Kepala halaman rata atas.** `.view > header` memakai `align-items:start` (sebelumnya `end`), jadi tombol aksi sejajar baris judul, bukan menggantung di bawah deskripsi. `.scope-list-head` juga `start` supaya judul "Cakupan pekerjaan" sejajar label pencarian.
- **Kartu di dalam kartu dihapus.** `.cat-surface` tidak lagi berupa kartu; tab Tim/Jenis Item dan baris alat duduk di latar halaman, kartu entitas menjadi satu-satunya lapisan. `.assignment-conflict` berubah dari bingkai tint berisi kartu menjadi satu bingkai dengan pita label dan baris penugasan datar yang dipisah garis rambut.
- **Kartu metrik rata.** Semua kartu `.kpi/.progress-stat/.report-metric/.tl-stat/.ap-stat` memakai flex kolom dengan keterangan menempel di bawah (`margin-top:auto`), jadi baris keterangan sejajar walau nilainya dua baris. Nilai rentang tanggal di Timeline memakai varian `.is-compact` 16 px agar tidak pecah dua baris.
- **Legenda dan meta.** Titik dekoratif pada meter dashboard diganti swatch 12×6 px; legenda Gantt memakai bentuk yang sama dengan batangnya. Semua string meta bergaris tengah (`·`) diganti kalimat/koma: "Tugas utama: Piling Work", "3 minggu, 1 bulan", "Cakupan 1 (Support)". Legenda kalender hanya menyebut penanda yang ada (K, N).
- **Mobile (≤640 px).** Kepala cakupan menaruh aksi di baris sendiri; chip kode menyembunyikan label "Kode" agar tidak terpotong; tabel cakupan menjadi kartu dengan semua label dan nilai rata kiri. Kepala kartu (`.card-head`) turun menjadi satu kolom di ≤860 px supaya judul tidak terjepit oleh toolbar.
- **Uji:** `pytest -q` 171 lulus (tiga assertion teks diperbarui mengikuti copy baru); `ruff check smp tests migrations` bersih; `node --check` 12 berkas JS bersih; cek visual 1440 px dan 502 px pada 11 halaman, tanpa overflow horizontal.
