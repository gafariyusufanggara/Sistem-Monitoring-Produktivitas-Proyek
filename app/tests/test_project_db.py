from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from flask.testing import FlaskClient

from smp import create_app
from smp.config import (
    APP_ROOT,
    BOOTSTRAP_DB_NAME,
    Settings,
    database_filename,
    default_data_dir,
    load_settings,
)
from smp.database import make_engine
from smp.services.project_db import activate_project_database, slugify

PASSWORD = "rahasia-panjang-1"
EMAIL = "admin@example.test"


def _settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path,
        database_url=f"sqlite:///{(tmp_path / BOOTSTRAP_DB_NAME).as_posix()}",
        host="127.0.0.1",
        port=8000,
    )


def _csrf(html: str) -> str:
    m = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert m, "csrf token tidak ditemukan"
    return m.group(1)


def test_default_data_dir_is_inside_app_folder() -> None:
    assert default_data_dir() == APP_ROOT / "data"
    assert default_data_dir().parent == APP_ROOT


def test_database_filename_defaults_to_bootstrap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert database_filename(tmp_path) == BOOTSTRAP_DB_NAME
    assert load_settings().sqlite_path == tmp_path / BOOTSTRAP_DB_NAME


def test_database_filename_follows_pointer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "database.json").write_text(
        '{"database": "gedung-a.db"}', encoding="utf-8"
    )
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert load_settings().sqlite_path == tmp_path / "gedung-a.db"


def test_database_filename_ignores_invalid_pointer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "database.json").write_text("bukan json", encoding="utf-8")
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert load_settings().sqlite_path == tmp_path / BOOTSTRAP_DB_NAME


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Proyek Gedung A", "proyek-gedung-a"),
        ("  Renovasi 2026 !! ", "renovasi-2026"),
        ("---", "proyek"),
        ("Cafe Ünïcode", "cafe-unicode"),
    ],
)
def test_slugify(name: str, expected: str) -> None:
    assert slugify(name) == expected


def test_activate_project_database_renames_files(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    eng = make_engine(settings.database_url)
    with eng.begin() as conn:
        conn.exec_driver_sql("create table contoh (id integer)")
    updated = activate_project_database(settings, "Gedung Baru", eng)
    assert updated.sqlite_path == tmp_path / "gedung-baru.db"
    assert updated.sqlite_path is not None and updated.sqlite_path.exists()
    assert not (tmp_path / BOOTSTRAP_DB_NAME).exists()
    pointer = json.loads((tmp_path / "database.json").read_text(encoding="utf-8"))
    assert pointer["database"] == "gedung-baru.db"
    assert pointer["project"] == "Gedung Baru"


def test_activate_project_database_avoids_name_clash(tmp_path: Path) -> None:
    settings = _settings(tmp_path)
    eng = make_engine(settings.database_url)
    with eng.begin() as conn:
        conn.exec_driver_sql("create table contoh (id integer)")
    (tmp_path / "gedung-baru.db").write_bytes(b"")
    updated = activate_project_database(settings, "Gedung Baru", eng)
    assert updated.sqlite_path == tmp_path / "gedung-baru-2.db"


def _setup(client: FlaskClient, project_name: str) -> None:
    token = _csrf(client.get("/setup").get_data(as_text=True))
    resp = client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": project_name,
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    assert resp.status_code == 302


def test_setup_renames_database_and_keeps_login_working(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    client = create_app().test_client()
    _setup(client, "Proyek Gedung A")

    assert (tmp_path / "proyek-gedung-a.db").exists()
    assert not (tmp_path / BOOTSTRAP_DB_NAME).exists()

    token = _csrf(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={"csrf_token": token, "email": EMAIL, "password": PASSWORD},
    )
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/")


def test_restart_uses_renamed_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    _setup(create_app().test_client(), "Proyek Gedung A")
    client = create_app().test_client()
    assert client.get("/setup").status_code == 404
    assert client.get("/login").status_code == 200
