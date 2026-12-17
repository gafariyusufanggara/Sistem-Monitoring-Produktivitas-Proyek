from __future__ import annotations

import logging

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
from smp.services.catalog import (
    CatalogLockedError,
    CatalogValidationError,
    delete_team,
    delete_type,
    is_locked,
    save_team,
    save_type,
    team_rows,
    type_options,
    type_rows,
)

bp = Blueprint("catalog", __name__)
log = logging.getLogger("smp")

LOCKED_MESSAGE = "Baseline terkunci. Buka kunci untuk mengubah data."


def initials(name: str) -> str:
    parts = [p for p in name.replace("-", " ").split() if p]
    if not parts:
        return "?"
    first = parts[0][0]
    second = parts[1][0] if len(parts) > 1 else ""
    return (first + second).upper()


def _context(
    s: Session,
    *,
    panel: str = "Teams",
    modal: str = "",
    editing_id: int | None = None,
    form: dict[str, str] | None = None,
    errors: dict[str, str] | None = None,
    toast: str = "",
    toast_kind: str = "warning",
) -> dict[str, object]:
    teams = team_rows(s)
    types = type_rows(s)
    active = [t for t in teams if t.status == "ACTIVE"]
    inactive = [t for t in teams if t.status != "ACTIVE"]
    allocated = [t for t in teams if t.allocation_count]
    used_types = [t for t in types if t.item_count]
    return {
        "nav_active": "catalog",
        "page_title": "Tim & Item Pekerjaan",
        "panel": panel,
        "locked": is_locked(s),
        "teams": teams,
        "types": types,
        "type_options": type_options(s),
        "catalog_json": {
            "teams": [
                {
                    "id": t.id,
                    "code": t.code,
                    "name": t.name,
                    "headcount": t.headcount,
                    "status": t.status,
                    "primaryTypeId": t.primary_type_id,
                    "allocationCount": t.allocation_count,
                    "workDays": t.work_days,
                }
                for t in teams
            ],
            "types": [
                {
                    "id": w.id,
                    "code": w.code,
                    "name": w.name,
                    "uom": w.uom,
                    "itemCount": w.item_count,
                    "teamCount": w.team_count,
                }
                for w in types
            ],
            "teamUpdateBase": url_for("catalog.update_team", team_id=0),
            "teamDeleteBase": url_for("catalog.remove_team", team_id=0),
            "teamCreateUrl": url_for("catalog.create_team"),
            "typeUpdateBase": url_for("catalog.update_type", type_id=0),
            "typeDeleteBase": url_for("catalog.remove_type", type_id=0),
            "typeCreateUrl": url_for("catalog.create_type"),
            "typeCount": len(types),
        },
        "stats": {
            "active_teams": len(active),
            "inactive_teams": len(inactive),
            "active_people": sum(t.headcount for t in active),
            "types": len(types),
            "used_types": len(used_types),
            "allocated_teams": len(allocated),
            "allocated_percent": round(len(allocated) / len(teams) * 100)
            if teams
            else 0,
        },
        "initials": initials,
        "modal": modal,
        "editing_id": editing_id,
        "form": form or {},
        "errors": errors or {},
        "toast": toast,
        "toast_kind": toast_kind,
    }


@bp.get("/catalog")
@login_required
def page():
    panel = request.args.get("panel", "")
    with Session(engine()) as s:
        context = _context(s, panel="Types" if panel == "Types" else "Teams")
    return render_template("main/catalog.html", **context)


def _team_payload() -> dict[str, str]:
    if "work_day" in request.form:
        selected = set(request.form.getlist("work_day"))
        work_days = "".join("1" if str(index) in selected else "0" for index in range(7))
    else:
        work_days = "1111110"
    return {
        "code": request.form.get("code", "").strip(),
        "name": request.form.get("name", "").strip(),
        "headcount": request.form.get("headcount", "").strip(),
        "primary_type_id": request.form.get("primary_type_id", "").strip(),
        "status": request.form.get("status", "ACTIVE").strip(),
        "work_days": work_days,
    }


