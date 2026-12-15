# Handoff — F03 Tim & Item Pekerjaan

CLASS: D
VERIFY: PASS
GRAPH: 705 nodes
DELEGATION: none — primary implemented F03 directly (spec already fixed in docs/implementations/03-katalog.md; scope was 8 files in one feature area, no architecture question).

## What works

- Halaman `/catalog` (Tim & Item Pekerjaan) tampil di shell baru: sidebar, top bar berisi nama proyek + judul halaman.
- Strip 4 KPI: tim aktif (+personel), tim nonaktif, jenis item (+dipakai), tim teralokasi (+persen).
- Segmented tab "Tim pelaksana" / "Jenis item pekerjaan" (tanpa reload, `aria-pressed`).
- Grid kartu tim: avatar inisial, nama, kode, badge Aktif/Nonaktif, personel, jumlah alokasi, tag tugas utama / "Belum dialokasikan".
- Grid kartu jenis item: kode sistem `WT-01`, `WT-02`, badge satuan, volume target, pemakaian, tag "Dipakai di rencana" / "Belum dipakai".
- CRUD tim: tambah, edit, hapus lewat kebab menu + modal. Kode tim unik case-insensitive, jumlah personel >= 1.
- CRUD jenis item: tambah, edit, hapus. Nama unik case-insensitive, satuan wajib, kode dibuat sistem berurutan.
- Hapus tim yang masih dialokasikan ditolak; kebab menampilkan catatan "Lepaskan alokasi sebelum menghapus." tanpa tombol hapus.
- Hapus jenis item yang dipakai tim/item ditolak; kebab menampilkan catatan "Jenis item masih dipakai."
- Validasi server mengembalikan 400 dengan pesan inline di modal (input lain dipertahankan).
- Baseline terkunci: banner peringatan, tombol tambah hilang, kartu menampilkan "Hanya baca", POST mengembalikan 409 dan data tidak berubah.
- Pencarian tim (nama/kode/tugas utama) + filter status, pencarian jenis item (nama/satuan), counter "N dari M".
- Toast konfirmasi simpan/hapus, auto-dismiss 4 detik.
- `[hidden]` dipaksa `display:none` di `app.css` supaya filter dan panel tab benar-benar tersembunyi.

## How to see it

1. `cd app` lalu jalankan `.venv\Scripts\python.exe app.py` (atau dobel-klik `app\app.py`).
2. Buka `http://127.0.0.1:8000`, login `admin@smp.com` / `adminkso1234`.
3. Klik "Tim & Item Pekerjaan" di grup Perencanaan.

Bukti:

- `node .opencode/scripts/qa-api.mjs --dir app` → `qa-api: PASS  (39 tests, 87% line coverage, 4 smoke checks)` exit 0.
- `node .opencode/scripts/qa-gate.mjs app\smp\static --url http://127.0.0.1:8000/catalog` → `qa-gate: PASS  (0 FAIL, 0 REFLEX, 11 WARN)` exit 0.
- `ruff check .` → All checks passed. `mypy smp` → Success: no issues found in 15 source files.
- Screenshot 1280: `C:\Users\Administrator\AppData\Local\Temp\opencode\shots\catalog-final-1280.png`
- Screenshot 768: `...\shots\catalog-768.png` · 1440: `...\shots\catalog-1440.png` · 375: `...\shots\catalog-375b.png` · 320: `...\shots\catalog-320.png`
- Modal + validasi inline: `...\shots\catalog-validation.png` · state terkunci: `...\shots\catalog-locked-1280b.png` · kebab menu: `...\shots\catalog-kebab2.png` · edit tersimpan (personel 6 → 7): `...\shots\catalog-edit-saved.png` · hapus + toast: `...\shots\catalog-after-delete2.png`

## Not done

- Layar Kalender Kerja, Area & Pekerjaan, dan semua halaman Ringkasan belum dibangun; menu sidebar-nya masih nonaktif "Belum tersedia".
- Smoke `qa-api` belum menguji 401 tanpa session (fetch mengikuti redirect, jadi 302 tidak terbaca). Sudah dicatat sejak F02.
- Belum ada uji keyboard penuh (Tab/Enter/Escape pada kebab dan dialog) dan uji `prefers-reduced-motion` untuk halaman ini.
- Data uji (1 tim, 2 jenis item) sudah dihapus dari DB dev supaya halaman mulai dari state kosong.

## Risks

- `toast` di `catalog.html` dirender dari flash + variabel `toast`; kalau nanti ada halaman lain yang butuh toast, pola ini perlu dipindah ke partial bersama.
- Kebab menu memakai posisi absolut terhadap kartu; kalau kartu dipindah ke layout lain, offset `bottom: 100%` perlu dicek ulang.
- `catalog_json` mengirim seluruh tim/jenis item ke klien; untuk proyek dengan ratusan entri perlu pagination atau filter server-side.
- Baseline lock diuji lewat service dan satu rute; rute ubah/hapus lain memakai `_require_unlocked` yang sama tetapi belum diuji satu per satu.

## Next action

Pilih halaman berikutnya untuk dibangun/dirapikan: **Kalender Kerja** (`/calendar`, F04) atau **Area & Pekerjaan** (`/planning`, F06).
