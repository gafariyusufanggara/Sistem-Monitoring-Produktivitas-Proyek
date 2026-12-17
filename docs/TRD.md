# TRD — Sistem Monitoring Produktivitas Proyek (SMP), Fase 1

## 0. Header

| Field | Value |
| --- | --- |
| Status | draft — usulan agen, menunggu review pemilik produk |
| Owner | Pemilik produk |
| Reviewers | Pemilik produk; subagent `reviewer` |
| Last updated | 2026-12-03 |
| Version | v0.1 |
| Related | [PRD.md](PRD.md), [STACK.md](STACK.md), [BACKEND_SCHEMA.md](BACKEND_SCHEMA.md) |

**Change log**

| Version | Date | Author | Change |
| --- | --- | --- | --- |
| v0.1 | 2026-12-03 | agen | Draft awal (TRD + skema) |

**Cara membaca label.** *(keputusan pemilik)* = sudah diputuskan pemilik produk (PRD §13). *(usulan agen)* = belum disetujui; tolak atau ubah saat review.

## 1. Overview

Satu aplikasi Flask monolitik yang di-render di server (Jinja), satu proses, satu port. Semua aturan bisnis ada di satu modul Python murni (`smp/services/engine.py`) yang menghitung ulang seluruh baseline setiap kali data berubah dan menulis hasilnya ke tabel hasil di basis data. Halaman hanya membaca hasil itu; JavaScript vanilla per halaman mengurus interaksi form, pratinjau, dan diagram. Fase 1 dibagikan sebagai **aplikasi lokal Windows untuk 1 pengguna** (PyInstaller `onedir` + `waitress`); kode yang sama menjadi aplikasi web multi-pengguna di Fase 2 lewat konfigurasi.

TRD ini memiliki **bagaimana sistem dibangun**. TRD **tidak** memuat: tipe kolom dan relasi ([BACKEND_SCHEMA.md](BACKEND_SCHEMA.md)), perjalanan pengguna ([APP_FLOW.md](APP_FLOW.md)), urutan kerja (`IMPLEMENTATION_PLAN.md`, belum ditulis), sistem visual ([DESIGN.md](DESIGN.md)), dan pilihan stack ([STACK.md](STACK.md)).

## 2. Technical scope

- **In scope:** aplikasi Flask (setup awal, login, 8 modul, mesin baseline, laporan, ekspor), konfigurasi, pencatatan log, `app.py`, `cli.py`, PyInstaller spec, uji otomatis.
- **Out of scope:** struktur tabel (BACKEND_SCHEMA), alur layar (APP_FLOW), urutan dan tugas kerja (IMPLEMENTATION_PLAN), tampilan dan token (DESIGN.md), pilihan library stack (STACK.md), seluruh fitur Fase 2 (PRD §3 Out-of-scope).
- **Batasan warisan dari PRD:** Windows; 1 pengguna; tanpa internet dan tanpa CDN (PRD §13 no. 10); Man-Hours tidak ditampilkan (PRD §13 no. 9); setiap perubahan pada prototipe harus mengikuti delta D1–D15 (PRD §13).

## 3. Functional requirements

