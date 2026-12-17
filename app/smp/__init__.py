"""SMP — Sistem Monitoring Produktivitas Proyek.

Struktur MVC:
    models/      Model (SQLAlchemy)
    views/       View (template Jinja)
    controllers/ Controller (Blueprint Flask)
    services/    Logika domain dan infrastruktur
"""

from __future__ import annotations

import os
from datetime import timedelta

from flask import Flask, jsonify
from flask.typing import ResponseReturnValue
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp.config import Settings, load_secret_key, load_settings
from smp.controllers.calendar import bp as calendar_bp
from smp.controllers.catalog import bp as catalog_bp
from smp.controllers.cli import register_cli
from smp.controllers.planning import bp as planning_bp
from smp.controllers.system import bp as system_bp
from smp.controllers.web import bp as web_bp
from smp.database import make_engine
from smp.logging_setup import configure_logging
from smp.models import ProjectSettings
from smp.services.auth import install_auth, password_required
from smp.services.backup import apply_pending_restore
from smp.services.instance import acquire as acquire_instance_lock
from smp.services.migrations import run_migrations


def create_app(settings: Settings | None = None) -> Flask:
    settings = settings or load_settings()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    log = configure_logging(settings.logs_dir)
    # Satu folder data hanya boleh dipakai satu proses: restore menghapus berkas
    # WAL, jadi proses kedua bisa merusak basis data proses pertama yang hidup.
    acquire_instance_lock(settings)
    log.info("aplikasi mulai, data=%s", settings.data_dir)
    # Restore tertunda diterapkan sebelum migrasi dan sebelum engine dibuat:
    # pada titik ini tidak ada koneksi yang terbuka ke berkas basis data.
    apply_pending_restore(settings, log)
    run_migrations(settings, log)

    app = Flask(
        __name__,
        template_folder="views",
        static_folder="static",
    )
    app.config.update(
        SECRET_KEY=load_secret_key(settings.data_dir),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
        SMP_SETTINGS=settings,
        SMP_ENABLE_DEFERRED_PAGES=False,
    )
    app.extensions["smp_engine"] = make_engine(settings.database_url)

    app.register_blueprint(web_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(planning_bp)
    app.register_blueprint(system_bp)
    install_auth(app)
    register_cli(app)

    @app.context_processor
    def inject_project_name() -> dict[str, str]:
        with Session(app.extensions["smp_engine"]) as s:
            name = s.scalar(
                select(ProjectSettings.name).where(ProjectSettings.id == 1)
            )
        return {"project_name": name or "SMP"}

    @app.template_filter("idnum")
    def format_id_number(value: object) -> str:
        try:
            number = int(str(value))
        except (TypeError, ValueError):
            return "0"
        return f"{number:,}".replace(",", ".")

    from smp.services.planning import format_scaled

    @app.context_processor
    def inject_auth_mode() -> dict[str, bool]:
        return {"password_required": password_required()}

    @app.template_filter("vol")
    def format_volume(value: object) -> str:
        try:
            return format_scaled(int(str(value)))
        except (TypeError, ValueError):
            return "0"

    @app.template_filter("pct")
    def format_percent(value: object) -> str:
        try:
            return f"{float(str(value)):.2f}".replace(".", ",")
        except (TypeError, ValueError):
            return "0,00"

    _MONTHS_SHORT = (
        "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
        "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
    )

    @app.template_filter("tgl")
    def format_short_date(value: object) -> str:
        from datetime import date as _date

        if isinstance(value, _date):
            return f"{value.day} {_MONTHS_SHORT[value.month - 1]} {value.year}"
        return "—"

    @app.template_filter("tgl_range")
    def format_date_range(start: object, end: object) -> str:
        """Rentang tanggal ringkas: '5–9 Jan 2026', '28 Feb – 3 Mar 2026'."""
        from datetime import date as _date

        if not isinstance(start, _date) or not isinstance(end, _date):
            return "—"
        if start == end:
            return format_short_date(start)
        if (start.year, start.month) == (end.year, end.month):
            return f"{start.day}–{format_short_date(end)}"
        if start.year == end.year:
            return f"{start.day} {_MONTHS_SHORT[start.month - 1]} – {format_short_date(end)}"
        return f"{format_short_date(start)} – {format_short_date(end)}"

    @app.get("/health")
    def health() -> ResponseReturnValue:
        return jsonify(status="ok"), 200

    log.info("aplikasi siap, pid=%s", os.getpid())
    return app
