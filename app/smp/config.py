from __future__ import annotations

import json
import os
import secrets
import sys
from dataclasses import dataclass
from pathlib import Path


def runtime_root() -> Path:
    """Folder runtime: folder .exe saat dibekukan, folder proyek saat dari sumber.

    Saat dibekukan, ``__file__`` menunjuk folder _internal, jadi data tidak boleh
    dihitung dari situ.
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


APP_ROOT = runtime_root()
DATA_DIR_NAME = "data"
DB_POINTER_NAME = "database.json"
BOOTSTRAP_DB_NAME = "smp.db"
ENV_FILE_NAME = ".env"


@dataclass(frozen=True)
class Settings:
    data_dir: Path
    database_url: str
    host: str
    port: int

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def sqlite_path(self) -> Path | None:
        prefix = "sqlite:///"
        if not self.database_url.startswith(prefix):
            return None
        return Path(self.database_url[len(prefix) :])


def default_data_dir() -> Path:
    return APP_ROOT / DATA_DIR_NAME


def pointer_path(data_dir: Path) -> Path:
    return data_dir / DB_POINTER_NAME


def database_filename(data_dir: Path) -> str:
    path = pointer_path(data_dir)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return BOOTSTRAP_DB_NAME
    name = raw.get("database") if isinstance(raw, dict) else None
    if isinstance(name, str) and name.endswith(".db") and Path(name).name == name:
        return name
    return BOOTSTRAP_DB_NAME


def load_dotenv(path: Path | None = None) -> None:
    """Baca `.env` di root app bila ada. Variabel environment menang."""
    file = path or APP_ROOT / ENV_FILE_NAME
    try:
        lines = file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def is_development() -> bool:
    return os.environ.get("SMP_PHASE", "production").strip().lower() == "development"


def load_settings() -> Settings:
    load_dotenv()
    raw_dir = os.environ.get("SMP_DATA_DIR")
    data_dir = Path(raw_dir).expanduser().resolve() if raw_dir else default_data_dir()
    database_url = (
        os.environ.get("DATABASE_URL")
        or f"sqlite:///{(data_dir / database_filename(data_dir)).as_posix()}"
    )
    host = os.environ.get("SMP_HOST", "127.0.0.1")
    port = int(os.environ.get("SMP_PORT", "8000"))
    return Settings(data_dir=data_dir, database_url=database_url, host=host, port=port)


def load_secret_key(data_dir: Path) -> str:
    path = data_dir / "secret.key"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    data_dir.mkdir(parents=True, exist_ok=True)
    key = secrets.token_hex(32)
    path.write_text(key, encoding="utf-8")
    return key