| ID | Requirement | Traces to | Priority | Acceptance |
| --- | --- | --- | --- | --- |
| FR1 | Setup awal: saat tabel `users` kosong, semua permintaan dialihkan ke `/setup`; form membuat satu pengguna berperan `ADMIN`; setelah ada pengguna, `/setup` tidak tersedia | PRD §3, AC12 | Must | `users` kosong -> `/setup` 200; setelah dibuat -> `/setup` 404 dan login berhasil |
| FR2 | Login/logout: session cookie; semua rute kecuali `/login`, `/setup`, dan berkas statis dilindungi `@login_required`; logout lewat POST | PRD §11, AC12 | Must | tanpa session -> 302 ke `/login`; setelah login -> 200 |
| FR3 | Otorisasi terpusat di satu decorator peran; Fase 1 hanya `ADMIN` diizinkan | PRD §5.2, T6 | Must | pengguna berperan selain `ADMIN` ditolak |
| FR4 | CRUD Tim dan Jenis Item dengan validasi PRD §7.1 | PRD §7.1, AC10 | Must | Kode Tim ganda ditolak dengan pesan; Jumlah Orang < 1 ditolak |
| FR5 | Kalender: Senin–Sabtu kerja; Minggu libur permanen; pengecualian per tanggal tanpa pengulangan tahunan; rentang tahun 2025–2027 yang melebar mengikuti tahun berjalan (prototipe) | PRD §7.2, AC6 | Must | Minggu tidak dapat diubah; `INACTIVE_SATURDAY` di hari bukan-Sabtu ditolak |
| FR6 | CRUD Area, Cakupan, Item. Nomor urut unik per area dan selalu rapat 1..n setelah geser/hapus. Validasi item: `Qty Target > 0`, `0 <= Terpasang S/D <= Qty Target`, `Rencana Produksi > 0`, `Sisa Qty > 0` wajib minimal 1 tim aktif | PRD §7.3–7.4, D10 | Must | pelanggaran -> 4xx dengan pesan di form; nomor urut tetap 1..n |
| FR7 | Baseline lock global: saat terkunci, semua permintaan yang mengubah data ditolak kecuali buka kunci dan logout; pembacaan tetap jalan | PRD §8.3, AC7 | Must | POST saat terkunci -> 409 dan data tidak berubah |
| FR8 | Mesin baseline: satu fungsi hitung ulang deterministik seluruh proyek yang menerapkan PRD §8 (sisa, durasi, tanggal, estafet, bucket harian, effort, bobot); sisa hari terakhir dibagi merata ke semua tim, sisa pembagian ke tim urutan lebih awal | PRD §8, AC1–AC5, AC7 | Must | vektor uji AC1–AC5 lulus |
| FR9 | Setiap mutasi data dan hitung ulang berjalan dalam satu transaksi basis data; hasil hitung ulang mengganti seluruh isi tabel hasil | STACK.md (`smp/services/engine.py`) | Must | kegagalan di tengah -> data dan hasil tidak berubah |
| FR10 | Presisi: kuantitas dan effort adalah bilangan bulat (kuantitas berskala, effort = 8 × N × hari); bobot diturunkan dari effort, bukan dari penjumlahan bobot tersimpan; pembulatan hanya saat tampil | PRD §13 no. 3, D14, AC1 | Must | Σ bobot item = 100,00%; contoh PRD §8.1 -> 58,62% / 41,38% |
| FR11 | Pratinjau item memakai fungsi mesin yang sama lewat satu endpoint; tidak ada rumus bobot di JavaScript | PRD §7.4, D12 | Must | hasil pratinjau = hasil mesin setelah item disimpan |
| FR12 | Halaman ringkasan (Dashboard, Rencana Progress, Rencana Kerja, Rencana Area, Rencana Produktivitas) membaca tabel hasil; tanpa hitung ulang saat GET | PRD §6, §9, AC8 | Must | filter area/tim/granularitas tidak mengubah data tersimpan |
| FR13 | Diagram: alur tim, Gantt, dan jalur area = SVG dari JavaScript vanilla (port prototipe); Kurva-S dan histogram = Plotly.js berkas lokal | PRD §9, AC8, AC11 | Must | halaman berjalan tanpa jaringan; 0 error konsol |
| FR14 | Deteksi idle time (hanya tim aktif) dan tumpang tindih jadwal tim dari data hasil tersimpan | PRD §9.2 | Must | vektor uji: celah hari kerja dan overlap terdeteksi |
| FR15 | Ekspor matriks ke CSV dan Excel, diagram ke SVG, dari baseline yang sama dengan tampilan | PRD §9.4, AC9 | Must | berkas terbuka kembali; isinya sama dengan tampilan |
| FR16 | Man-Hours tidak tampil: template dan JavaScript UI tidak memuat label MH atau effort | PRD §8.1, §13 no. 9 | Must | 0 label MH di `templates/` dan `static/js/` (di luar bundle Plotly) |
| FR17 | Aplikasi lokal: `app.py` menjalankan `waitress` di `127.0.0.1` pada port bebas, membuka browser; data dan kunci disimpan di folder `data/` di dalam folder aplikasi, nama berkas basis data mengikuti nama proyek | PRD §3, AC13 | Must | AC13 |
| FR18 | Migrasi skema berjalan otomatis saat aplikasi mulai; basis data disalin ke folder backup sebelum migrasi | PRD §3 (pembaruan) | Must | aplikasi lama + basis data hasil versi baru -> data utuh |
| FR19 | Umpan balik UI: toast untuk aksi CRUD dan lock; state kosong / memuat / galat untuk setiap permukaan async; galat validasi server tampil di form | PRD §11, AC11 | Must | AC11 |
| FR20 | Konfigurasi lewat environment (`SMP_DATA_DIR`, `SMP_HOST`, `SMP_PORT`, `DATABASE_URL`) dengan default mode lokal | PRD §13 no. 10 | Must | kode sama berjalan di dev dan di exe tanpa perubahan |
| FR21 | Backup manual: halaman Sistem → Backup & Restore menyalin basis data ke `backups/manual-<tanggal-jam>.db` (retensi 10) memakai SQLite backup API sehingga konsisten walau aplikasi berjalan; tanpa mengubah data | PRD §3, AC14 | Must | berkas salinan dibuat dan dapat dibuka sebagai basis data |
| FR22 | Restore tertunda: berkas backup divalidasi (integritas, tabel inti, revisi skema ≤ head), ditandai *pending*, lalu diterapkan saat aplikasi start berikutnya sebelum migrasi dan sebelum engine dibuat; backup `pre-restore-*` (retensi 3) dibuat dan diverifikasi lebih dulu. Kegagalan mempertahankan data lama dan tidak menggagalkan start | PRD §3, AC14, §13 no. 11 | Must | restore valid mengganti data hanya setelah restart; berkas rusak, skema lebih baru, atau berkas yang bukan buatan aplikasi ditolak tanpa mengubah data |

