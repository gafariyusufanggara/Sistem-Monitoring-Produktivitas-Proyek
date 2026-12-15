# Sistem Monitoring Produktivitas Proyek (SMP)

Aplikasi lokal untuk memantau produktivitas proyek konstruksi: bobot pekerjaan
dihitung otomatis, jadwal estafet antar tim disusun per hari kerja, dan hasil
rencana bisa diunduh sebagai laporan Excel. Berjalan di komputer sendiri
(Windows), tanpa server daring.

## Fitur

| Halaman | Isi |
|---|---|
| Dashboard | Estimasi selesai, bobot pekerjaan, kebutuhan tim |
| Rencana Progress | Bobot kumulatif terhadap target, output per periode, matriks kurva-S |
| Rencana Kerja | Diagram alur pergerakan tim dan **Linimasa Estafet** (harian/mingguan/bulanan), plus unduh Excel |
| Rencana Area | Peta hierarki Area → Cakupan → item, periode, jumlah item, dan tim |
| Rencana Produktivitas | Kebutuhan tenaga kerja dari baseline: personel aktif, hari kerja terpakai, output rencana |
| Area & Pekerjaan | CRUD area fasilitas, cakupan, dan item pekerjaan |
| Tim & Item Pekerjaan | Katalog tim, kapasitas harian, jenis pekerjaan, satuan |
| Kalender Kerja | Hari kerja per bulan, Sabtu/Minggu libur, dan hari libur nasional |
| Sistem: Backup & Restore | Backup basis data manual, restore saat aplikasi dibuka kembali, info lokasi data dan log |

Perubahan data langsung memicu hitung ulang bobot dan bucket jadwal harian.
Ekspor Excel memakai angka rencana yang tersimpan, jadi sama dengan yang tampil
di layar.

## Menjalankan aplikasi

### Dari EXE (pemakaian harian)

1. Jalankan `SMP.exe`.
2. Folder `_internal/` wajib berada di sebelah `SMP.exe`.
3. Data proyek tersimpan di folder `data/` (basis data SQLite, `secret.key`,
   `app.log`), konfigurasi opsional di `.env`.
4. Browser terbuka otomatis di `http://127.0.0.1:8000`. Bila port terpakai,
   aplikasi memilih port bebas berikutnya.

### Dari source (pengembangan)

Prasyarat: Python 3.11+ dan [`uv`](https://docs.astral.sh/uv/).

```powershell
cd app
uv sync
uv run python app.py
```

Daftar dependensi ada di `app/pyproject.toml` (Flask, SQLAlchemy, Alembic,
openpyxl, waitress). `app.py` menjalankan migrasi, membuka browser, dan memakai
`.venv` di folder yang sama bila dijalankan dengan Python sistem.

Variabel lingkungan yang dibaca: `SMP_HOST` (default `127.0.0.1`), `SMP_PORT`
(default `8000`), `SMP_DATA_DIR` (default `data/` di samping aplikasi),
`DATABASE_URL`, dan `SMP_PHASE` (`development` untuk mode pengembangan).

## Membangun EXE

```powershell
cd app
uv run --extra local pyinstaller SMP.spec --noconfirm --distpath .build --workpath .build/_work
```

Hasil: `.build/SMP/SMP.exe` beserta `_internal/`.

> PyInstaller menghapus folder tujuan sebelum menulis. Bila ingin data dan `.env`
> di `.build/SMP/` tetap aman, bangun ke folder lain lalu salin hanya `SMP.exe`
> dan `_internal/`:
>
> ```powershell
> .venv\Scripts\python.exe -m PyInstaller SMP.spec --noconfirm --distpath _dist --workpath _work
> ```

## Tes

```powershell
cd app
.venv\Scripts\python.exe -m pytest
.venv\Scripts\python.exe -m pytest --cov=smp --cov-report=term
```

Lint dan type check: `ruff check .`, `ruff format --check .`, `mypy smp`.

## Struktur repositori

```
app/                 aplikasi Flask (kode, template, aset, tes, spec PyInstaller)
  smp/               controller, service, model, view
  migrations/        migrasi Alembic
  tests/             tes pytest
  app.py             launcher (migrasi + waitress + buka browser)
docs/                PRD, TRD, APP_FLOW, BACKEND_SCHEMA, DESIGN, STACK
.opencode/           SOP kerja agen: sops, agents, commands, skills, scripts
```

## Data dan keamanan

- `data/`, `.env`, `*.db`, `*.sqlite*`, `secret.key`, `.build/`, `.venv/`, dan
  arsip lokal tidak ikut masuk repositori (lihat `.gitignore`).
- Hanya akun Admin yang dapat masuk; sesi berakhir otomatis setelah 12 jam.
- Aplikasi hanya mendengarkan di `127.0.0.1` (localhost), bukan jaringan luar.

## Dokumentasi

- [PRD](docs/PRD.md) — kebutuhan produk dan keputusan
- [TRD](docs/TRD.md) — arsitektur dan kebutuhan non-fungsional
- [APP_FLOW](docs/APP_FLOW.md) — perjalanan pengguna
- [BACKEND_SCHEMA](docs/BACKEND_SCHEMA.md) — model data dan migrasi
- [DESIGN](docs/DESIGN.md) — design system dan token UI
- [docs/README](docs/README.md) — indeks dokumen (acuan vs arsip)
