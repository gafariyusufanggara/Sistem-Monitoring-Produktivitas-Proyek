# Handoff — F04 Kalender Kerja

CLASS: D (dinaikkan dari C; `classify.mjs --files` melihat 8 file sebagai "modify", tetapi `/calendar` adalah layar baru — file `calendar.html`, `calendar.py`, `calendar.js`, dan `test_calendar.py` semuanya baru. Root proyek bukan repo git, jadi classify penuh tidak bisa jalan; alasan kenaikan dicatat di sini.)
VERIFY: PASS (qa-api PASS 91 tests, 86% line coverage, 6 smoke; qa-gate PASS 0 FAIL; qa-perf PASS LCP 224ms CLS 0 a11y 0 critical; screenshot 320/768/1280/1440 + modal)
VERIFY-MODE: ask
GRAPH: 780 nodes (preflight.mjs --build, VERIFY-MODE: ask)
DELEGATION: tidak ada subagent — primary mengerjakan langsung. Scope satu area fitur (8 file), spec `docs/implementations/04-kalender.md` sudah jelas, tidak ada pertanyaan arsitektur.

## What works

- Halaman `/calendar` dengan grid Januari–Desember untuk tahun berjalan, mengikuti layout prototype (tiga kolom kartu bulan di desktop, satu kolom di ponsel).
- Pemilih tahun 2025–2027; rentang melebar mengikuti tahun berjalan. Tahun di luar rentang dijepit ke batas.
- Setiap kartu bulan: jumlah hari kerja efektif, tujuh kolom Senin–Minggu, penanda `K` untuk Sabtu kerja, `L` untuk Sabtu libur, `N` untuk libur nasional, dan daftar libur nasional di bawah grid.
- Minggu libur permanen dan tidak dapat diubah (sel tanpa tombol).
- Sabtu dapat diubah per tanggal lewat dialog konfirmasi (jadikan libur / jadikan hari kerja). `INACTIVE_SATURDAY` pada hari bukan Sabtu ditolak 400.
- CRUD Libur Nasional: tambah, edit, hapus lewat modal; tanggal Minggu ditolak, tanggal ganda ditolak, nama wajib.
- Saat baseline terkunci: tombol Tambah Hari Libur hilang, sel tanggal tidak dapat diklik, semua POST mengembalikan 409, banner peringatan tampil.
- Fungsi murni `is_working_day` dan `next_working_day` siap dipakai mesin baseline F05.
- Toast konfirmasi simpan/hapus; validasi server tampil inline di modal tanpa kehilangan input lain.
- Konten bacaan halaman dihapus: header hanya judul "Kalender Kerja" dan tombol aksi, tanpa paragraf deskripsi seperti di prototype.

## How to see it

1. `cd app` lalu jalankan `.venv\Scripts\python.exe app.py`
2. Buka `http://127.0.0.1:8000`, login `admin@smp.com` / `adminkso1234`
3. Klik "Kalender Kerja" di grup Perencanaan.

Bukti:

- `node .opencode/scripts/qa-api.mjs --dir app --python app\.venv\Scripts\python.exe` → `qa-api: PASS (91 tests, 86% line coverage, 6 smoke checks)` exit 0.
- `node .opencode/scripts/qa-gate.mjs app\smp\static --url http://127.0.0.1:8000/calendar` → `qa-gate: PASS (0 FAIL, 0 REFLEX, 10 WARN)` exit 0.
- `node .opencode/scripts/qa-perf.mjs --url http://127.0.0.1:8000/calendar` → `PASS LCP 224ms · CLS 0 · a11y 0 crit · console 0 · net 0 · overflow@320 false`.
- `ruff check .` → All checks passed. `mypy smp` → Success: no issues found in 17 source files.
- Screenshot 1280: `C:\Users\ADMINI~1\AppData\Local\Temp\opencode\shots\calendar-final-1280.png`
- Screenshot 768: `...\shots\calendar-768.png` · 1440: `...\shots\calendar-1440.png` · 320: `...\shots\calendar-320.png`
- Modal tambah libur: `...\shots\calendar-holiday-modal.png` · modal mobile 320: `...\shots\calendar-modal-320.png` · konfirmasi Sabtu: `...\shots\calendar-confirm.png` · setelah libur tersimpan: `...\shots\calendar-holiday-saved.png` · setelah hapus: `...\shots\calendar-holiday-deleted.png`

## Not done

- Tidak ada yang terbuka dari sisi F04. Mesin baseline (F05) sudah memakai `next_working_day` lewat `_load_exceptions` di `smp/services/engine.py`.
- `WAIVED G3b 401`: smoke `qa-api` tidak punya baris 401 karena klien fetch mengikuti redirect — `GET /calendar` tanpa sesi mengembalikan 200 berisi halaman login, bukan 401. Otorisasi tetap diuji di pytest (`test_calendar_requires_login`, redirect ke `/login`). Baris 401 butuh klien yang tidak mengikuti redirect.
- Uji `prefers-reduced-motion` tidak dijalankan dengan emulasi media; CSS global sudah punya aturan reduce di `base.css`.
- Hari libur tidak di-seed; layar mulai dari kalender kosong (sama seperti keputusan data uji F03).

## Review fixes (setelah reviewer)

- `toggle_saturday` sekarang menolak tahun di luar `calendar_year_range()` — sebelumnya POST langsung ke `/calendar/saturdays/<tahun jauh>` bisa menyimpan baris yang tidak pernah tampil di UI (data yatim). Uji: `test_toggle_out_of_range_saturday_is_rejected`.
- `test_invalid_year_is_clamped` tidak lagi memakai literal `2027`; memakai `calendar_year_range()[1]` supaya tidak jadi time-bomb saat tahun berganti.
- `test_toggle_sunday_is_rejected` ditambah (Minggu lewat rute Sabtu tetap 400).
- `save_holiday` tidak lagi memanggil `_parse_date(original)` dua kali.
- Toast dan dialog konfirmasi memakai teks prototype lengkap ("… Jadwal dihitung ulang.", "Hari libur 17 Agustus 2026 akan dihapus…"); `CalendarDay.date_text` membawa tanggal Indonesia yang sudah diformat supaya JS tidak mengurai ISO sendiri.
- Diverifikasi lewat browser: tambah libur 17 Agustus (toast + daftar libur muncul), hapus libur (toast + daftar hilang), toggle Sabtu (Januari 27 -> 26 hari kerja), Escape menutup dialog, focus ring 2px indigo pada sel tanggal.

## Risks

- `project_calendar_exceptions` unik per tanggal: Sabtu libur dan Libur Nasional tidak bisa menempati tanggal yang sama; UI menampilkan hari libur sebagai sel holiday sehingga tombol Sabtu tidak muncul di tanggal itu.
- `calendar_months` membangun 12 bulan × ~30 sel per request; untuk satu tahun ini ringan, tapi tidak di-cache.
- `next_working_day` memakai batas 3660 iterasi; kalender ekstrem (semua hari libur) akan melempar `ValueError`, bukan menggantung.

## Next action

Mulai F07 — Laporan dan ringkasan (`docs/implementations/07-laporan.md`); F04/F05/F06 sudah `done` di `docs/IMPLEMENTATION_PLAN.md`.
