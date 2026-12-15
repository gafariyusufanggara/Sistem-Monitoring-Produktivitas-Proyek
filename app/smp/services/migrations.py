from __future__ import annotations

import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine

from smp.config import Settings
from smp.database import backup_sqlite, prune_backups, restore_sqlite

ROOT = (
    Path(sys._MEIPASS)  # type: ignore[attr-defined]  # PyInstaller: alembic.ini + migrations ada di sini
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent.parent
)


def alembic_config(url: str) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def has_pending(url: str) -> bool:
    engine = create_engine(url)
    try:
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()
    head = ScriptDirectory.from_config(alembic_config(url)).get_current_head()
    return current != head


def run_migrations(settings: Settings, log: logging.Logger) -> None:
    url = settings.database_url
    db_file = settings.sqlite_path
    log.info("migrasi dimulai")
    backup: Path | None = None

    if db_file is not None and db_file.exists() and has_pending(url):
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        backup = backup_sqlite(db_file, settings.backups_dir / f"app-{stamp}.db")
        log.info("backup pra-migrasi dibuat: %s", backup)

    try:
        command.upgrade(alembic_config(url), "head")
    except Exception:
        log.exception("migrasi gagal")
        if backup is not None and db_file is not None:
            restore_sqlite(backup, db_file)
            log.info("basis data dipulihkan dari %s", backup)
        raise

    if backup is not None:
        prune_backups(settings.backups_dir)
    log.info("migrasi selesai")
