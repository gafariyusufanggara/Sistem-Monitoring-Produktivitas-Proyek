"""Controller halaman Sistem: backup manual dan restore basis data."""

from __future__ import annotations

import logging
import os
import sys

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from smp.config import Settings
from smp.services.auth import role_required, verify_csrf
from smp.services.backup import (
    CONFIRM_WORD,
    BackupError,
    RestoreValidationError,
    backups,
    cancel_pending,
    create_backup,
    database_info,
    last_result,
    pending,
    stage_restore,
)

bp = Blueprint("system", __name__)
log = logging.getLogger("smp")


def _settings() -> Settings:
    return current_app.config["SMP_SETTINGS"]


def _render(*, toast: str = "", toast_kind: str = "warning") -> str:
    settings = _settings()
    return render_template(
        "main/system.html",
        nav_active="system",
        page_title="Backup & Restore",
        info=database_info(settings),
        backups=backups(settings),
        pending=pending(settings),
        last=last_result(settings),
        sqlite_available=settings.sqlite_path is not None,
        confirm_word=CONFIRM_WORD,
        toast=toast,
        toast_kind=toast_kind,
    )


@bp.get("/sistem")
@role_required("ADMIN")
def page():
    return _render()


@bp.post("/sistem/backup")
@role_required("ADMIN")
def backup_now():
    verify_csrf()
    try:
        item = create_backup(_settings())
    except BackupError as exc:
        log.warning("backup manual gagal: %s", exc)
        return _render(toast=str(exc)), 409
    log.info("backup manual dibuat: %s", item.name)
    flash(f"Backup dibuat: {item.name}", "success")
    return redirect(url_for("system.page"))


@bp.post("/sistem/restore")
@role_required("ADMIN")
def restore():
    verify_csrf()
    name = request.form.get("name", "").strip()
    typed = request.form.get("confirm", "").strip().upper()
    if typed != CONFIRM_WORD:
        return _render(
            toast=f"Ketik {CONFIRM_WORD} untuk mengonfirmasi restore.", toast_kind="error"
        ), 400
    try:
        staged = stage_restore(_settings(), name)
    except RestoreValidationError as exc:
        log.warning("restore ditolak: %s", exc)
        return _render(toast=str(exc), toast_kind="error"), 400
    except BackupError as exc:
        log.warning("restore gagal disiapkan: %s", exc)
        return _render(toast=str(exc), toast_kind="error"), 409
    log.info("restore ditandai: %s", staged.source)
    flash(
        "Restore disiapkan. Tutup jendela aplikasi lalu buka lagi untuk menerapkannya.",
        "success",
    )
    return redirect(url_for("system.page"))


@bp.post("/sistem/restore/batal")
@role_required("ADMIN")
def cancel_restore():
    verify_csrf()
    if cancel_pending(_settings()):
        flash("Restore tertunda dibatalkan. Data tidak berubah.", "success")
    else:
        flash("Tidak ada restore yang menunggu.", "warning")
    return redirect(url_for("system.page"))


@bp.post("/sistem/folder")
@role_required("ADMIN")
def open_folder():
    verify_csrf()
    settings = _settings()
    if sys.platform != "win32":
        flash(f"Folder data: {settings.data_dir}", "warning")
        return redirect(url_for("system.page"))
    try:
        os.startfile(str(settings.data_dir))  # type: ignore[attr-defined]
    except OSError as exc:
        log.warning("folder data tidak dapat dibuka: %s", exc)
        flash(f"Folder tidak dapat dibuka. Path: {settings.data_dir}", "error")
    return redirect(url_for("system.page"))
