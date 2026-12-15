"""Backup manual dan restore basis data untuk aplikasi lokal Fase 1.

Restore tidak pernah menimpa basis data yang sedang dipakai server. Berkas
sumber divalidasi dan ditandai sebagai *pending*, lalu diterapkan saat aplikasi
start berikutnya: sebelum migrasi dan sebelum engine dibuat, jadi tidak ada
koneksi yang terbuka ke berkas yang diganti.
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from alembic.script import ScriptDirectory

from smp.config import Settings
from smp.database import (
    MANUAL_BACKUP_PREFIX,
    RESTORE_BACKUP_PREFIX,
    backup_sqlite,
    prune_backups,
    remove_sqlite_sidecars,
    restore_sqlite,
)
from smp.services.migrations import alembic_config

# Tabel inti Fase 1. Berkas tanpa tabel ini bukan backup SMP.
REQUIRED_TABLES = frozenset(
    {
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
    }
)

RESTORE_DIR_NAME = "restore"
PENDING_FILE_NAME = "pending.db"
PENDING_META_NAME = "pending.json"
RESULT_FILE_NAME = "last-result.json"
CONFIRM_WORD = "PULIHKAN"

# Nama berkas dari form hanya boleh berbentuk nama berkas biasa: tanpa pemisah
# folder, tanpa karakter kontrol (NUL membuat operasi berkas melempar ValueError).
_SAFE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.db$")

# Hanya berkas yang dibuat aplikasi ini yang boleh dipulihkan; salinan mentah
# yang ditaruh pengguna bisa kehilangan bagian WAL dan tidak bisa dideteksi.
RESTORABLE_PREFIXES = (MANUAL_BACKUP_PREFIX, RESTORE_BACKUP_PREFIX, "app-")

_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "Mei",
    "Jun",
    "Jul",
    "Agu",
    "Sep",
    "Okt",
    "Nov",
    "Des",
)


class BackupError(Exception):
    """Kegagalan backup/restore yang aman ditampilkan ke pengguna."""


class RestoreValidationError(BackupError):
    """Berkas backup tidak layak dipulihkan."""


@dataclass(frozen=True)
class BackupFile:
    name: str
    size_label: str
    created_label: str
    kind: str
    kind_label: str
    restorable: bool


@dataclass(frozen=True)
class PendingRestore:
    source: str
    created_label: str


@dataclass(frozen=True)
class RestoreResult:
    ok: bool
    message: str
    created_label: str


def _label(moment: datetime) -> str:
    """Label waktu lokal. Nilai ber-zona (tersimpan UTC) dikonversi dulu."""
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return f"{moment.day} {_MONTHS[moment.month - 1]} {moment.year} {moment:%H:%M}"


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _size_label(size: int) -> str:
    if size < 1024:
        return f"{size} B"
    if size < 1024 * 1024:
        return f"{size / 1024:.0f} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _kind(name: str) -> tuple[str, str, bool]:
    if name.startswith(MANUAL_BACKUP_PREFIX):
        return "manual", "Manual", True
    if name.startswith(RESTORE_BACKUP_PREFIX):
        return "restore", "Pra-restore", True
    if name.startswith("app-"):
        return "migration", "Migrasi", True
    return "lain", "Lain", False


def _stage_dir(settings: Settings) -> Path:
    return settings.data_dir / RESTORE_DIR_NAME


def _read_json(path: Path) -> dict[str, object]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _parse_time(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def database_info(settings: Settings) -> dict[str, str]:
    path = settings.sqlite_path
    info = {
        "data_dir": str(settings.data_dir),
        "backup_dir": str(settings.backups_dir),
        "logs_dir": str(settings.logs_dir),
        "database": "Tidak tersedia",
        "size": "Tidak tersedia",
        "modified": "Tidak tersedia",
    }
    if path is None:
        return info
    info["database"] = str(path)
    try:
        stat = path.stat()
    except OSError:
        return info
    info["size"] = _size_label(stat.st_size)
    info["modified"] = _label(datetime.fromtimestamp(stat.st_mtime))
    return info


def backups(settings: Settings) -> list[BackupFile]:
    folder = settings.backups_dir
    if not folder.exists():
        return []
    items: list[tuple[int, str, BackupFile]] = []
    for path in folder.glob("*.db"):
        try:
            stat = path.stat()
        except OSError:
            continue
        if not path.is_file():
            continue
        kind, kind_label, restorable = _kind(path.name)
        items.append(
            (
                stat.st_mtime_ns,
                path.name,
                BackupFile(
                    name=path.name,
                    size_label=_size_label(stat.st_size),
                    created_label=_label(datetime.fromtimestamp(stat.st_mtime)),
                    kind=kind,
                    kind_label=kind_label,
                    restorable=restorable,
                ),
            )
        )
    # Terbaru lebih dulu; waktu ubah berkas lebih jujur daripada urutan nama.
    items.sort(reverse=True)
    return [item for _, _, item in items]


def create_backup(settings: Settings) -> BackupFile:
    """Salin basis data aktif ke `backups/manual-<tanggal-jam>.db`."""
    source = settings.sqlite_path
    if source is None or not source.exists():
        raise BackupError("Basis data aktif tidak ditemukan; backup tidak dibuat.")
    stamp = _stamp()
    target = settings.backups_dir / f"{MANUAL_BACKUP_PREFIX}{stamp}.db"
    counter = 2
    while target.exists():
        # Pemisah `_` (bukan `-`) supaya nama bersufiks tetap terurut setelah
        # nama dasarnya: '.' < '_' < '-', jadi retensi tidak membuang yang baru.
        target = settings.backups_dir / f"{MANUAL_BACKUP_PREFIX}{stamp}_{counter:02d}.db"
        counter += 1
    try:
        backup_sqlite(source, target)
    except (sqlite3.Error, OSError) as exc:
        raise BackupError(f"Backup gagal dibuat: {exc}") from exc
    prune_backups(
        settings.backups_dir, keep=10, prefix=MANUAL_BACKUP_PREFIX
    )
    stat = target.stat()
    return BackupFile(
        name=target.name,
        size_label=_size_label(stat.st_size),
        created_label=_label(datetime.fromtimestamp(stat.st_mtime)),
        kind="manual",
        kind_label="Manual",
        restorable=True,
    )


def _known_revisions() -> set[str]:
    script = ScriptDirectory.from_config(alembic_config("sqlite://"))
    current = script.get_current_head()
    known: set[str] = set()
    while current is not None:
        revision = script.get_revision(current)
        known.add(revision.revision)
        down = revision.down_revision
        if isinstance(down, (tuple, list)):
            down = down[0] if down else None
        current = down if isinstance(down, str) else None
    return known


def _check_schema_version(conn: sqlite3.Connection) -> None:
    row = conn.execute("select version_num from alembic_version").fetchone()
    if row is None or not row[0]:
        raise RestoreValidationError("Versi skema backup tidak diketahui.")
    version = str(row[0])
    try:
        known = _known_revisions()
    except Exception as exc:
        raise RestoreValidationError(
            "Versi skema aplikasi tidak dapat dibaca; restore dibatalkan."
        ) from exc
    if version not in known:
        raise RestoreValidationError(
            "Backup dibuat oleh versi aplikasi yang lebih baru. Perbarui aplikasi "
            "terlebih dahulu; versi lama tidak dapat menurunkan skema."
        )


def validate_database(path: Path) -> None:
    """Pastikan berkas adalah backup SMP yang utuh dan bisa dibuka aplikasi ini."""
    if not path.is_file():
        raise RestoreValidationError("Berkas backup tidak ditemukan.")
    try:
        if path.stat().st_size == 0:
            raise RestoreValidationError("Berkas backup kosong.")
    except OSError as exc:
        raise RestoreValidationError("Berkas backup tidak dapat dibaca.") from exc

    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        raise RestoreValidationError(
            "Berkas tidak dapat dibuka sebagai basis data SQLite."
        ) from exc
    try:
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()
        except sqlite3.DatabaseError as exc:
            raise RestoreValidationError(
                "Berkas bukan basis data SQLite yang valid."
            ) from exc
        if not integrity or str(integrity[0]).lower() != "ok":
            raise RestoreValidationError(
                "Basis data di berkas itu rusak (pemeriksaan integritas gagal)."
            )
        names = {
            str(row[0])
            for row in conn.execute(
                "select name from sqlite_master where type = 'table'"
            )
        }
        missing = REQUIRED_TABLES - names
        if missing:
            daftar = ", ".join(sorted(missing)[:3])
            raise RestoreValidationError(
                f"Berkas ini bukan backup SMP: tabel {daftar} tidak ada."
            )
        _check_schema_version(conn)
    finally:
        conn.close()


def pending(settings: Settings) -> PendingRestore | None:
    stage = _stage_dir(settings)
    if not (stage / PENDING_FILE_NAME).is_file():
        return None
    meta = _read_json(stage / PENDING_META_NAME)
    source = meta.get("source")
    created = _parse_time(meta.get("staged_at"))
    return PendingRestore(
        source=source if isinstance(source, str) else "tidak diketahui",
        created_label=_label(created) if created else "—",
    )


def stage_restore(settings: Settings, name: str) -> PendingRestore:
    """Validasi backup terpilih lalu tandai untuk diterapkan saat start berikutnya."""
    if not _SAFE_NAME.match(name):
        raise RestoreValidationError("Nama berkas backup tidak valid.")
    folder = settings.backups_dir
    source = folder / name
    if not source.is_file() or source.resolve().parent != folder.resolve():
        raise RestoreValidationError("Berkas backup tidak ditemukan.")
    if not name.startswith(RESTORABLE_PREFIXES):
        raise RestoreValidationError(
            "Berkas ini bukan backup yang dibuat aplikasi. Pilih berkas dengan "
            "awalan manual- atau pre-restore-."
        )
    # Salinan mentah basis data WAL kehilangan transaksi terbaru bila berkas -wal
    # tidak ikut tersalin; tolak daripada memulihkan data yang tampak lebih lama.
    if source.with_name(source.name + "-wal").exists():
        raise RestoreValidationError(
            "Berkas ini disalin saat aplikasi masih berjalan sehingga bagian "
            "terbarunya tertinggal. Buat backup dari halaman ini."
        )
    validate_database(source)

    stage = _stage_dir(settings)
    stage.mkdir(parents=True, exist_ok=True)
    staged = stage / PENDING_FILE_NAME
    temp = staged.with_name(staged.name + ".tmp")
    try:
        shutil.copyfile(source, temp)
        validate_database(temp)
        if staged.exists():
            staged.unlink()
        temp.replace(staged)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise BackupError(f"Berkas backup tidak dapat disalin: {exc}") from exc
    meta = {"source": source.name, "staged_at": datetime.now(UTC).isoformat()}
    (stage / PENDING_META_NAME).write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return PendingRestore(
        source=source.name,
        created_label=_label(datetime.now()),
    )


def cancel_pending(settings: Settings) -> bool:
    stage = _stage_dir(settings)
    removed = False
    for path in (stage / PENDING_FILE_NAME, stage / PENDING_META_NAME):
        if path.exists():
            path.unlink(missing_ok=True)
            removed = True
    return removed


def last_result(settings: Settings) -> RestoreResult | None:
    raw = _read_json(_stage_dir(settings) / RESULT_FILE_NAME)
    message = raw.get("message")
    if not isinstance(message, str):
        return None
    created = _parse_time(raw.get("at"))
    return RestoreResult(
        ok=bool(raw.get("ok")),
        message=message,
        created_label=_label(created) if created else "—",
    )


def _unlink(path: Path) -> None:
    """Hapus berkas bila ada. Berkas yang sedang dibuka proses lain diabaikan."""
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _settle(
    settings: Settings, ok: bool, message: str, staged: Path | None
) -> RestoreResult:
    """Catat hasil restore. Pembukuan ini tidak boleh menggagalkan start."""
    stage = _stage_dir(settings)
    if ok:
        for path in (stage / PENDING_FILE_NAME, stage / PENDING_META_NAME):
            _unlink(path)
    else:
        failed_dir = stage / "failed"
        try:
            failed_dir.mkdir(parents=True, exist_ok=True)
            if staged is not None and staged.exists():
                staged.replace(failed_dir / f"{_stamp()}-{PENDING_FILE_NAME}")
        except OSError:
            pass
        _unlink(stage / PENDING_META_NAME)
    now = datetime.now()
    try:
        (stage / RESULT_FILE_NAME).write_text(
            json.dumps(
                {"ok": ok, "message": message, "at": now.astimezone(UTC).isoformat()},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    except OSError:
        pass
    return RestoreResult(ok=ok, message=message, created_label=_label(now))


def apply_pending_restore(
    settings: Settings, log: logging.Logger
) -> RestoreResult | None:
    """Terapkan restore tertunda. Dipanggil sebelum migrasi dan sebelum engine.

    Semua kegagalan berakhir dengan basis data lama tetap dipakai; aplikasi
    tidak boleh gagal start karena berkas restore yang buruk.
    """
    try:
        return _apply_pending_restore(settings, log)
    except Exception:
        log.exception("restore tertunda tidak dapat diproses; data lama tetap dipakai")
        return None


def _apply_pending_restore(
    settings: Settings, log: logging.Logger
) -> RestoreResult | None:
    staged_info = pending(settings)
    if staged_info is None:
        return None
    stage = _stage_dir(settings)
    staged = stage / PENDING_FILE_NAME
    target = settings.sqlite_path
    if target is None:
        return _settle(
            settings,
            False,
            "Restore hanya tersedia untuk basis data SQLite.",
            staged,
        )

    safety: Path | None = None
    replaced = False
    try:
        validate_database(staged)
        if target.exists():
            safety = backup_sqlite(
                target, settings.backups_dir / f"{RESTORE_BACKUP_PREFIX}{_stamp()}.db"
            )
            validate_database(safety)
        remove_sqlite_sidecars(target)
        replaced = True
        restore_sqlite(staged, target)
        remove_sqlite_sidecars(target)
        validate_database(target)
    except Exception as exc:
        log.exception("restore basis data gagal")
        rollback_failed = False
        if replaced and safety is not None:
            try:
                remove_sqlite_sidecars(target)
                restore_sqlite(safety, target)
                log.info("basis data lama dipulihkan dari %s", safety)
            except Exception:
                rollback_failed = True
                log.exception("pemulihan darurat gagal; gunakan %s", safety)
        message = str(exc) or exc.__class__.__name__
        if rollback_failed:
            salinan = safety.name if safety is not None else "backup terakhir"
            message = (
                "penggantian berkas gagal dan pemulihan otomatis juga gagal. "
                f"Pulihkan manual dari berkas {salinan} di folder backup. {message}"
            )
        elif replaced:
            message = f"{message}. Data lama sudah dikembalikan"
        return _settle(settings, False, f"Restore gagal: {message}", staged)

    try:
        prune_backups(settings.backups_dir, keep=3, prefix=RESTORE_BACKUP_PREFIX)
    except OSError:
        log.warning("retensi backup pra-restore gagal dijalankan", exc_info=True)
    return _settle(
        settings,
        True,
        f"Basis data dipulihkan dari {staged_info.source}. Silakan masuk kembali.",
        staged,
    )
