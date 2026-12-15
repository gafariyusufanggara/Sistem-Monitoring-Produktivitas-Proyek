"""Controller auth: setup awal, login, logout, dan gerbang sesi."""

from __future__ import annotations

import io
import logging
import time
from urllib.parse import urlsplit

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from werkzeug.security import check_password_hash

from smp.config import Settings
from smp.database import make_engine
from smp.models import User
from smp.services.areaplan import area_plan_view
from smp.services.auth import (
    SetupClosedError,
    create_first_admin,
    engine,
    login_required,
    password_required,
    validate_setup,
    verify_csrf,
)
from smp.services.dashboard import dashboard_view
from smp.services.productivity import productivity_view
from smp.services.progress import progress_view
from smp.services.project_db import activate_project_database
from smp.services.report_excel import MIME as XLSX_MIME
from smp.services.report_excel import export_workbook
from smp.services.workplan import workplan_view

bp = Blueprint("web", __name__)
log = logging.getLogger("smp")


def _safe_next(target: str | None) -> str:
    if not target:
        return url_for("web.home")
    parts = urlsplit(target)
    if (
        parts.scheme
        or parts.netloc
        or not target.startswith("/")
        or target.startswith("//")
    ):
        return url_for("web.home")
    return target


@bp.get("/setup")
def setup_form():
    return render_template("auth/setup.html", errors={}, values={})


@bp.post("/setup")
def setup_submit():
    verify_csrf()
    values = {
        "project_name": request.form.get("project_name", "").strip(),
        "email": request.form.get("email", "").strip(),
    }
    password = request.form.get("password", "")
    errors = validate_setup(values["project_name"], values["email"], password)
    if errors:
        return render_template("auth/setup.html", errors=errors, values=values), 400
    try:
        create_first_admin(engine(), values["project_name"], values["email"], password)
    except SetupClosedError:
        abort(404)
    settings: Settings = current_app.config["SMP_SETTINGS"]
    try:
        updated = activate_project_database(settings, values["project_name"], engine())
    except OSError:
        log.exception("gagal memindahkan basis data ke nama proyek")
    else:
        if updated.database_url != settings.database_url:
            current_app.extensions["smp_engine"] = make_engine(updated.database_url)
            current_app.config["SMP_SETTINGS"] = updated
            log.info("basis data proyek: %s", updated.sqlite_path)
    log.info("akun Admin pertama dibuat")
    flash("Akun Admin dibuat. Silakan masuk.", "success")
    return redirect(url_for("web.login_form"))


@bp.get("/login")
def login_form():
    return render_template("auth/login.html", error=None, email="")


@bp.post("/login")
def login_submit():
    verify_csrf()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    if not email or (not password and password_required()):
        return render_template(
            "auth/login.html", error="Isi surel dan kata sandi.", email=email
        ), 400
    with Session(engine(), expire_on_commit=False) as s:
        user = s.scalar(select(User).where(func.lower(User.email) == email))
    if (
        user is None
        or user.is_active != 1
        or (password_required() and not check_password_hash(user.password_hash, password))
    ):
        log.info("login gagal")
        return render_template(
            "auth/login.html", error="Email atau kata sandi salah.", email=email
        ), 401
    user_id = user.id
    session.clear()
    session.permanent = True
    session["user_id"] = user_id
    session["auth_at"] = time.time()
    log.info("login berhasil")
    return redirect(_safe_next(request.args.get("next")))


@bp.post("/logout")
def logout():
    verify_csrf()
    session.clear()
    flash("Anda sudah keluar.", "success")
    return redirect(url_for("web.login_form"))


@bp.get("/")
@login_required
def home():
    with Session(engine()) as s:
        view = dashboard_view(s)
    return render_template(
        "main/dashboard.html",
        nav_active="dashboard",
        page_title="Dashboard",
        view=view,
    )


@bp.get("/progress")
@login_required
def progress():
    raw_area = request.args.get("area", "")
    area_id = int(raw_area) if raw_area.isdigit() else None
    granularity = request.args.get("gran", "WEEKLY").upper()
    with Session(engine()) as s:
        view = progress_view(s, area_id=area_id, granularity=granularity)
    return render_template(
        "main/progress.html",
        nav_active="progress",
        page_title="Rencana Progress",
        view=view,
    )


@bp.get("/work-plan")
@login_required
def work_plan():
    raw_area = request.args.get("area", "")
    raw_team = request.args.get("team", "")
    with Session(engine()) as s:
        view = workplan_view(
            s,
            area_id=int(raw_area) if raw_area.isdigit() else None,
            team_id=int(raw_team) if raw_team.isdigit() else None,
            view=request.args.get("view", "FLOW").upper(),
        )
    return render_template(
        "main/work_plan.html",
        nav_active="work_plan",
        page_title="Rencana Kerja",
        view=view,
    )


@bp.get("/reports/excel")
@login_required
def export_excel():
    raw_area = request.args.get("area", "")
    with Session(engine()) as s:
        filename, payload = export_workbook(
            s, area_id=int(raw_area) if raw_area.isdigit() else None
        )
    return send_file(
        io.BytesIO(payload),
        mimetype=XLSX_MIME,
        as_attachment=True,
        download_name=filename,
    )


@bp.get("/area-plan")
@login_required
def area_plan():
    raw_area = request.args.get("area", "")
    with Session(engine()) as s:
        view = area_plan_view(
            s, area_id=int(raw_area) if raw_area.isdigit() else None
        )
    return render_template(
        "main/area_plan.html",
        nav_active="area_plan",
        page_title="Rencana Area",
        view=view,
    )


@bp.get("/productivity")
@login_required
def productivity():
    raw_area = request.args.get("area", "")
    with Session(engine()) as s:
        view = productivity_view(
            s,
            area_id=int(raw_area) if raw_area.isdigit() else None,
            granularity=request.args.get("gran", "WEEKLY").upper(),
            period=request.args.get("period") or None,
        )
    return render_template(
        "main/productivity.html",
        nav_active="productivity",
        page_title="Rencana Produktivitas",
        view=view,
    )
