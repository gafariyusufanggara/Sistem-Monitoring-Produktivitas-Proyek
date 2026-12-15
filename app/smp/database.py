from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine


def make_engine(url: str) -> Engine:
    engine = create_engine(url)
    if url.startswith("sqlite"):

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # type: ignore[no-untyped-def]
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys = ON")
            cur.execute("PRAGMA journal_mode = WAL")
            cur.close()

    return engine


def backup_sqlite(source: Path, target: Path) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(source))
    try:
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    return target


def restore_sqlite(backup: Path, target: Path) -> None:
    src = sqlite3.connect(str(backup))
    try:
        dst = sqlite3.connect(str(target))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


MIGRATION_BACKUP_PREFIX = "app-"
MANUAL_BACKUP_PREFIX = "manual-"
RESTORE_BACKUP_PREFIX = "pre-restore-"

# Retensi per jenis berkas. Prefix dipisah supaya retensi backup migrasi tidak
# pernah menghapus backup yang dibuat pengguna atau backup pra-restore.
BACKUP_RETENTION = {
    MIGRATION_BACKUP_PREFIX: 3,
    MANUAL_BACKUP_PREFIX: 10,
    RESTORE_BACKUP_PREFIX: 3,
}


def backup_files(backups_dir: Path, prefix: str) -> list[Path]:
    """Berkas backup dengan prefix tertentu, terurut dari yang paling lama.

    Urutan memakai waktu ubah berkas, bukan nama: nama yang sudah dihapus bisa
    dipakai ulang dalam detik yang sama dan akan tampak "paling lama" bila
    diurutkan dari nama.
    """
    if not backups_dir.exists():
        return []

    def order(path: Path) -> tuple[int, str]:
        try:
            return (path.stat().st_mtime_ns, path.name)
        except OSError:
            return (0, path.name)

    return sorted(
        (p for p in backups_dir.glob(f"{prefix}*.db") if p.is_file()), key=order
    )


def prune_backups(
    backups_dir: Path, keep: int = 3, prefix: str = MIGRATION_BACKUP_PREFIX
) -> None:
    """Simpan hanya `keep` berkas terbaru untuk prefix yang diberikan."""
    if keep <= 0:
        return
    for old in backup_files(backups_dir, prefix)[:-keep]:
        old.unlink(missing_ok=True)


def prune_all_backups(backups_dir: Path) -> None:
    for prefix, keep in BACKUP_RETENTION.items():
        prune_backups(backups_dir, keep=keep, prefix=prefix)


def remove_sqlite_sidecars(target: Path) -> None:
    """Buang berkas WAL/journal lama sebelum basis data diganti.

    Sisa `-wal` dari basis data sebelumnya bisa diputar ulang SQLite di atas
    berkas hasil restore dan membuat isinya tidak konsisten.
    """
    for suffix in ("-wal", "-shm", "-journal"):
        target.with_name(target.name + suffix).unlink(missing_ok=True)
