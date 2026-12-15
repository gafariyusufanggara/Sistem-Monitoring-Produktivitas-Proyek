from __future__ import annotations

import json
import re
import time
import unicodedata
from dataclasses import replace
from pathlib import Path

from sqlalchemy import Engine

from smp.config import Settings, pointer_path

MOVE_ATTEMPTS = 10
MOVE_DELAY_SECONDS = 0.15


def slugify(name: str) -> str:
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:80].strip("-") or "proyek"


def target_database(data_dir: Path, project_name: str) -> Path:
    base = slugify(project_name)
    candidate = data_dir / f"{base}.db"
    counter = 2
    while candidate.exists():
        candidate = data_dir / f"{base}-{counter}.db"
        counter += 1
    return candidate


def _move(src: Path, dst: Path) -> None:
    for attempt in range(MOVE_ATTEMPTS):
        try:
            src.replace(dst)
            return
        except PermissionError:
            if attempt == MOVE_ATTEMPTS - 1:
                raise
            time.sleep(MOVE_DELAY_SECONDS)


def _write_pointer(data_dir: Path, database: Path, project_name: str) -> None:
    pointer = pointer_path(data_dir)
    temp = pointer.with_name(pointer.name + ".tmp")
    temp.write_text(
        json.dumps(
            {"database": database.name, "project": project_name.strip()},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    temp.replace(pointer)


def activate_project_database(
    settings: Settings, project_name: str, eng: Engine
) -> Settings:
    current = settings.sqlite_path
    if current is None or not current.exists():
        return settings
    target = target_database(settings.data_dir, project_name)
    if target.resolve() == current.resolve():
        _write_pointer(settings.data_dir, target, project_name)
        return settings
    eng.dispose()
    for suffix in ("", "-wal", "-shm"):
        source = current.with_name(current.name + suffix)
        if source.exists():
            _move(source, target.with_name(target.name + suffix))
    _write_pointer(settings.data_dir, target, project_name)
    return replace(settings, database_url=f"sqlite:///{target.as_posix()}")
