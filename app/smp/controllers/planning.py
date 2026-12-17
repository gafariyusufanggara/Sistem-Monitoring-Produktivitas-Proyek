"""Controller Area & Pekerjaan (F06): /planning dan rute mutasinya."""

from __future__ import annotations

import logging
from collections.abc import Mapping

from flask import (
    Blueprint,
    abort,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    url_for,
)
from sqlalchemy.orm import Session

from smp.models import ProjectSettings
from smp.services.auth import csrf_token, engine, login_required, verify_csrf
from smp.services.planning import (
    PlanningLockedError,
    PlanningValidationError,
    delete_area,
    delete_item,
    delete_scope,
    is_locked,
    planning_view,
    preview_item,
    save_area,
    save_item,
    save_scope,
)

bp = Blueprint("planning", __name__)
log = logging.getLogger("smp")

LOCKED_MESSAGE = "Baseline terkunci. Buka kunci untuk mengubah data."


def _request_area_id() -> int | None:
    raw = request.values.get("area", "")
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _context(
    s: Session,
    *,
    area_id: int | None,
    modal: str = "",
    editing_id: int | None = None,
    form: Mapping[str, object] | None = None,
    errors: dict[str, str] | None = None,
    toast: str = "",
    toast_kind: str = "warning",
) -> dict[str, object]:
    view = planning_view(s, area_id)
    selected = view.selected_area
    return {
        "nav_active": "planning",
        "page_title": "Area & Pekerjaan",
        "locked": is_locked(s),
        "areas": view.areas,
        "selected_area": selected,
        "scopes": view.scopes,
        "type_options": view.types,
        "active_teams": view.active_teams,
        "planning_json": {
            "csrf": csrf_token(),
            "currentArea": selected.id if selected else "",
            "areaUpdateBase": url_for("planning.update_area", area_id=0),
            "areaDeleteBase": url_for("planning.remove_area", area_id=0),
            "areaCreateUrl": url_for("planning.create_area"),
            # dipakai planning.js untuk mengisi form Edit Area dari menu kebab
            "areas": [
                {"id": a.id, "name": a.name, "description": a.description}
                for a in view.areas
            ],
            "scopeUpdateBase": url_for("planning.update_scope", scope_id=0),
            "scopeDeleteBase": url_for("planning.remove_scope", scope_id=0),
            "scopeCreateUrl": url_for("planning.create_scope"),
            "itemUpdateBase": url_for("planning.update_item", item_id=0),
            "itemDeleteBase": url_for("planning.remove_item", item_id=0),
            "itemCreateUrl": url_for("planning.create_item"),
            "previewUrl": url_for("planning.preview"),
            "lockUrl": url_for("planning.toggle_lock"),
            "teams": [
                {
                    "id": t.id,
                    "name": t.name,
                    "headcount": t.headcount,
                    "status": t.status,
                }
                for t in view.active_teams
            ],
            "types": [
                {"id": t.id, "name": t.name, "uom": t.default_uom}
                for t in view.types
            ],
            "items": {
                str(item.id): {
                    "typeId": item.type_id,
                    "qty": item.qty_target,
                    "installed": item.installed,
                    "daily": item.daily_plan,
                    "teamDaily": {
                        str(tid): rate for tid, rate in item.team_overrides.items()
                    },
                    "teamIds": item.team_ids,
                    "teamWindows": {
                        str(tid): {
                            "start": start.isoformat() if start else "",
                            "end": end.isoformat() if end else "",
                        }
                        for tid, (start, end) in item.team_windows.items()
                    },
                    "start": (
                        item.planned_start.isoformat() if item.planned_start else ""
                    ),
                }
                for scope in view.scopes
                for item in scope.items
            },
        },
        "conflicts": view.conflicts,
        "conflicting_item_ids": {
            item_id
            for conflict in view.conflicts
            for item_id in (conflict.item_a_id, conflict.item_b_id)
        },
        "default_start": (
            view.default_start.isoformat() if view.default_start else ""
        ),
        "modal": modal,
        "editing_id": editing_id,
        "form": form or {},
        "errors": errors or {},
        "toast": toast,
        "toast_kind": toast_kind,
    }