## 4. Non-functional requirements

Seluruh target di bawah ini disetujui pemilik produk pada 2026-12-03. Label **Usulan TRD** menandai angka yang berasal dari TRD (bukan dari PRD).

| Area | Requirement | Target | Sumber |
| --- | --- | --- | --- |
| Performance | Waktu respons GET halaman (p95) pada data kapasitas maksimum | < 300 ms | Usulan TRD |
| Performance | Hitung ulang baseline penuh (p95) pada 2.000 item | < 2 s | Usulan TRD |
| Capacity | Pengguna bersamaan | 1 | PRD §13 no. 10 |
| Capacity | Batas data yang diuji: 20 area, 200 cakupan, 2.000 item, 100 tim, 100.000 bucket | diuji pada batas ini | Usulan TRD (pembanding: data seed 50 item, 2.116 bucket) |
| Reliability | Kehilangan data saat aplikasi diperbarui | 0 (AC13) | PRD AC13 |
| Reliability | Konsistensi data dan hasil hitung | 1 transaksi per mutasi | STACK.md |
| Reliability | Proses kedua pada folder data yang sama | ditolak dengan pesan jelas (kunci eksklusif di berkas temp) | Usulan TRD |
| Startup | Dobel-klik sampai browser terbuka | < 5 s | Usulan TRD |
| Security | Cookie session | `HttpOnly`, `SameSite=Lax` | Usulan TRD |
| Security | Token CSRF pada permintaan yang mengubah data | 100% | STACK.md |
| Security | Kata sandi | hash `werkzeug.security`; panjang minimal 8 karakter | STACK.md; minimal 8 = Usulan TRD (disetujui) |
| Security | Kunci session | acak >= 32 byte, berkas di folder data | Usulan TRD |
| Security | Jaringan yang didengar | `127.0.0.1` saja | PRD AC13 |
| Session | Masa berlaku setelah login | 12 jam | Usulan TRD (disetujui) |
| Browser | Edge dan Chrome (2 versi terakhir) di Windows 10/11 | didukung penuh | Usulan TRD (disetujui) |
| Accessibility | Semua aksi dapat dipakai lewat keyboard; fokus terlihat; setiap input berlabel | 0 pelanggaran pada pemeriksaan aksesibilitas browser | Usulan TRD |
| Layout | Tanpa gulir horizontal | 1280x800 dan 1920x1080 | Usulan TRD |
| Maintainability | `ruff check` | 0 galat | STACK.md |
| Maintainability | `mypy` pada `smp/services/engine.py` dan `smp/models/` | 0 galat | Usulan TRD |
| Maintainability | Cakupan uji `smp/services/engine.py` | >= 90% baris | Usulan TRD |
| Maintainability | Uji kriteria penerimaan PRD §12 | setiap AC punya >= 1 uji | PRD D11 |
| Observability | Berkas log rotasi di folder data | 1 MB x 3 berkas | Usulan TRD |
| Size | Ukuran folder aplikasi hasil build | 30–50 MB | STACK.md |

