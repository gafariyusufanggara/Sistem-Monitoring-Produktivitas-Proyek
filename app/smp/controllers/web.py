"""Controller auth: setup awal, login, logout, dan gerbang sesi."""

from __future__ import annotations

import io
import logging
import time
from datetime import date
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
from smp.services.daily_progress import (
    delete_entry,
    parse_day,
    progress_input_view,
    save_entry,
)
from smp.services.dashboard import dashboard_view
from smp.services.planning import PlanningLockedError, PlanningValidationError
from smp.services.productivity import productivity_view
from smp.services.progress import progress_view
from smp.services.project_db import activate_project_database
from smp.services.report_excel import MIME as XLSX_MIME
from smp.services.report_excel import export_workbook
from smp.services.timeline import (
    clear_baseline,
    delete_dependency,
    save_baseline,
    save_dependency,
    timeline_view,
)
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


# ---------------------------------------------------------------------------
# Timeline (P1) + ketergantungan item (P3)
# ---------------------------------------------------------------------------
LOCKED_MESSAGE = (
    "Baseline terkunci. Buka kunci di Area & Pekerjaan untuk mengubah jadwal."
)


def _area_param(value: str | None) -> int | None:
    return int(value) if value and value.isdigit() else None


# Keep the two deferred modules and their write routes unavailable together.
@bp.before_request
def _guard_deferred_pages() -> None:
    if not current_app.config["SMP_ENABLE_DEFERRED_PAGES"] and request.endpoint in {
        "web.timeline",
        "web.timeline_save_baseline",
        "web.timeline_clear_baseline",
        "web.timeline_add_dependency",
        "web.timeline_delete_dependency",
        "web.daily_progress",
        "web.daily_progress_save",
        "web.daily_progress_delete",
    }:
        abort(404)


def _timeline_url(area_id: int | None) -> str:
    if area_id is None:
        return url_for("web.timeline")
    return url_for("web.timeline", area=area_id)


@bp.get("/timeline")
@login_required
def timeline():
    with Session(engine()) as s:
        view = timeline_view(s, area_id=_area_param(request.args.get("area")))
    return render_template(
        "main/timeline.html",
        nav_active="timeline",
        page_title="Timeline Proyek",
        view=view,
    )


@bp.post("/timeline/baseline")
@login_required
def timeline_save_baseline():
    verify_csrf()
    area_id = _area_param(request.form.get("area"))
    with Session(engine()) as s:
        try:
            count = save_baseline(s)
        except PlanningLockedError:
            flash(LOCKED_MESSAGE, "warning")
        else:
            flash(f"Baseline disimpan untuk {count} item.", "success")
    return redirect(_timeline_url(area_id))


@bp.post("/timeline/baseline/clear")
@login_required
def timeline_clear_baseline():
    verify_csrf()
    area_id = _area_param(request.form.get("area"))
    with Session(engine()) as s:
        try:
            clear_baseline(s)
        except PlanningLockedError:
            flash(LOCKED_MESSAGE, "warning")
        else:
            flash("Baseline dihapus.", "success")
    return redirect(_timeline_url(area_id))


@bp.post("/timeline/dependencies")
@login_required
def timeline_add_dependency():
    verify_csrf()
    area_id = _area_param(request.form.get("area"))
    predecessor = _area_param(request.form.get("predecessor"))
    successor = _area_param(request.form.get("successor"))
    if predecessor is None or successor is None:
        flash("Pilih item pendahulu dan penerus.", "warning")
        return redirect(_timeline_url(area_id))
    raw_lag = request.form.get("lag_days", "0").strip()
    lag_days = int(raw_lag) if raw_lag.isdigit() else 0
    with Session(engine()) as s:
        try:
            save_dependency(
                s,
                predecessor_id=predecessor,
                successor_id=successor,
                dep_type=request.form.get("dep_type", "FS"),
                lag_days=lag_days,
            )
        except PlanningLockedError:
            flash(LOCKED_MESSAGE, "warning")
        except PlanningValidationError as exc:
            flash(next(iter(exc.errors.values()), "Data tidak valid."), "warning")
        else:
            flash("Ketergantungan ditambahkan.", "success")
    return redirect(_timeline_url(area_id))


@bp.post("/timeline/dependencies/<int:dep_id>/delete")
@login_required
def timeline_delete_dependency(dep_id: int):
    verify_csrf()
    area_id = _area_param(request.form.get("area"))
    with Session(engine()) as s:
        try:
            delete_dependency(s, dep_id)
        except PlanningLockedError:
            flash(LOCKED_MESSAGE, "warning")
        except LookupError:
            flash("Ketergantungan tidak ditemukan.", "warning")
        else:
            flash("Ketergantungan dihapus.", "success")
    return redirect(_timeline_url(area_id))


# ---------------------------------------------------------------------------
# Progres harian per tim (P2)
# ---------------------------------------------------------------------------
def _daily_progress_page(
    s: Session,
    *,
    form: dict[str, str] | None = None,
    errors: dict[str, str] | None = None,
    status: int = 200,
):
    view = progress_input_view(s)
    return (
        render_template(
            "main/daily_progress.html",
            nav_active="daily",
            page_title="Progres Harian",
            view=view,
            form=form or {},
            errors=errors or {},
        ),
        status,
    )


@bp.get("/daily-progress")
@login_required
def daily_progress():
    with Session(engine()) as s:
        page, status = _daily_progress_page(s)
    return page, status


@bp.post("/daily-progress")
@login_required
def daily_progress_save():
    verify_csrf()
    values = {
        "item_id": request.form.get("item_id", ""),
        "team_id": request.form.get("team_id", ""),
        "progress_date": request.form.get("progress_date", ""),
        "qty": request.form.get("qty", "").strip(),
        "note": request.form.get("note", "").strip(),
    }
    item_id = _area_param(values["item_id"])
    team_id = _area_param(values["team_id"])
    day = parse_day(values["progress_date"])
    if item_id is None or team_id is None:
        with Session(engine()) as s:
            page, status = _daily_progress_page(
                s,
                form=values,
                errors={"item": "Pilih item dan tim."},
                status=400,
            )
        return page, status
    with Session(engine()) as s:
        try:
            save_entry(
                s,
                item_id=item_id,
                team_id=team_id,
                day=day or date.today(),
                qty=values["qty"],
                note=values["note"],
            )
        except PlanningValidationError as exc:
            page, status = _daily_progress_page(
                s, form=values, errors=exc.errors, status=400
            )
            return page, status
    flash("Realisasi harian disimpan.", "success")
    return redirect(url_for("web.daily_progress"))


@bp.post("/daily-progress/<int:entry_id>/delete")
@login_required
def daily_progress_delete(entry_id: int):
    verify_csrf()
    with Session(engine()) as s:
        try:
            delete_entry(s, entry_id)
        except LookupError:
            flash("Entri realisasi tidak ditemukan.", "warning")
        else:
            flash("Entri realisasi dihapus.", "success")
    return redirect(url_for("web.daily_progress"))