def _area_redirect(area_id: int | None):
    return redirect(url_for("planning.page", area=area_id) if area_id else url_for("planning.page"))


@bp.get("/planning")
@login_required
def page():
    with Session(engine()) as s:
        context = _context(s, area_id=_request_area_id())
    return render_template("main/planning.html", **context)


# --- Area ------------------------------------------------------------------
def _area_payload() -> dict[str, str]:
    return {
        "name": request.form.get("name", "").strip(),
        "description": request.form.get("description", "").strip(),
    }


@bp.post("/planning/areas")
@login_required
def create_area():
    verify_csrf()
    payload = _area_payload()
    with Session(engine()) as s:
        try:
            area_id = save_area(
                s, area_id=None, name=payload["name"], description=payload["description"]
            )
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=_request_area_id(), toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except PlanningValidationError as exc:
            return (
                render_template(
                    "main/planning.html",
                    **_context(
                        s,
                        area_id=_request_area_id(),
                        modal="area",
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Area disimpan.", "success")
    return _area_redirect(area_id)


@bp.post("/planning/areas/<int:area_id>")
@login_required
def update_area(area_id: int):
    verify_csrf()
    payload = _area_payload()
    with Session(engine()) as s:
        try:
            save_area(
                s, area_id=area_id, name=payload["name"], description=payload["description"]
            )
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except PlanningValidationError as exc:
            return (
                render_template(
                    "main/planning.html",
                    **_context(
                        s,
                        area_id=area_id,
                        modal="area",
                        editing_id=area_id,
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Area disimpan.", "success")
    return _area_redirect(area_id)


@bp.post("/planning/areas/<int:area_id>/delete")
@login_required
def remove_area(area_id: int):
    verify_csrf()
    with Session(engine()) as s:
        try:
            delete_area(s, area_id)
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
    flash("Area dihapus dan bobot diseimbangkan ulang.", "success")
    return redirect(url_for("planning.page"))


# --- Cakupan ---------------------------------------------------------------
def _scope_payload() -> dict[str, str]:
    return {
        "name": request.form.get("name", "").strip(),
        "area_id": request.form.get("area_id", "").strip(),
    }


@bp.post("/planning/scopes")
@login_required
def create_scope():
    verify_csrf()
    payload = _scope_payload()
    area_id = _request_area_id()
    try:
        area_id = int(payload["area_id"])
    except (TypeError, ValueError):
        pass
    if area_id is None:
        abort(404)
    with Session(engine()) as s:
        try:
            save_scope(s, scope_id=None, area_id=area_id, name=payload["name"])
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except PlanningValidationError as exc:
            return (
                render_template(
                    "main/planning.html",
                    **_context(
                        s, area_id=area_id, modal="scope", form=payload, errors=exc.errors
                    ),
                ),
                400,
            )
    flash("Cakupan disimpan.", "success")
    return _area_redirect(area_id)


@bp.post("/planning/scopes/<int:scope_id>")
@login_required
def update_scope(scope_id: int):
    verify_csrf()
    payload = _scope_payload()
    area_id = _request_area_id()
    try:
        area_id = int(payload["area_id"])
    except (TypeError, ValueError):
        pass
    if area_id is None:
        abort(404)
    with Session(engine()) as s:
        try:
            save_scope(s, scope_id=scope_id, area_id=area_id, name=payload["name"])
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except PlanningValidationError as exc:
            return (
                render_template(
                    "main/planning.html",
                    **_context(
                        s,
                        area_id=area_id,
                        modal="scope",
                        editing_id=scope_id,
                        form=payload,
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Cakupan disimpan.", "success")
    return _area_redirect(area_id)


@bp.post("/planning/scopes/<int:scope_id>/delete")
@login_required
def remove_scope(scope_id: int):
    verify_csrf()
    area_id = _request_area_id()
    with Session(engine()) as s:
        try:
            delete_scope(s, scope_id)
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
    flash("Cakupan dihapus.", "success")
    return _area_redirect(area_id)


# --- Item ------------------------------------------------------------------
def _item_payload() -> dict[str, object]:
    team_ids = _team_ids(request.form.getlist("team_ids"))
    return {
        "scope_id": request.form.get("scope_id", "").strip(),
        "area_id": request.form.get("area_id", "").strip(),
        "type_id": request.form.get("type_id", "").strip(),
        "qty": request.form.get("qty_target", "").strip(),
        "installed": request.form.get("installed_to_date", "").strip(),
        "daily": request.form.get("daily_plan_per_team", "").strip(),
        "team_daily": {
            tid: request.form.get(f"team_daily_plan_{tid}", "").strip()
            for tid in team_ids
        },
        "teams": request.form.getlist("team_ids"),
        "start": _submitted_item_start(),
    }


def _submitted_item_start() -> str:
    if request.form.get("schedule_by_team") == "1":
        return "" if request.form.getlist("team_ids") else request.form.get("completed_start", "").strip()
    return request.form.get("planned_start_date", "").strip()


def _team_ids(raw: object) -> list[int]:
    ids: dict[int, None] = {}
    values = raw if isinstance(raw, list) else []
    for value in values:
        try:
            ids[int(value)] = None
        except (TypeError, ValueError):
            continue
    return list(ids)


def _team_daily(payload: dict[str, object]) -> dict[int, str]:
    raw = payload.get("team_daily")
    if not isinstance(raw, dict):
        return {}
    return {int(tid): str(value) for tid, value in raw.items()}


def _team_windows(team_ids: list[int]) -> dict[int, tuple[str | None, str | None]]:
    return {
        tid: (
            request.form[f"team_start_{tid}"].strip() if f"team_start_{tid}" in request.form else None,
            request.form[f"team_end_{tid}"].strip() if f"team_end_{tid}" in request.form else None,
        )
        for tid in team_ids
        if f"team_start_{tid}" in request.form or f"team_end_{tid}" in request.form
    }


@bp.post("/planning/items")
@login_required
def create_item():
    verify_csrf()
    payload = _item_payload()
    team_ids = _team_ids(payload["teams"])
    team_windows = _team_windows(team_ids)
    area_id = _request_area_id()
    try:
        area_id = int(str(payload["area_id"]))
        scope_id = int(str(payload["scope_id"]))
        type_id = int(str(payload["type_id"]))
    except (TypeError, ValueError):
        abort(404)
    with Session(engine()) as s:
        try:
            save_item(
                s,
                item_id=None,
                scope_id=scope_id,
                type_id=type_id,
                qty_target=str(payload["qty"]),
                installed_to_date=str(payload["installed"]),
                daily_plan_per_team=str(payload["daily"]),
                team_ids=team_ids,
                planned_start_date=str(payload["start"]),
                team_daily_plans=_team_daily(payload),
                team_windows=team_windows,
                schedule_by_team=request.form.get("schedule_by_team") == "1",
            )
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except PlanningValidationError as exc:
            return (
                render_template(
                    "main/planning.html",
                    **_context(
                        s,
                        area_id=area_id,
                        modal="item",
                        form=_form_strings(payload, team_windows),
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Item disimpan. Bobot diseimbangkan menjadi 100,00%.", "success")
    return _area_redirect(area_id)


@bp.post("/planning/items/<int:item_id>")
@login_required
def update_item(item_id: int):
    verify_csrf()
    payload = _item_payload()
    team_ids = _team_ids(payload["teams"])
    team_windows = _team_windows(team_ids)
    area_id = _request_area_id()
    try:
        area_id = int(str(payload["area_id"]))
        scope_id = int(str(payload["scope_id"]))
        type_id = int(str(payload["type_id"]))
    except (TypeError, ValueError):
        abort(404)
    with Session(engine()) as s:
        try:
            save_item(
                s,
                item_id=item_id,
                scope_id=scope_id,
                type_id=type_id,
                qty_target=str(payload["qty"]),
                installed_to_date=str(payload["installed"]),
                daily_plan_per_team=str(payload["daily"]),
                team_ids=team_ids,
                planned_start_date=str(payload["start"]),
                team_daily_plans=_team_daily(payload),
                team_windows=team_windows,
                schedule_by_team=request.form.get("schedule_by_team") == "1",
            )
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
        except PlanningValidationError as exc:
            return (
                render_template(
                    "main/planning.html",
                    **_context(
                        s,
                        area_id=area_id,
                        modal="item",
                        editing_id=item_id,
                        form=_form_strings(payload, team_windows),
                        errors=exc.errors,
                    ),
                ),
                400,
            )
    flash("Item disimpan. Bobot diseimbangkan menjadi 100,00%.", "success")
    return _area_redirect(area_id)


@bp.post("/planning/items/<int:item_id>/delete")
@login_required
def remove_item(item_id: int):
    verify_csrf()
    area_id = _request_area_id()
    with Session(engine()) as s:
        try:
            delete_item(s, item_id)
        except PlanningLockedError:
            return (
                render_template(
                    "main/planning.html",
                    **_context(s, area_id=area_id, toast=LOCKED_MESSAGE),
                ),
                409,
            )
        except LookupError:
            abort(404)
    flash("Item dihapus dan bobot diperbarui.", "success")
    return _area_redirect(area_id)


def _form_strings(
    payload: dict[str, object], team_windows: dict[int, tuple[str | None, str | None]]
) -> dict[str, object]:
    return {
        "team_windows": team_windows,
        "scope_id": str(payload["scope_id"]),
        "area_id": str(payload["area_id"]),
        "type_id": str(payload["type_id"]),
        "qty_target": str(payload["qty"]),
        "installed_to_date": str(payload["installed"]),
        "team_daily": {
            str(tid): value for tid, value in _team_daily(payload).items()
        },
        "planned_start_date": str(payload["start"]),
        "team_ids": ",".join(str(t) for t in _team_ids(payload["teams"])),
    }


@bp.post("/planning/items/preview")
@login_required
def preview():
    verify_csrf()
    try:
        scope_id = int(request.form.get("scope_id", "0"))
        type_id = int(request.form.get("type_id", "0"))
    except (TypeError, ValueError):
        return jsonify({"ok": False, "errors": {"type": "Data tidak valid."}}), 400
    with Session(engine()) as s:
        try:
            item_id_raw = request.form.get("item_id", "").strip()
            item_id = int(item_id_raw) if item_id_raw else None
        except (TypeError, ValueError):
            item_id = None
        team_ids = _team_ids(request.form.getlist("team_ids"))
        data = preview_item(
            s,
            item_id=item_id,
            scope_id=scope_id,
            type_id=type_id,
            qty_target=request.form.get("qty_target", ""),
            installed_to_date=request.form.get("installed_to_date", ""),
            daily_plan_per_team=request.form.get("daily_plan_per_team", ""),
            team_ids=team_ids,
            planned_start_date=_submitted_item_start(),
            team_daily_plans={
                tid: request.form.get(f"team_daily_plan_{tid}", "").strip()
                for tid in team_ids
            },
            team_windows=_team_windows(team_ids),
            schedule_by_team=request.form.get("schedule_by_team") == "1",
        )
    return jsonify({"ok": True, "preview": data})


# --- Lock ------------------------------------------------------------------
def _set_lock(target: str | None) -> int:
    with Session(engine()) as s:
        settings = s.get(ProjectSettings, 1)
        if settings is None:
            abort(404)
        if target in {"0", "1"}:
            settings.is_baseline_locked = int(target)
        else:
            settings.is_baseline_locked = 0 if settings.is_baseline_locked else 1
        s.commit()
        return settings.is_baseline_locked


def _flash_lock(new_state: int) -> None:
    if new_state:
        flash("Baseline dikunci. Perubahan struktur dinonaktifkan.", "success")
    else:
        flash("Baseline dibuka untuk penyesuaian.", "warning")


@bp.post("/planning/lock")
@login_required
def toggle_lock():
    verify_csrf()
    _flash_lock(_set_lock(request.form.get("locked")))
    return _area_redirect(_request_area_id())


@bp.post("/lock")
@login_required
def dashboard_lock():
    """Tombol Kunci/Buka Kunci di Dashboard (PRD §6); laporan tetap di F07."""
    verify_csrf()
    _flash_lock(_set_lock(request.form.get("locked")))
    return redirect(url_for("web.home"))
