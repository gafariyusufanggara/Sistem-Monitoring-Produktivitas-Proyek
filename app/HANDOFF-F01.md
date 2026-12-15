# Handoff: F01 Fondasi data dan konfigurasi

CLASS: B (diisi manual atas keputusan pemilik; `classify.mjs` tidak bisa jalan karena folder bukan repo git)
VERIFY: PASS (qa-api PASS, 8 tests, 93% line coverage, 3 smoke; ruff 0 galat; tidak ada UI, browser pass tidak berlaku)
GRAPH: 463 nodes (preflight.mjs --build, VERIFY-MODE: ask)
DELEGATION: explained-why-not. Primary mengerjakan sendiri; perubahan satu konsep (fondasi backend), tidak butuh explore/planner.

## What works

- `app.py`: application factory, rute `GET /health` mengembalikan 200 `{"status": "ok"}`.
- `config.py`: `SMP_DATA_DIR`, `SMP_HOST`, `SMP_PORT`, `DATABASE_URL`. Default data di `%LOCALAPPDATA%\SMP`.
- `models.py`: 13 tabel SQLAlchemy 2.0 sesuai `docs/BACKEND_SCHEMA.md` §4 (CHECK, UNIQUE, FK, index).
- `migrations/versions/0001_initial.py`: membuat 13 tabel dan seed `roles.ADMIN`. Tidak seed `project_settings` (lihat Apa yang belum selesai).
- `smp_migrations.py`: backup SQLite sebelum migrasi yang tertunda, rollback dari backup bila migrasi gagal, retensi 3 berkas.
- `logging_setup.py`: `logs/app.log`, rotasi 1 MB, 3 berkas.

## How to see it

```
cd backend
uv run pytest -q                 # 8 passed
uv run ruff check .              # All checks passed
node ../.opencode/scripts/qa-api.mjs --dir . --python .venv\Scripts\python.exe   # PASS, exit 0
```

Jalankan aplikasi: `set SMP_DATA_DIR=C:\temp\smp` lalu `uv run python -c "from app import create_app; create_app()"`, cek `C:\temp\smp\app.db` (13 tabel) dan `logs\app.log`.

## Not done

- Seed `project_settings` belum dibuat. Dokumen menyebut baris itu dibuat aplikasi saat basis data baru, dan nama proyek serta `default_start_date` belum ada di docs. Perlu keputusan pemilik.
- Smoke 401 tidak ada. F01 tidak punya auth; `docs/implementations/01-fondasi.md` meminta N/A dengan alasan di config. Alasan dicatat di sini, bukan di `qa-api.config.json`.
- Smoke 400 memakai `POST /health` (405), bukan 400. Tidak ada rute POST di F01. Gate mencocokkan status persis.
- Gate ruff/mypy belum dijalankan. Hanya ruff. `mypy` belum diuji.
- Uji kegagalan migrasi di tengah (restore dari backup) belum punya tes khusus.

## Risks

- Migrasi dijalankan otomatis saat `create_app()`. Kegagalan ditangani rollback dari backup, tapi jalur rollback belum diuji langsung.
- `CLASS: B` manual, bukan hasil `classify.mjs`. Kalau folder jadi repo git, jalankan ulang classify dan samakan.

## Next action

Putuskan seed `project_settings`: nama proyek dan `default_start_date` diisi siapa, atau ditunda ke F02.
