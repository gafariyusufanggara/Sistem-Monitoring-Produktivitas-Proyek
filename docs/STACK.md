# STACK — Sistem Monitoring Produktivitas Proyek (SMP)

> Opsi A (Flat / Server-Rendered). Dipilih pemilik produk via riset 28-11-2026.
> `docs/STACK.md` adalah otoritas; `.opencode/STACK.md` = ringkasan untuk agen.

## Stack

- **Backend:** Flask 3.x + Jinja2 (server-rendered, bukan Vite SPA)
- **Bahasa:** Python 3.11+ (venv), package manager `uv` (`pyproject.toml`, bila `uv` tidak ada → `pip`)
- **DB:** SQLite (`DATABASE_URL=sqlite:///data/<nama-proyek>.db`; `data/smp.db` hanya sebelum setup), SQLAlchemy 2.0 ORM (Declarative) + Alembic untuk migrasi. Kuantitas disimpan sebagai `INTEGER` berskala 10^-3 + Python `Decimal` (SQLite menyimpan `Numeric` sebagai float; `docs/BACKEND_SCHEMA.md` §2). WAL mode ON untuk Fase 1.
- **Auth:** session cookie + `werkzeug.security` (`generate_password_hash` / `check_password_hash`); decorator `@login_required` + RBAC-ready (`roles`, `permissions`, `role_permissions`). Akun Admin pertama dibuat lewat halaman setup awal (CLI `flask seed-admin` untuk dev); manajemen pengguna = Fase 2. Form POST dilindungi token CSRF.
- **CSS/JS:** vanilla CSS + CSS custom properties (`prototype/css/tokens.css`, 67 token) dan JS vanilla per halaman. **Tanpa Tailwind, tanpa Node build step** — sesuai keputusan render Jinja + form POST (PRD §13).
- **Chart:** Plotly.js (bundle lokal `static/js/plotly.min.js`) untuk Kurva-S + histogram manpower. Alur tim / estafet / Gantt / jalur area = SVG dari JavaScript vanilla (port `prototype/js/render.js`). Mermaid tidak dipakai Fase 1. Jangan CDN (offline kantor).

## Struktur (1 folder, 1 proses, 1 port)

```
app/
  app.py              # Entry point: `python app.py` / dobel-klik → migrasi, waitress, buka browser
  smp/                # Paket aplikasi (MVC)
    __init__.py       # Application factory `create_app()`
    config.py         # Settings: SMP_DATA_DIR, SMP_HOST, SMP_PORT, DATABASE_URL
    database.py       # Engine SQLite (WAL, FK ON), backup/restore/prune
    logging_setup.py  # Log rotasi logs/app.log (1 MB × 3)
    models/           # MODEL — SQLAlchemy 2.0, 13 tabel PRD §10
      entities.py
    views/            # VIEW — template Jinja
      base.html
      auth/           # setup.html, login.html
      main/           # home.html (shell Dashboard)
    controllers/      # CONTROLLER — Blueprint Flask
      web.py          # /setup, /login, /logout, /
      cli.py          # flask seed-admin (dev/CLI)
    services/         # Logika domain & infrastruktur
      auth.py         # Sesi, CSRF, first-run gate, create_first_admin
      migrations.py   # Alembic: backup pra-migrasi + restore saat gagal
      project_db.py   # Rename basis data ke slug nama proyek setelah setup
    static/           # CSS/JS dari prototype/css + assets
      css/            # tokens, base, components, layout (salinan prototype) + app.css
      js/
      assets/
  data/               # Runtime lokal (git-ignored): <nama-proyek>.db, database.json,
                      # secret.key, logs/, backups/
  migrations/         # Alembic (env.py, versions/0001_initial.py)
  tests/              # pytest (foundation + auth + project_db)
  qa-api.config.json  # framework python, pytest + smoke 200/400/404
  pyproject.toml      # flask, sqlalchemy, alembic, waitress; dev: pytest, ruff, mypy
  alembic.ini
```
- **Pola:** MVC — `models/` (data), `views/` (Jinja), `controllers/` (rute HTTP), `services/` (logika non-HTTP). Template dan static di-resolve Flask dari dalam paket `smp/`.

- **Run:** `python app.py` di dev (buka `app/`, klik dua kali `app.py` atau jalankan dari terminal) → `waitress` di `127.0.0.1` + browser terbuka otomatis. **Fase 1 — aplikasi lokal Windows:** `SMP.exe` hasil PyInstaller dari `app.py`. **Fase 2 — deploy web:** `waitress-serve` (Windows) / `gunicorn` (Linux). Template + static diserve Flask sendiri — **1 proses, 1 port**.
- **Export:** `openpyxl` (Excel) + modul `csv` standar (matriks) + SVG dari chart.

## Mode lokal Windows — Fase 1 (PRD §13 keputusan 10)