## 5. System architecture

- **Pattern & why:** monolitik modular. Satu pengguna, satu proses, tanpa antrean; pemisahan ketat antara mesin hitung (Python murni, dapat diuji tanpa Flask) dan lapisan web.
- **Diagram (derived view)** — cermin tabel komponen di bawah; tabel yang berwenang.

```mermaid
flowchart LR
  B[Browser] -->|HTTP 127.0.0.1| W[waitress]
  W --> A[smp - Flask app factory]
  A --> R[smp/controllers - auth, catalog, calendar, planning, reports]
  R -->|baca/tulis| M[smp/models - SQLAlchemy]
  R -->|panggil| E[smp/services/engine - hitung ulang baseline]
  E -->|tulis tabel hasil| M
  M -->|SQL| DB[(SQLite)]
  R -->|render| T[smp/views - Jinja templates]
  T --> B
  B -->|muat| S[static: CSS, JS per halaman, plotly.min.js]
```

- **Components & responsibilities:**

| Component | Responsibility | Technology |
| --- | --- | --- |
| `app.py` | Entry aplikasi lokal: tentukan folder data, migrasi, jalankan `waitress`, buka browser | Python |
| `smp/__init__.py` | Application factory, konfigurasi, registrasi blueprint, penanganan galat | Flask |
| `smp/controllers/cli.py` | `flask seed-admin` untuk dev/CLI (di aplikasi lokal digantikan setup awal) | Flask CLI |
| `smp/controllers/web.py` | Setup awal, login, logout, halaman utama | Flask |
| `smp/controllers/catalog.py` | Tim, Jenis Item | Flask |
| `smp/controllers/calendar.py` | Kalender kerja | Flask |
| `smp/controllers/planning.py` | Area, Cakupan, Item, alokasi tim, pratinjau item, lock baseline | Flask |
| `smp/controllers/reports.py` | 5 halaman ringkasan dan ekspor | Flask |
| `smp/services/engine.py` | Hitung ulang baseline (PRD §8), idle time, overlap, agregasi periode | Python murni |
| `smp/models/`, migrasi Alembic | Model ORM dan perubahan skema | SQLAlchemy 2.0 |
| `smp/views/` | Layout dan 10 halaman | Jinja2 |
| `smp/static/css/` | Token dan gaya dari prototipe | CSS vanilla |
| `smp/static/js/` | JS per halaman, pembangkit SVG, `plotly.min.js` | JavaScript vanilla, Plotly.js |

- **Data flow (tulis):**
  1. Browser mengirim POST form (dengan token CSRF).
  2. Rute memeriksa login, peran, dan status lock (FR7).
  3. Satu transaksi: validasi dan simpan perubahan -> `engine.recalculate()` menulis ulang tabel hasil -> commit (FR9).
  4. Jawaban 303 redirect (POST/redirect/GET) *(usulan agen)*.
  5. Browser GET halaman; template membaca tabel hasil.
- **Data flow (baca):** GET halaman -> kueri tabel hasil -> Jinja -> HTML + JSON kecil tersisip untuk diagram -> JS per halaman menggambar.

- **Peta tampilan prototipe -> rute, template, JS.** Nama rute adalah *(usulan agen)*.

