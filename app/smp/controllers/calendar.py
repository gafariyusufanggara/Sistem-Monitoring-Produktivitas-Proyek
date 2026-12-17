from __future__ import annotations

import logging
from datetime import date

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from sqlalchemy.orm import Session

from smp.services.auth import engine, login_required, verify_csrf
from smp.services.calendar import (
    WEEKDAY_LABELS,
    CalendarLockedError,
    CalendarValidationError,
    calendar_months,
    calendar_year_range,
    clamp_year,
    delete_holiday,
    is_locked,
    save_holiday,
    toggle_saturday,
)

bp = Blueprint("calendar", __name__)
log = logging.getLogger("smp")

LOCKED_MESSAGE = "Baseline terkunci. Buka kunci untuk mengubah kalender."


def _request_year() -> int:
    raw = request.values.get("year", "")
    try:
        year = int(raw)
    except (TypeError, ValueError):
        year = date.today().year
    return clamp_year(year)


def _context(
    s: Session,
    *,
    year: int,
    modal: str = "",
    editing_date: str | None = None,
    form: dict[str, str] | None = None,
    errors: dict[str, str] | None = None,
    toast: str = "",
) -> dict[str, object]:
    first, last = calendar_year_range()
    months = calendar_months(s, year)
    return {
        "nav_active": "calendar",
        "page_title": "Kalender Kerja",
        "locked": is_locked(s),
        "year": year,
        "first_year": first,
        "last_year": last,
        "year_options": list(range(first, last + 1)),
        "months": months,
        "year_holidays": [row for month in months for row in month.holidays],
        "weekdays": WEEKDAY_LABELS,
        "modal": modal,
        "editing_date": editing_date,
        "form": form or {},
        "errors": errors or {},
        "toast": toast,
        "toast_kind": "warning",
    }


@bp.get("/calendar")
@login_required
def page():
    with Session(engine()) as s:
        context = _context(s, year=_request_year())
    return render_template("main/calendar.html", **context)


@bp.post("/calendar/holidays")
@login_required
def create_holiday():
    verify_csrf()
    payload = {
        "date": request.form.get("date", "").strip(),
        "description": request.form.get("description", "").strip(),
    }
    year = _request_year()
    with Session(engine()) as s:
        try:
            saved = save_holiday(
                s,
                original=None,
                day=payload["date"],
                description=payload["description"],
            )
        except CalendarLockedError:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(s, year=year, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except CalendarValidationError as exc:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(
                        s,
                        year=year,
                        modal="holiday",
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Hari libur disimpan. Jadwal dihitung ulang.", "success")
    return redirect(url_for("calendar.page", year=saved.year))


@bp.post("/calendar/holidays/<day>")
@login_required
def update_holiday(day: str):
    verify_csrf()
    payload = {
        "date": request.form.get("date", "").strip(),
        "description": request.form.get("description", "").strip(),
    }
    year = _request_year()
    with Session(engine()) as s:
        try:
            saved = save_holiday(
                s,
                original=day,
                day=payload["date"],
                description=payload["description"],
            )
        except CalendarLockedError:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(s, year=year, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except CalendarValidationError as exc:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(
                        s,
                        year=year,
                        modal="holiday",
                        editing_date=day,
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Hari libur diperbarui.", "success")
    return redirect(url_for("calendar.page", year=saved.year))


@bp.post("/calendar/holidays/<day>/delete")
@login_required
def remove_holiday(day: str):
    verify_csrf()
    year = _request_year()
    with Session(engine()) as s:
        try:
            delete_holiday(s, day)
        except CalendarLockedError:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(s, year=year, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except CalendarValidationError as exc:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(
                        s,
                        year=year,
                        toast=exc.errors.get("date", "Tanggal tidak valid."),
                    ),
                ),
                400,
            )
    flash("Hari libur dihapus. Jadwal dihitung ulang.", "success")
    return redirect(url_for("calendar.page", year=year))


@bp.post("/calendar/saturdays/<day>")
@login_required
def set_saturday(day: str):
    verify_csrf()
    year = _request_year()
    with Session(engine()) as s:
        try:
            off = request.form.get("off")
            if off not in (None, "0", "1"):
                raise CalendarValidationError({"date": "Status Sabtu tidak valid."})
            toggle_saturday(s, day, off=None if off is None else off == "1")
        except CalendarLockedError:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(s, year=year, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except CalendarValidationError as exc:
            return (
                render_template(
                    "main/calendar.html",
                    **_context(
                        s,
                        year=year,
                        toast=exc.errors.get("date", "Sabtu tidak dapat diubah."),
                    ),
                ),
                400,
            )
    flash("Status Sabtu disimpan.", "success")
    return redirect(url_for("calendar.page", year=year))
