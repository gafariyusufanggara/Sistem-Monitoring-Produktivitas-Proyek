"""Kunci satu-instance per folder data.

Restore diterapkan saat aplikasi start. Bila proses kedua ikut start pada folder
data yang sama (misalnya jendela pertama memakai port lain karena port bawaan
sedang dipakai aplikasi lain), proses kedua bisa membuang berkas WAL milik
proses pertama lalu menimpa basis datanya. Kunci eksklusif di berkas temp
mencegah itu: proses kedua berhenti dengan pesan yang bisa dibaca pengguna.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import IO

from smp.config import Settings


class InstanceLockError(RuntimeError):
    """Folder data sedang dipakai proses SMP lain."""

    def __init__(self, port: int | None = None) -> None:
        self.port = port
        super().__init__(
            "Folder data ini sedang dipakai aplikasi SMP lain. "
            "Gunakan jendela aplikasi yang sudah terbuka, atau tutup dulu "
            "aplikasi itu sebelum membuka yang baru."
        )


# Kunci dipegang selama umur proses; dicatat per berkas kunci supaya create_app
# yang dipanggil berulang dalam satu proses (tes, preview) tidak saling kunci.
_HELD: dict[str, IO[bytes]] = {}


def lock_path(settings: Settings) -> Path:
    """Berkas kunci di folder temp: tidak mengotori folder data pengguna."""
    digest = hashlib.sha256(
        str(settings.data_dir.resolve()).encode("utf-8")
    ).hexdigest()
    return Path(tempfile.gettempdir()) / f"smp-instance-{digest[:16]}.lock"


def _try_lock(handle: IO[bytes]) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(  # type: ignore[attr-defined]
                handle.fileno(),
                fcntl.LOCK_EX | fcntl.LOCK_NB,  # type: ignore[attr-defined]
            )
    except OSError:
        return False
    return True


def _port_file(path: Path) -> Path:
    """Berkas pendamping: port proses pemegang kunci.

    Terpisah dari berkas kunci karena kunci menahan baca-tulis, sehingga proses
    kedua tidak bisa membaca isinya.
    """
    return path.with_suffix(".port")


def _read_port(path: Path) -> int | None:
    try:
        text = _port_file(path).read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return int(text) if text.isdigit() else None


def acquire(settings: Settings) -> Path:
    """Ambil kunci folder data untuk umur proses.

    Aman dipanggil berulang dalam satu proses. Melempar `InstanceLockError`
    bila proses lain sudah memegang folder data yang sama.
    """
    path = lock_path(settings)
    key = str(path)
    if key in _HELD:
        return path
    handle = path.open("a+b")
    if not _try_lock(handle):
        handle.close()
        raise InstanceLockError(_read_port(path))
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()).encode())
    handle.flush()
    _HELD[key] = handle
    try:
        _port_file(path).write_text(str(settings.port), encoding="utf-8")
    except OSError:
        pass
    return path
