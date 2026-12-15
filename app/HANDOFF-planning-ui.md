# HANDOFF — Rapikan UI/UX Area & Pekerjaan + modal

VERIFY: PASS (qa-api PASS 91 tests / 86% coverage / 6 smoke; qa-gate PASS 0 FAIL 10 WARN exit 0; ruff clean; screenshot 1440/1280/820/390 + 3 modal, konsol 0 error)
VERIFY-MODE: ask
CLASS: C
GRAPH: present (graphify-out/ dari preflight; tidak dipakai — 6 file, satu urusan, dibaca langsung)
DELEGATION: none (pola sudah ada: token + komponen reusable)

## What works

- Kolom tabel item kini punya lebar terkontrol (`colgroup` + `col.c-*`), jadi "5 Jan 2026 – 17 Mar 2026" muat satu baris; sebelumnya tanggal pecah dua baris karena 7 kolom sama rata.
- Angka Bobot / Volume / Kapasitas memakai font mono tabular (sebelumnya bobot & volume pakai font UI sehingga digit tidak sejajar antar baris).
- Modal item kembali ke lebar desainnya (864px). Sebelumnya terpotong jadi 544px oleh `.setup-modal .modal-card{max-width:34rem}`, sehingga panel "Estimasi sebelum simpan" tumpah ke bawah alih-alih di kolom kanan.
- Modal 34rem tidak berubah: Area, Cakupan, dan konfirmasi Hapus tetap ramping.
- Menu kebab (⋮) kembali menempel pada tombolnya. Sebelumnya `position:fixed` tanpa koordinat → menu nyangkut di pojok kanan layar / menutupi kartu lain.
- Tombol "Hapus" di modal konfirmasi memakai warna bahaya (rose), bukan indigo aksi utama.
- Kepala halaman punya satu baris konteks ("Susun cakupan dan item pekerjaan per area fasilitas...") sehingga halaman tidak dimulai tanpa penjelasan; paragraf memakai lebar penuh 68ch, tidak lagi terlipat sempit.
- Tidak ada tombol aksi utama ganda: "+ Tambah Cakupan" tetap satu-satunya tombol indigo di kartu area.

## Perubahan

| File | Isi |
|---|---|
| `app/smp/views/main/planning.html` | Tambah paragraf konteks di header; tambah `<colgroup>` 7 kolom di tabel item |
| `app/smp/static/css/components.css` | Lebar kolom tabel disetel ulang; angka `#scopesListContainer` jadi mono; `.kebab-menu` kembali `position:absolute` di dalam `.kebab-wrap`; `.setup-modal .modal-card:not(.item-modal)` agar item modal tidak terpotong |
| `app/smp/static/css/layout.css` | `.planning-heading{flex:1 1 24rem}` supaya paragraf header tidak menyempit |
| `app/smp/static/css/app.css` | Override `.cat-card .kebab-menu` disesuaikan ke posisi absolute (katalog ikut rapi) |
| `app/smp/static/js/planning.js` | Tombol konfirmasi hapus memakai `.btn-danger` |
| `app/tests/test_auth.py` | Fixture memaksa `SMP_PHASE=production`; sebelumnya `delenv` membuat test membaca `.env` (kini `development`) dan 1 test gagal |

## How to see it

1. Jalankan `app.py`, buka `/planning`.
2. Tabel tiap cakupan: tanggal satu baris, angka rata kolom.
3. Klik ⋮ di baris item → menu muncul menempel tombol.
4. Klik "+ Tambah Item" → modal 864px, pratinjau di kolom kanan.
5. Klik Hapus item → tombol konfirmasi merah.

## Evidence

- `node .opencode/scripts/qa-api.mjs --dir app` → `PASS (91 tests, 86% line coverage, 6 smoke checks)` exit 0.
- `node .opencode/scripts/qa-gate.mjs app/smp/static --url http://127.0.0.1:8021/planning` → `PASS (0 FAIL, 0 REFLEX, 10 WARN)` exit 0.
- `python -m pytest -q` → 91 passed; `ruff check .` → All checks passed.
- `classify.mjs` → `CLASS: C` (4 UI tweak + 2 logic).
- Screenshot: `planning-rapi-1440.png`, `planning-rapi-modal-item.png`, `planning-rapi-modal-item-390.png`, `planning-rapi-modal-area.png`.
- Konsol browser: 0 error, 0 warning.

## Not done

- Tabel masih 7 kolom penuh; di bawah 1100px tetap berubah jadi kartu bertumpuk (perilaku lama, tidak diubah).
- Tidak menyentuh halaman Dashboard/Rencana Progress/Kalender.
- Tidak ada perubahan skema, service, atau controller.

## Risks

- Perubahan `.kebab-menu` global ke `position:absolute` menyentuh halaman Tim & Item Pekerjaan juga; sudah diperiksa dan kebab di kartu katalog tampil benar.
- Template di-cache waitress: perubahan `.html` baru terlihat setelah restart aplikasi.
- Tombol hapus memakai `.btn-danger`; jika ada halaman lain yang memakai `#confirmBtn` dengan label bukan "Hapus", kelas tidak berganti.

## Next action

Restart `app.py`, buka `/planning`, cek tabel tanggal satu baris dan modal item selebar 864px.
