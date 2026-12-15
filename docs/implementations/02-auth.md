---
feature: auth
status: todo
depends-on: [fondasi]
owner: agen (eksekusi); pemilik produk (review)
priority: must
estimate: 2d (perkiraan kasar, belum dikalibrasi)
---

# 02 — Setup awal, login, dan otorisasi

## 1. Goal

Basis data kosong diarahkan ke `/setup` untuk membuat akun Admin dan nama proyek. Setelah itu, setiap halaman butuh login, dan hanya peran ADMIN yang diizinkan.

## 2. Scope

- In: halaman `/setup` (email, kata sandi, nama proyek) dengan syarat `users` kosong; `/login` dan `/logout` (POST); session cookie `HttpOnly` dan `SameSite=Lax`, masa berlaku 12 jam; kata sandi minimal 8 karakter, hash `werkzeug.security`; token CSRF pada setiap POST; decorator `@login_required` dan satu decorator peran; `flask seed-admin` untuk dev/CLI di `cli.py`; seed peran ADMIN dan baris `project_settings`.
- Out: manajemen pengguna dan RBAC penuh (Fase 2); tampilan Dashboard (F07).

## 3. Traceability

- PRD user stories: §5.1 (Admin), §5.2 (kesiapan RBAC), AC12.
- TRD requirements: FR1, FR2, FR3; NFR keamanan dan session di TRD §4 dan §9.
- Screens / flow: [APP_FLOW.md](../APP_FLOW.md) §3 (setup dan login), §5 langkah 1–2, §7 (galat login), §8 (state setup dan login).
- Tables: [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md) §4 `users`, `roles`, `permissions`, `role_permissions`, `project_settings`.

## 4. Dependencies

- Needs (before): F01 (basis data, migrasi, dan rute `/health`).
- Unblocks (after): F03, F04.

## 5. Tasks (index)

Belum dibuat. File tugas ditulis saat fitur ini masuk status `doing`.

| ID | Task | File | Status | Depends on | Owner |
| --- | --- | --- | --- | --- | --- |
| T01 | TBD (dipecah saat fitur dimulai) | — | todo | - | agen |

## 6. Acceptance / DoD

- [ ] Basis data kosong: semua rute selain `/setup` dan `/static/*` dialihkan ke `/setup` (FR1).
- [ ] Setelah satu akun dibuat, `/setup` menjawab 404 dan `/login` berhasil dengan kredensial itu (FR1).
- [ ] Tanpa session, rute yang dilindungi menjawab 302 ke `/login`; setelah login, 200 (FR2).
- [ ] Cookie session memiliki `HttpOnly` dan `SameSite=Lax` (TRD §4).
- [ ] Session hangus 12 jam setelah login (TRD §4).
- [ ] Kata sandi kurang dari 8 karakter ditolak; kata sandi tidak pernah tersimpan atau tercatat polos (AC12).
- [ ] POST tanpa token CSRF ditolak.
- [ ] Peran selain ADMIN ditolak oleh decorator peran (FR3).
- [ ] `qa-api.config.json` diperbarui: smoke 200 (`/login`), 400 (POST login kosong), 404 (`/setup` setelah ada pengguna), 401 (rute terlindungi tanpa session).
- [ ] Halaman `/setup` dan `/login` lulus `qa-gate` (G4) dengan screenshot G5 (UI).

## 7. Verify

- Uji otomatis AC12 (`pytest`), lalu `node .opencode/scripts/qa-api.mjs --dir <backend-dir>` menampilkan PASS.
- `node .opencode/scripts/qa-gate.mjs` menampilkan PASS untuk halaman setup dan login.

## 8. Risks & notes

- Pesan galat login tidak membedakan email salah dari kata sandi salah (APP_FLOW §8).
- Session 12 jam dan minimal 8 karakter berstatus disetujui pemilik produk (TRD §4).

## 9. Links

- [IMPLEMENTATION_PLAN.md](../IMPLEMENTATION_PLAN.md) · [PRD.md](../PRD.md) · [TRD.md](../TRD.md) · [APP_FLOW.md](../APP_FLOW.md) · [DESIGN.md](../DESIGN.md) · [BACKEND_SCHEMA.md](../BACKEND_SCHEMA.md)
