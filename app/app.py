"""Aplikasi SMP — titik masuk untuk dobel-klik.

Menjalankan: `python app.py` atau klik dua kali berkas ini.
- Menjalankan migrasi dan server waitress di 127.0.0.1.
- Membuka browser default setelah server siap.
- Bila dobel-klik memakai Python sistem tanpa dependensi, skrip menjalankan
  ulang dirinya dengan `.venv` di folder yang sama.
- Bila server SMP sudah berjalan di port yang sama, browser dibuka tanpa
  menjalankan server kedua. Bila port dipakai aplikasi lain, port bebas dicari.
- Jendela terminal tidak langsung tertutup saat ada galat.
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
IS_REEXECUTED = os.environ.get("SMP_APP_REEXEC") == "1"
IS_FROZEN = getattr(sys, "frozen", False)


def _running_in_project_venv() -> bool:
    try:
        return Path(sys.executable).resolve() == VENV_PYTHON.resolve()
    except OSError:
        return False


def _ensure_project_python() -> None:
    """Re-exec with the project venv when double-clicked with system Python."""
    if IS_FROZEN or IS_REEXECUTED or _running_in_project_venv():
        return
    if not VENV_PYTHON.exists():
        return
    env = os.environ.copy()
    env["SMP_APP_REEXEC"] = "1"
    result = subprocess.run(
        [str(VENV_PYTHON), str(Path(__file__).resolve()), *sys.argv[1:]],
        check=False,
        env=env,
    )
    raise SystemExit(result.returncode)


def _smp_is_running(host: str, port: int) -> bool:
    """True only when the process on this port is SMP itself."""
    try:
        with urllib.request.urlopen(
            f"http://{host}:{port}/health", timeout=0.6
        ) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return resp.status == 200 and payload.get("status") == "ok"
    except (OSError, ValueError, urllib.error.URLError):
        return False


def _port_is_free(host: str, port: int) -> bool:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind((host, port))
            return True
    except OSError:
        return False


def _find_free_port(host: str, start: int, attempts: int = 20) -> int:
    for port in range(start, start + attempts):
        if _port_is_free(host, port):
            return port
    raise OSError(f"tidak ada port bebas pada {host}:{start}-{start + attempts - 1}")


def _pause_if_interactive() -> None:
    """Keep the console window open after a failure so the message is readable."""
    if IS_REEXECUTED or not sys.stdin or not sys.stdin.isatty():
        return
    try:
        input("Tekan Enter untuk menutup jendela ini...")
    except EOFError:
        pass


def _run() -> int:
    _ensure_project_python()

    import threading
    import webbrowser

    from smp import create_app
    from smp.config import load_settings
    from smp.services.instance import InstanceLockError

    settings = load_settings()
    url = f"http://{settings.host}:{settings.port}/"

    if _smp_is_running(settings.host, settings.port):
        print(f"SMP sudah berjalan di {url}")
        webbrowser.open(url)
        return 0

    if not _port_is_free(settings.host, settings.port):
        new_port = _find_free_port(settings.host, settings.port + 1)
        print(f"Port {settings.port} dipakai aplikasi lain; memakai port {new_port}.")
        settings = replace(settings, port=new_port)
        url = f"http://{settings.host}:{settings.port}/"

    try:
        app = create_app(settings)
    except InstanceLockError as exc:
        # Jendela lain sudah memakai folder data ini (mungkin di port lain).
        running = f"http://{settings.host}:{exc.port}/" if exc.port else url
        print(f"SMP sudah berjalan: {running}")
        print("Gunakan jendela yang sudah terbuka.")
        webbrowser.open(running)
        return 0

    from waitress import serve

    print(f"SMP berjalan di {url}")
    print(f"Data: {settings.data_dir}")
    print("Tutup jendela ini atau tekan Ctrl+C untuk menghentikan server.")
    threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    serve(app, host=settings.host, port=settings.port)
    return 0


def main() -> int:
    try:
        return _run()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")
        return 0
    except Exception as exc:  # noqa: BLE001 - launcher must always explain itself
        print("\nSMP gagal dijalankan.")
        print(f"{type(exc).__name__}: {exc}")
        import traceback

        traceback.print_exc()
        _pause_if_interactive()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