def _type_payload() -> dict[str, str]:
    return {
        "code": request.form.get("code", "").strip(),
        "name": request.form.get("name", "").strip(),
        "uom": request.form.get("uom", "").strip(),
    }


@bp.post("/catalog/teams")
@login_required
def create_team():
    verify_csrf()
    payload = _team_payload()
    with Session(engine()) as s:
        try:
            save_team(
                s,
                team_id=None,
                code=payload["code"],
                name=payload["name"],
                headcount=payload["headcount"],
                primary_type_id=payload["primary_type_id"],
                status=payload["status"],
                work_days=payload["work_days"],
            )
        except CatalogLockedError:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(s, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except CatalogValidationError as exc:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(s, modal="team", form=payload, errors=exc.errors),
                ),
                400,
            )
    flash("Tim disimpan.", "success")
    return redirect(url_for("catalog.page"))


@bp.post("/catalog/teams/<int:team_id>")
@login_required
def update_team(team_id: int):
    verify_csrf()
    payload = _team_payload()
    with Session(engine()) as s:
        try:
            save_team(
                s,
                team_id=team_id,
                code=payload["code"],
                name=payload["name"],
                headcount=payload["headcount"],
                primary_type_id=payload["primary_type_id"],
                status=payload["status"],
                work_days=payload["work_days"],
            )
        except CatalogLockedError:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(s, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except CatalogValidationError as exc:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(
                        s,
                        modal="team",
                        editing_id=team_id,
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Tim disimpan.", "success")
    return redirect(url_for("catalog.page"))


@bp.post("/catalog/teams/<int:team_id>/delete")
@login_required
def remove_team(team_id: int):
    verify_csrf()
    with Session(engine()) as s:
        try:
            delete_team(s, team_id)
        except CatalogLockedError:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(s, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except CatalogValidationError as exc:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(
                        s,
                        toast=exc.errors.get("team", "Tim tidak dapat dihapus."),
                    ),
                ),
                400,
            )
    flash("Tim dihapus.", "success")
    return redirect(url_for("catalog.page"))


def _begin_type_write(s: Session) -> None:
    # Serialize the baseline check and mutation with other SQLite writers.
    connection = s.connection()
    if connection.dialect.name == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")


@bp.post("/catalog/types")
@login_required
def create_type():
    verify_csrf()
    payload = _type_payload()
    with Session(engine()) as s:
        _begin_type_write(s)
        try:
            save_type(s, type_id=None, code=payload["code"], name=payload["name"], uom=payload["uom"])
        except CatalogLockedError:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(s, panel="Types", toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except CatalogValidationError as exc:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(
                        s,
                        panel="Types",
                        modal="type",
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Jenis item pekerjaan disimpan.", "success")
    return redirect(url_for("catalog.page", panel="Types"))


@bp.post("/catalog/types/<int:type_id>")
@login_required
def update_type(type_id: int):
    verify_csrf()
    payload = _type_payload()
    with Session(engine()) as s:
        _begin_type_write(s)
        try:
            save_type(s, type_id=type_id, code=payload["code"], name=payload["name"], uom=payload["uom"])
        except LookupError:
            abort(404)
        except CatalogLockedError:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(s, panel="Types", toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except CatalogValidationError as exc:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(
                        s,
                        panel="Types",
                        modal="type",
                        editing_id=type_id,
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Jenis item pekerjaan disimpan.", "success")
    return redirect(url_for("catalog.page", panel="Types"))


@bp.post("/catalog/types/<int:type_id>/delete")
@login_required
def remove_type(type_id: int):
    verify_csrf()
    with Session(engine()) as s:
        _begin_type_write(s)
        try:
            delete_type(s, type_id)
        except CatalogLockedError:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(s, panel="Types", toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except CatalogValidationError as exc:
            return (
                render_template(
                    "main/catalog.html",
                    **_context(
                        s,
                        panel="Types",
                        toast=exc.errors.get("type", "Jenis item pekerjaan tidak dapat dihapus."),
                    ),
                ),
                400,
            )
    flash("Jenis item pekerjaan dihapus.", "success")
    return redirect(url_for("catalog.page", panel="Types"))
