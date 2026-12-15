# HANDOFF — Seed data Perencanaan (Area & Pekerjaan) + perbaikan bobot pratinjau

VERIFY: PASS (qa-api PASS 89 tests, 86% line coverage, 6 smoke; qa-gate PASS 0 FAIL / 11 WARN exit 0; ruff clean; CLASS C; screenshot 1280/1440/768/320 + modal)
VERIFY-MODE: ask
CLASS: C
GRAPH: present (graphify-out/, preflight skipped for a 6-file change; queries not needed)
DELEGATION: none spawned (change is 6 files, one concern; exploration done in-session)

## What works

- `/planning` menampilkan 2 area, 4 cakupan, 12 item dengan bobot, kapasitas, tim, periode rencana, dan estafet yang dihitung mesin baseline.
- Tablet `AREA-01` = On Plot - Barat (54,85%), `AREA-02` = Off Plot - Barat (45,18%); 687 bucket harian; Σ bobot tepat 100%.
- Pencarian item menyaring baris (contoh "welding" -> 2 baris), modal item terisi saat edit, pratinjau langsung jalan.
- Bobot pratinjau pada mode edit kini sama dengan baris tersimpan (8,98%), tidak lagi 8,24%.

## Perubahan

| File | Isi |
|---|---|
| `app/smp/services/seed_demo.py` | Data contoh 2 area / 4 cakupan / 12 item lewat layanan katalog + perencanaan |
| `app/smp/controllers/cli.py` | Perintah `flask seed-demo` (menolak jalan bila sudah ada area) |
| `app/smp/views/main/planning.html` | Hidden `item_id` di form item |
| `app/smp/static/js/planning.js` | Kirim `item_id` ke pratinjau saat mode edit |
| `app/tests/test_seed_demo.py` | 2 uji penyemai |
| `app/tests/test_planning.py` | +1 uji regresi pratinjau edit |

Bug yang diperbaiki: `preview_item` punya parameter `item_id` untuk mengecualikan item yang diedit, tetapi form tidak mengirimnya sehingga item terhitung dua kali (8,24% vs 8,98% tersimpan).

## How to see it

1. `cd app` lalu `.venv\Scripts\python.exe -m flask --app smp:create_app seed-demo` (sekali; menolak bila sudah ada area).
2. Jalankan aplikasi: `.venv\Scripts\python.exe app.py` (port default 8000).
3. Login `admin@smp.com` / `adminkso1234`, buka `/planning`.
4. Klik ⋮ pada baris item -> Edit: panel "Estimasi sebelum simpan" menunjukkan bobot yang sama dengan kolom Bobot.

## Not done

- Tidak ada perubahan skema/migrasi; seed memakai layanan yang sudah ada.
- `seed-demo` hanya CLI; tidak ada tombol UI "isi data contoh" (tidak diminta).
- Screenshot `planning-*.png` di root repo masih ada sebagai bukti; hapus bila tidak diperlukan.
- `seed-demo` tidak memeriksa status lock baseline (menolak sendiri bila sudah ada area).

## Risks

- Seed memakai tanggal 2026-01-05/2026-06-01; bila proyek berjalan di luar rentang kalender 2025–2027, ubah `BASE_FIRST_YEAR/BASE_LAST_YEAR` di `calendar.py`.
- Data contoh bukan data proyek nyata; jangan dikunci baseline sebelum diganti data asli.
- Server verifikasi di port 8012 (dan 8011) sudah dimatikan; port 8000 milik Anda tidak disentuh.

## Next action

Login ke `http://127.0.0.1:8000/planning`, ganti satu angka target volume pada satu item, simpan, dan pastikan Σ bobot kembali 100,00%.
