from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest

from smp import create_app
from smp.config import BOOTSTRAP_DB_NAME, load_settings, runtime_root

TABLES = {
    "users",
    "roles",
    "permissions",
    "role_permissions",
    "project_settings",
    "facility_areas",
    "scopes",
    "work_item_types",
    "teams",
    "scope_work_items",
    "work_item_team_assignments",
    "daily_plan_buckets",
    "project_calendar_exceptions",
    "daily_progress",
    "item_dependencies",
}


@pytest.fixture()
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return tmp_path


def test_settings_follow_smp_data_dir(data_dir: Path) -> None:
    s = load_settings()
    assert s.data_dir == data_dir.resolve()
    assert s.sqlite_path == data_dir.resolve() / BOOTSTRAP_DB_NAME


def test_runtime_root_is_exe_folder_when_frozen(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Build PyInstaller: data runtime di folder .exe, bukan folder _internal."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "SMP.exe"))
    assert runtime_root() == tmp_path


def test_migration_creates_expected_tables(data_dir: Path) -> None:
    create_app()
    conn = sqlite3.connect(data_dir / BOOTSTRAP_DB_NAME)
    try:
        rows = conn.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%' "
            "and name != 'alembic_version'"
        ).fetchall()
    finally:
        conn.close()
    assert {r[0] for r in rows} == TABLES


def test_migration_is_idempotent(data_dir: Path) -> None:
    create_app()
    create_app()
    conn = sqlite3.connect(data_dir / BOOTSTRAP_DB_NAME)
    try:
        roles = conn.execute("select count(*) from roles").fetchone()[0]
        head = conn.execute("select version_num from alembic_version").fetchall()
    finally:
        conn.close()
    assert roles == 1
    assert head == [("0003_timeline",)]


def test_admin_role_seeded(data_dir: Path) -> None:
    create_app()
    conn = sqlite3.connect(data_dir / BOOTSTRAP_DB_NAME)
    try:
        names = [r[0] for r in conn.execute("select name from roles").fetchall()]
    finally:
        conn.close()
    assert names == ["ADMIN"]


def test_pre_migration_backup_created_when_schema_changes(data_dir: Path) -> None:
    from alembic import command

    from smp.services.migrations import alembic_config

    create_app()
    url = f"sqlite:///{(data_dir / BOOTSTRAP_DB_NAME).as_posix()}"
    command.downgrade(alembic_config(url), "base")
    create_app()
    backups = list((data_dir / "backups").glob("app-*.db"))
    assert len(backups) >= 1


def test_health_ok(data_dir: Path) -> None:
    client = create_app().test_client()
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok"}


def test_unknown_route_is_404(data_dir: Path) -> None:
    client = create_app().test_client()
    assert client.get("/does-not-exist").status_code == 404


def test_log_written(data_dir: Path) -> None:
    import logging

    logger = logging.getLogger("smp")
    for h in list(logger.handlers):
        logger.removeHandler(h)
        h.close()
    create_app()
    for h in logger.handlers:
        h.flush()
    assert (data_dir / "logs" / "app.log").exists()
    assert os.path.getsize(data_dir / "logs" / "app.log") > 0