- **Bentuk:** satu folder aplikasi hasil **PyInstaller `onedir`** (Python + Flask + dependensi dibundel), server **`waitress`** dengan bind `127.0.0.1`. Dobel-klik `SMP.exe` → browser default terbuka. Tanpa instalasi, tanpa internet, tanpa Python di komputer pengguna.
- **Kode sama untuk lokal dan web.** Perbedaan hanya konfigurasi (`SMP_DATA_DIR`, `SMP_HOST`, `SMP_PORT`); Fase 2 menambah server web (`DATABASE_URL` untuk PostgreSQL).
- **Data di dalam folder aplikasi:** basis data, secret key, backup, dan log disimpan di `app/data/` saat dev (atau `data/` di samping `SMP.exe` pada build). Nama berkas basis data mengikuti nama proyek yang diisi saat setup (contoh `gedung-kantor-utama.db`); `data/database.json` mencatat berkas aktif. `SMP_DATA_DIR` memindahkan seluruh folder data bila perlu. **Risiko:** mengganti folder aplikasi ikut menghapus data — salin `data/` lebih dulu (PRD AC14).
- **Pembaruan:** ganti folder aplikasi; folder data tidak disentuh. **Backup:** tombol Salin Backup di Dashboard (PRD AC14) atau salin folder data (DB + secret key).
- **Setup awal:** belum ada pengguna → aplikasi membuka halaman setup untuk membuat akun Admin (pengganti `flask seed-admin` yang butuh terminal). `cli.py` tetap tersedia untuk dev.
- **Resource:** `templates/` dan `static/` dibundel dan di-resolve lewat fungsi `resource_path()` (`sys._MEIPASS` saat frozen, path biasa saat dev).
- **Port:** bila port default sibuk, cari port bebas otomatis sebelum membuka browser.
- **Risiko:** antivirus/SmartScreen dapat menandai exe PyInstaller → pakai `onedir` (bukan `onefile`); tanda tangan kode bila tersedia. Ukuran ±30–50 MB.
- **Build:** `pyinstaller SMP.spec`; dependensi `pyinstaller` + `waitress` di grup `[project.optional-dependencies] local`. Isi `.spec` dan langkah build ditulis di dokumen desain development.

## Verifikasi (SOP `stacks/python.md`)

| G1 Lint | G2 Typecheck | G3 Test | G4 Build |
|---|---|---|---|
| `rtk ruff check` | `rtk mypy .` | `rtk pytest` | `rtk python -m build` |

- Backend gate: `node .opencode/scripts/qa-api.mjs --dir app` (pytest + smoke + secret scan). Config starter ada di `stacks/_backend.md`.
- Frontend (G5): `playwright-cli` screenshot 320/768/1280/1440 (class D).

## Keputusan PRD §13 (selesai)

1. **Stack:** ✅ Opsi A Flask+SQLite+Jinja (selesai)
2. **Render:** ✅ Jinja server-rendered, form POST + redirect, JS vanilla per halaman, tanpa build step (audit 2026-12-03)
3. **Library diagram:** Plotly.js (Kurva-S/histogram, bundle lokal) + port SVG/JS prototipe untuk alur tim/Gantt/jalur area; tanpa Mermaid, tanpa CDN (keputusan pemilik 2026-12-03; rincian `docs/TRD.md`)
4. **Pembulatan:** nilai simpan bulat/`Decimal`; tampilan bobot 2 desimal % format Indonesia (`58,62%`) — kunci di `engine.py`
5. **Kalender:** Sabtu default kerja, libur per tanggal `INACTIVE_SATURDAY` (ikut prototipe)
6. **Baseline Lock:** global (`project_settings.is_baseline_locked`, ikut prototipe)
7. **Effort:** setiap tim 8 MH/hari kerja di semua jenis item; `E = Jumlah Tim × Durasi × 8`; **MH internal, tidak tampil di UI**; bobot = pangsa tim-hari
8. **Auth Fase 1:** login + akun Admin dari setup awal (`flask seed-admin` untuk dev); manajemen pengguna → Fase 2
9. **Prototipe:** `prototype/` selesai dan dibekukan = acuan tampilan & interaksi, bukan kode produksi. Delta D1–D15 ada di PRD §13
10. **Deployment:** Fase 1 = aplikasi lokal Windows 1 pengguna (PyInstaller `onedir` + `waitress`, data di luar bundle, setup awal); deploy web + peran pengguna = Fase 2, kode sama
11. **Salin Backup:** tombol di Dashboard menyalin basis data ke folder `backups` (keputusan pemilik produk 2026-12-03)

## Batasan & migrasi

- SQLite = 1 writer. Aman untuk Fase 1 Admin-only. Fase 2 multi-user lapangan → ganti `DATABASE_URL` ke PostgreSQL (SQLAlchemy sudah siap).
- Jangan CDN untuk Mermaid/Plotly (internet kantor tidak terjamin). Bundle di `static/js/`.
- NFR (ukuran data, browser target, session timeout, kebijakan password, backup, logging) dan detail build aplikasi lokal (spec, port, pembaruan) diusulkan di `docs/TRD.md` §4 dan §11 (belum disetujui) — lihat PRD §13 "Masih terbuka".