| View prototipe (`index.html`) | Rute | Template | JS halaman | Isi diagram |
| --- | --- | --- | --- | --- |
| `view-dashboard` | `/` | `dashboard.html` | `dashboard.js` | tidak ada |
| `view-progress` | `/progress` | `progress.html` | `progress.js` | Kurva-S (Plotly) |
| `view-timeline` | `/work-plan` | `work_plan.html` | `work_plan.js` | alur tim + Gantt (SVG) |
| `view-areaplan` | `/area-plan` | `area_plan.html` | `area_plan.js` | jalur per jenis item (SVG) |
| `view-reports` | `/productivity` | `productivity.html` | `productivity.js` | histogram personil (Plotly), alur tim (SVG) |
| `view-planning` | `/planning` | `planning.html` | `planning.js` | tidak ada |
| `view-master` | `/catalog` | `catalog.html` | `catalog.js` | tidak ada |
| `view-calendar` | `/calendar` | `calendar.html` | `calendar.js` | tidak ada |
| `loginView` | `/login`, `/setup` | `login.html`, `setup.html` | `auth.js` | tidak ada |

## 6. Tech stack & constraints

Stack, versi, dan alasan pemilihan ada di [STACK.md](STACK.md).

- **Constraints:** Windows; offline (tanpa CDN); tanpa build step Node; 1 penulis pada SQLite; browser Edge/Chrome.
- **Key decisions & rejected alternatives:**

| Keputusan | Pilihan | Alternatif yang ditolak | Status |
| --- | --- | --- | --- |
| Render | Jinja + form POST/redirect + JS vanilla | SPA | keputusan pemilik (PRD §13 no. 1) |
| Basis data | SQLite + SQLAlchemy ORM + Alembic | SQL mentah | usulan agen (audit §D) |
| Penyimpanan kuantitas | `INTEGER` berskala 10^-3 + `Decimal` (SQLite menyimpan `Numeric` sebagai float sehingga presisi hilang) | kolom `Numeric`/`REAL` | usulan agen; disetujui 2026-12-03 |
| Diagram | Alur tim/Gantt/jalur area = port SVG/JS prototipe; Kurva-S dan histogram = Plotly.js lokal | Mermaid; semua Plotly | keputusan pemilik (PRD §13 no. 2) |
| Pratinjau item | Endpoint yang memakai fungsi mesin yang sama | rumus duplikat di JavaScript | usulan agen |
| Bobot tersimpan | Cache untuk tampilan; total dan laporan dihitung dari effort | menjumlahkan bobot tersimpan | usulan agen (FR10) |
| Penjadwalan hasil | Ditulis ulang penuh setiap hitung ulang | pembaruan bertahap | usulan agen (FR9) |
| Packaging | PyInstaller `onedir` + `waitress` | `onefile`; Nuitka | keputusan pemilik (PRD §13 no. 10); rincian usulan agen |
| Kode otomatis | Berurutan per entitas (`AREA-01`, `SC-01`); kode jenis item diisi pengguna dan unik | kode dari stempel waktu (prototipe) | usulan agen (PRD D15) |

## 7. Data design (high level)

- **Storage & why:** relasional pada SQLite. Data berbentuk hierarki (area -> cakupan -> item -> alokasi tim) dengan aturan integritas; ukuran kecil; tanpa server terpisah.
- **Main entities & ownership:** pengguna Admin memiliki semua data. Hanya `smp/services/engine.py` yang menulis tabel hasil (`daily_plan_buckets` dan kolom hasil pada `scope_work_items`); rute hanya menulis data masukan.
- **Consistency & transactions:** kuat. Satu transaksi per mutasi mencakup masukan dan seluruh hasil. Tabel hasil tidak pernah separuh tertulis.
- **Retention & archival:** semua data disimpan selama umur proyek; tidak ada pengarsipan di Fase 1. Penghapusan entitas menghapus baris terkait sesuai aturan skema.
- Detail: [BACKEND_SCHEMA.md](BACKEND_SCHEMA.md).

## 8. Interfaces & integrations

