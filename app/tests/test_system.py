"""Uji halaman Sistem: backup manual dan restore tertunda saat start."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp import create_app
from smp.config import load_settings
from smp.database import prune_backups
from smp.models import ProjectSettings
from smp.services import backup as backup_service
from smp.services import instance as instance_service

PASSWORD = "rahasia-panjang-1"
EMAIL = "admin@example.test"


@pytest.fixture()
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return create_app()


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    client = app.test_client()
    token = _csrf(client.get("/setup").get_data(as_text=True))
    resp = client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": "Proyek Uji",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    assert resp.status_code == 302
    token = _csrf(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={"csrf_token": token, "email": EMAIL, "password": PASSWORD},
    )
    assert resp.status_code == 302
    return client


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "csrf token tidak ditemukan"
    return match.group(1)


def _session(app: Flask) -> Session:
    return Session(app.extensions["smp_engine"])


def _project_name(app: Flask) -> str | None:
    with _session(app) as s:
        return s.scalar(select(ProjectSettings.name).where(ProjectSettings.id == 1))


def _rename_project(app: Flask, name: str) -> None:
    with _session(app) as s:
        settings = s.get(ProjectSettings, 1)
        assert settings is not None
        settings.name = name
        s.commit()


def _restart(app: Flask) -> Flask:
    """Tirukan aplikasi ditutup lalu dibuka lagi: engine lama dilepas dulu."""
    app.extensions["smp_engine"].dispose()
    return create_app()


def _manual_backup_name() -> str:
    files = sorted(load_settings().backups_dir.glob("manual-*.db"))
    assert files, "backup manual belum dibuat"
    return files[-1].name


def test_system_page_requires_login(app: Flask) -> None:
    resp = app.test_client().get("/sistem")
    assert resp.status_code == 302
    assert "/setup" in resp.headers["Location"]


def test_system_page_lists_no_backups(client: FlaskClient) -> None:
    resp = client.get("/sistem")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Backup &amp; Restore" in html
    assert "Belum ada backup" in html


def test_backup_creates_manual_file(client: FlaskClient) -> None:
    token = _csrf(client.get("/sistem").get_data(as_text=True))
    resp = client.post("/sistem/backup", data={"csrf_token": token})
    assert resp.status_code == 302

    settings = load_settings()
    files = list(settings.backups_dir.glob("manual-*.db"))
    assert len(files) == 1
    # Berkas backup harus bisa dibuka sebagai basis data utuh.
    conn = sqlite3.connect(files[0])
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        conn.close()

    html = client.get("/sistem").get_data(as_text=True)
    assert files[0].name in html


def test_backup_rejects_missing_csrf(client: FlaskClient) -> None:
    assert client.post("/sistem/backup", data={}).status_code == 400


def test_restore_requires_confirmation_word(client: FlaskClient) -> None:
    token = _csrf(client.get("/sistem").get_data(as_text=True))
    client.post("/sistem/backup", data={"csrf_token": token})
    name = _manual_backup_name()

    resp = client.post(
        "/sistem/restore",
        data={"csrf_token": token, "name": name, "confirm": "salah"},
    )
    assert resp.status_code == 400
    assert backup_service.pending(load_settings()) is None


def test_restore_rejects_corrupt_file(client: FlaskClient) -> None:
    settings = load_settings()
    settings.backups_dir.mkdir(parents=True, exist_ok=True)
    (settings.backups_dir / "manual-rusak.db").write_bytes(b"bukan basis data")

    token = _csrf(client.get("/sistem").get_data(as_text=True))
    resp = client.post(
        "/sistem/restore",
        data={"csrf_token": token, "name": "manual-rusak.db", "confirm": "PULIHKAN"},
    )
    assert resp.status_code == 400
    assert "basis data" in resp.get_data(as_text=True).lower()
    assert backup_service.pending(settings) is None


def test_restore_stages_then_applies_on_restart(app: Flask, client: FlaskClient) -> None:
    token = _csrf(client.get("/sistem").get_data(as_text=True))
    client.post("/sistem/backup", data={"csrf_token": token})
    name = _manual_backup_name()

    _rename_project(app, "Berubah Setelah Backup")

    resp = client.post(
        "/sistem/restore",
        data={"csrf_token": token, "name": name, "confirm": "PULIHKAN"},
    )
    assert resp.status_code == 302
    settings = load_settings()
    staged = backup_service.pending(settings)
    assert staged is not None and staged.source == name
    # Belum ada yang berubah sebelum restart.
    assert _project_name(app) == "Berubah Setelah Backup"

    restarted = _restart(app)

    assert _project_name(restarted) == "Proyek Uji"
    assert backup_service.pending(settings) is None
    result = backup_service.last_result(settings)
    assert result is not None and result.ok
    assert list(settings.backups_dir.glob("pre-restore-*.db"))


def test_failed_restore_keeps_current_data(app: Flask, client: FlaskClient) -> None:
    token = _csrf(client.get("/sistem").get_data(as_text=True))
    client.post("/sistem/backup", data={"csrf_token": token})
    name = _manual_backup_name()
    resp = client.post(
        "/sistem/restore",
        data={"csrf_token": token, "name": name, "confirm": "PULIHKAN"},
    )
    assert resp.status_code == 302

    settings = load_settings()
    _rename_project(app, "Data Terbaru")
    # Rusak berkas yang sudah ditandai; validasi saat start harus menolaknya.
    (settings.data_dir / "restore" / "pending.db").write_bytes(b"korup")

    restarted = _restart(app)

    assert _project_name(restarted) == "Data Terbaru"
    assert backup_service.pending(settings) is None
    result = backup_service.last_result(settings)
    assert result is not None and not result.ok
    assert list((settings.data_dir / "restore" / "failed").glob("*.db"))


def test_cancel_pending_restore(client: FlaskClient) -> None:
    token = _csrf(client.get("/sistem").get_data(as_text=True))
    client.post("/sistem/backup", data={"csrf_token": token})
    name = _manual_backup_name()
    client.post(
        "/sistem/restore",
        data={"csrf_token": token, "name": name, "confirm": "PULIHKAN"},
    )
    assert backup_service.pending(load_settings()) is not None

    resp = client.post("/sistem/restore/batal", data={"csrf_token": token})
    assert resp.status_code == 302
    assert backup_service.pending(load_settings()) is None


def test_retention_never_deletes_manual_backups(app: Flask) -> None:
    settings = load_settings()
    created = backup_service.create_backup(settings)
    folder = settings.backups_dir
    for day in range(1, 6):
        (folder / f"app-2026010{day}-000000.db").write_bytes(b"migrasi")

    prune_backups(folder)  # retensi migrasi: prefix app-, keep 3
    assert len(list(folder.glob("app-*.db"))) == 3
    assert (folder / created.name).exists()


def test_restore_rejects_unsafe_file_name(client: FlaskClient) -> None:
    token = _csrf(client.get("/sistem").get_data(as_text=True))
    for name in ("manual-a\x00b.db", "../smp.db", "salinan.db"):
        resp = client.post(
            "/sistem/restore",
            data={"csrf_token": token, "name": name, "confirm": "PULIHKAN"},
        )
        assert resp.status_code == 400, name
    assert backup_service.pending(load_settings()) is None


def test_restore_rejects_raw_copy_with_wal_sidecar(app: Flask) -> None:
    settings = load_settings()
    created = backup_service.create_backup(settings)
    raw = settings.backups_dir / "manual-salinan.db"
    raw.write_bytes((settings.backups_dir / created.name).read_bytes())
    (settings.backups_dir / "manual-salinan.db-wal").write_bytes(b"wal")

    with pytest.raises(backup_service.RestoreValidationError):
        backup_service.stage_restore(settings, raw.name)
    assert backup_service.pending(settings) is None


def test_same_second_backups_keep_newest(
    app: Flask, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = load_settings()
    monkeypatch.setattr(backup_service, "_stamp", lambda: "20260101-120000")
    for _ in range(12):
        backup_service.create_backup(settings)
    latest = backup_service.create_backup(settings)

    kept = sorted(settings.backups_dir.glob("manual-*.db"))
    assert len(kept) == 10
    assert (settings.backups_dir / latest.name).exists()
    assert backup_service.backups(settings)[0].name == latest.name


def test_pending_restore_never_breaks_startup(
    app: Flask, client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    token = _csrf(client.get("/sistem").get_data(as_text=True))
    client.post("/sistem/backup", data={"csrf_token": token})
    name = _manual_backup_name()
    client.post(
        "/sistem/restore",
        data={"csrf_token": token, "name": name, "confirm": "PULIHKAN"},
    )
    _rename_project(app, "Sesudah Backup")

    def locked(*_args: object, **_kwargs: object) -> None:
        raise PermissionError("berkas sedang dibuka aplikasi lain")

    monkeypatch.setattr(backup_service, "_settle", locked)
    restarted = _restart(app)  # tidak boleh melempar
    assert _project_name(restarted) == "Proyek Uji"


def test_instance_lock_blocks_second_process(app: Flask) -> None:
    settings = load_settings()
    path = instance_service.acquire(settings)
    assert path.exists()
    # Handle tetap disimpan supaya kunci benar-benar dipegang saat diuji.
    key = str(path)
    handle = instance_service._HELD.pop(key)
    try:
        # Port proses pemegang kunci harus terbaca walau berkas kunci terkunci.
        assert instance_service._read_port(path) == settings.port
        with pytest.raises(instance_service.InstanceLockError) as err:
            instance_service.acquire(settings)
        assert err.value.port == settings.port
    finally:
        instance_service._HELD[key] = handle
