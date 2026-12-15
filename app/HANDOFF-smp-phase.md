# HANDOFF — Fase development tanpa kata sandi (`app/.env`)

VERIFY: PASS (qa-api PASS 91 tests, 86% line coverage, 6 smoke; qa-gate PASS 0 FAIL / 10 WARN exit 0; ruff clean; live dev+prod check; screenshot login-development-1280.png)
VERIFY-MODE: ask
CLASS: C
GRAPH: present (graphify-out/ dari preflight; tidak dipakai — perubahan 8 file, satu urusan, dibaca langsung)
DELEGATION: none (tidak perlu; polanya sudah jelas: satu helper fase + satu flag template)

## What works

- `app/.env` dibaca otomatis saat aplikasi start (`smp.config.load_dotenv`), tanpa dependency baru (tanpa python-dotenv).
- `SMP_PHASE=development` → field "Kata Sandi" hilang dari halaman masuk, login cukup email. Muncul pemberitahuan kuning "Mode development: kata sandi tidak diminta".
- `SMP_PHASE=production` (default `.env` yang saya tulis) → perilaku lama: email + kata sandi wajib, salah sandi tetap 401.
- Variabel environment asli menang atas `.env` (bisa override per-run: `$env:SMP_PHASE="development"`).
- `app/.env` sudah masuk `.gitignore`.

## Perubahan

| File | Isi |
|---|---|
| `app/.env` | Baru. `SMP_PHASE=production` (aman secara default) |
| `.gitignore` | Tambah `.env` |
| `app/smp/config.py` | `load_dotenv()`, `is_development()`, dipanggil di `load_settings()` |
| `app/smp/services/auth.py` | `password_required()` = `not is_development()` |
| `app/smp/controllers/web.py` | Sandi hanya disyaratkan/diperiksa bila `password_required()` |
| `app/smp/__init__.py` | Context processor `password_required` untuk template |
| `app/smp/views/auth/login.html` | Field sandi kondisional + notice mode development |
| `app/tests/test_auth.py` | +2 test: dev tanpa sandi, production wajib sandi |

## How to see it

1. Buka `app/.env`, ubah jadi `SMP_PHASE=development`.
2. Jalankan `app.py` (dobel-klik) atau `.venv\Scripts\python.exe app.py`.
3. `/login` menampilkan hanya Email + tombol Masuk. Isi `admin@smp.com`, klik Masuk.
4. Untuk kembali aman: `SMP_PHASE=production` lalu restart aplikasi.

## Evidence

- `node .opencode/scripts/qa-api.mjs --dir app` → `PASS (91 tests, 86% line coverage, 6 smoke checks)` exit 0.
- `node .opencode/scripts/qa-gate.mjs app/smp/static --url http://127.0.0.1:8013/login` → `PASS (0 FAIL, 0 REFLEX, 10 WARN)` exit 0.
- Live dev (port 8013): `password field shown: False`, `dev notice: True`, login tanpa sandi → `200 /`, `/planning` 7 baris.
- Live production (port 8014): `password field shown: True`, tanpa sandi → `400 "Isi surel dan kata sandi"`, dengan sandi → `200 /`.
- Konsol browser: 0 error, 0 warning.

## Not done

- Email tetap wajib diisi di mode development (tidak ada auto-login "klik langsung masuk"). Bisa ditambah bila diminta.
- Tidak ada validasi nilai `SMP_PHASE`; nilai selain `development` diperlakukan sebagai production (default aman).
- Tidak mengubah `seed-admin`, migrasi, atau skema DB.

## Risks

- Saat `SMP_PHASE=development`, siapa pun yang bisa membuka port aplikasi masuk sebagai Admin tanpa sandi. Jangan pakai di jaringan kantor/VPS.
- Nilai di `.env` dibaca sekali saat proses start; mengubah `.env` butuh restart aplikasi.
- File `.env` per mesin (tidak di-commit), jadi fase bisa beda antar komputer.

## Next action

Buka `app/.env`, ubah baris `SMP_PHASE=production` menjadi `SMP_PHASE=development`, lalu restart `app.py` dan masuk dengan `admin@smp.com` tanpa sandi.