| Interface | Type | Auth | Rate limit | Notes |
| --- | --- | --- | --- | --- |
| `GET` halaman (10 rute pada §5) | HTML | session | tidak ada (1 pengguna) | membaca tabel hasil |
| `POST` form CRUD, lock, kalender | form-encoded + CSRF, jawaban redirect | session + peran | tidak ada | memicu hitung ulang |
| `POST /planning/items/preview` | JSON masuk, JSON keluar | session | tidak ada | read-only; memanggil mesin (FR11) |
| `GET` ekspor (CSV, Excel, SVG) | berkas | session | tidak ada | FR15 |
| `GET /static/*` | berkas statis | umum | tidak ada | cache jangka panjang; hash nama berkas (usulan agen) |

- **API contract:** hanya satu endpoint JSON (pratinjau). Bentuk permintaan dan responsnya ditulis pada spesifikasi fitur Item Pekerjaan di rencana implementasi.
- **External dependencies:** tidak ada layanan luar. Plotly.js berupa berkas lokal. Format angka dan tanggal Indonesia dibuat di sisi server (filter Jinja).

## 9. Security & compliance

- **Threat model:** (1) akses tanpa login; (2) pemalsuan permintaan antarsitus; (3) pencurian kredensial; (4) injeksi skrip lewat data masukan; (5) injeksi SQL; (6) akses dari komputer lain di jaringan.
- **Data sensitivity:** data rencana proyek bersifat internal. Data pribadi hanya alamat surel Admin; kata sandi hanya sebagai hash. Tim tidak memuat nama personil (PRD §7.1).
- **Controls:**
  - Semua rute dilindungi login; cookie `HttpOnly` + `SameSite=Lax` (FR2; bendera cookie = Usulan TRD §4).
  - Token CSRF pada semua POST.
  - Kata sandi di-hash dengan `werkzeug.security`; tidak pernah dicatat di log.
  - Template Jinja memakai autoescape; data pengguna tidak pernah ditandai aman. JSON yang tersisip di halaman diserialisasi oleh Jinja, bukan dirangkai manual.
  - Akses basis data lewat ORM terparameterisasi.
  - Server hanya mendengar `127.0.0.1` (PRD AC13).
- **Secrets management:** `SECRET_KEY` dibuat acak saat pertama kali jalan dan disimpan sebagai berkas di folder data; tidak masuk bundle atau repo. Rotasi = hapus berkas (semua session hangus).
- **Compliance:** tidak ada regulasi khusus yang berlaku (dikonfirmasi pemilik produk 2026-12-03).

## 10. Observability

- **Logging:** log aplikasi ke berkas rotasi di folder data (`logs/app.log`, 1 MB x 3). Dicatat: mulai/selesai aplikasi, migrasi yang diterapkan, lock/unlock, durasi hitung ulang (ms) per mutasi, galat dengan traceback. Tidak mencatat kata sandi, token, atau kunci.
- **Metrics:** tidak ada sistem metrik (1 pengguna). Durasi hitung ulang dibaca dari log.
- **Tracing:** tidak ada.
- **Alerting:** galat pengguna ditampilkan sebagai state galat + toast (FR19); galat tak terduga dicatat di log.

## 11. Deployment, migration & rollout

- **Environments:** dev (`python app.py` atau `flask --app smp run`), aplikasi lokal (hasil PyInstaller, komputer pengguna). Aplikasi web = Fase 2.
- **Layout:** folder aplikasi berisi kode dan folder data `data/` (default; bisa dipindah lewat `SMP_DATA_DIR`). Isi folder data: basis data bernama sesuai slug nama proyek, `database.json`, berkas kunci, berkas backup, log. Aturan dan risiko build ada di [STACK.md](STACK.md) bagian "Mode lokal Windows".
- **Migration strategy:** Alembic. `app.py` menjalankan migrasi ke versi terbaru sebelum server mulai; sebelum itu basis data disalin ke `backups/app-<tanggal-jam>.db` (3 berkas terakhir disimpan). *(usulan agen)*
- **Restore pengguna:** ditandai dari halaman Sistem, diterapkan saat start berikutnya sebelum migrasi; salinan `backups/pre-restore-<tanggal-jam>.db` dibuat lebih dulu. Satu folder data dikunci untuk satu proses (`smp/services/instance.py`) supaya proses kedua tidak menghapus WAL milik server yang sedang berjalan.
- **Rollout:** ganti folder aplikasi; folder data tidak disentuh.
- **Rollback:** jalankan folder aplikasi lama. Bila skema tidak cocok, pulihkan basis data dari berkas backup. Perubahan skema merusak memakai pola perluas-dulu-baru-kontraksi (BACKEND_SCHEMA §11).
- **Smoke checks setelah build:** (1) `SMP.exe` membuka browser (AC13); (2) `/setup` tampil pada folder data kosong; (3) setelah setup, Dashboard tampil dengan bobot total 100,00%; (4) memulai ulang aplikasi: login tetap diperlukan dan data masih ada; (5) ganti folder aplikasi dengan versi baru: data masih ada.

## 12. Assumptions, dependencies & technical risks

- **Assumption:** jumlah item nyata jauh di bawah 2.000 (seed: 50). Bila salah: ukur ulang target hitung ulang §4 dan pertimbangkan hitung ulang per area.
- **Assumption:** pengguna memakai Edge atau Chrome (2 versi terakhir). Bila salah: daftar browser diperluas (perubahan NFR §4).
- **Keputusan:** kuantitas berskala 10^-3 (pemilik produk, 2026-12-03). Bila nanti kurang: ubah skala lewat migrasi.
- **Dependency:** Plotly.js harus tersedia sebagai berkas lokal (tidak ada jaringan saat pengguna memakai aplikasi).
- **Dependency:** antivirus kantor tidak memblokir exe PyInstaller.

**Technical risks**

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Antivirus/SmartScreen menandai exe PyInstaller | med | med | `onedir`; rencana B: Python tertanam + `start.bat` |
| Presisi hilang bila kuantitas disimpan float | med | tinggi | INTEGER berskala + uji AC1 |
| Dua implementasi rumus (server dan JS) berbeda hasil | med | tinggi | pratinjau lewat mesin (FR11); JS tidak menghitung bobot |
| Port SVG prototipe membawa logika bobot lama | med | med | JS hanya menggambar dari data server; uji FR16 |
| Kinerja hitung ulang turun pada data besar | rendah | med | uji pada batas kapasitas; indeks tabel hasil |
| JSON tersisip di halaman membuka injeksi skrip | rendah | tinggi | serialisasi Jinja; uji dengan nama berisi karakter khusus |
| Tanggal dan zona waktu campur | rendah | med | tanggal disimpan `YYYY-MM-DD`, tanpa zona waktu |

## 13. Open questions

Tidak ada pertanyaan terbuka. Jawaban pemilik produk (2026-12-03):

- Q1: seluruh target NFR §4, angka kapasitas, browser target, dan asumsi "tidak ada regulasi khusus" - disetujui.
- Q2: tombol backup di UI - ya, menjadi halaman Sistem → Backup & Restore (FR21-FR22; PRD AC14).
- Q3: session berlaku 12 jam setelah login; kata sandi minimal 8 karakter - disetujui.
- Q4: sisa hari terakhir dibagi merata ke semua tim, sisa pembagian ke tim urutan lebih awal - diputuskan (FR8).
- Q5: kuantitas berskala 10^-3 - diputuskan.
- Q6: rentang tahun kalender mengikuti prototipe (2025–2027, melebar mengikuti tahun berjalan) - diputuskan (FR5).
## 14. Acceptance / Definition of Done (technical)

- [ ] Setiap FR Must memenuhi acceptance-nya dan punya uji.
- [ ] Setiap target NFR terukur dan punya pemeriksaan.
- [ ] Kontrol keamanan ditinjau; tidak ada rahasia di kode atau di sisi klien.
- [ ] Rollout dan rollback dicoba pada hasil build exe (smoke checks §11).

## 15. Links

- Upstream: [PRD.md](PRD.md)
- Model data: [BACKEND_SCHEMA.md](BACKEND_SCHEMA.md)
- Stack: [STACK.md](STACK.md)
- Flow: [APP_FLOW.md](APP_FLOW.md)
- Visual: [DESIGN.md](DESIGN.md)
- Log keputusan: [audit-2026-12-03.md](audit-2026-12-03.md)
