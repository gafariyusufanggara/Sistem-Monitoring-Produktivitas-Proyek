"""Uji Timeline (P1), baseline, ketergantungan (P3), dan progres harian (P2)."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp import create_app
from smp.models import (
    DailyProgress,
    FacilityArea,
    ItemDependency,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.daily_progress import save_entry
from smp.services.engine import recalculate
from smp.services.timeline import save_baseline, save_dependency

PASSWORD = "rahasia-panjang-1"
EMAIL = "admin@example.test"


@pytest.fixture()
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return create_app()


@pytest.fixture()
def authenticated_client(app: Flask) -> FlaskClient:
    client = app.test_client()
    token = _csrf(client.get("/setup").get_data(as_text=True))
    client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": "Proyek Uji",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    token = _csrf(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={"csrf_token": token, "email": EMAIL, "password": PASSWORD},
    )
    return client


@pytest.fixture()
def client(app: Flask, authenticated_client: FlaskClient) -> FlaskClient:
    app.config["SMP_ENABLE_DEFERRED_PAGES"] = True
    return authenticated_client


def test_deferred_pages_are_unavailable_by_default(
    authenticated_client: FlaskClient, app: Flask
) -> None:
    client = authenticated_client
    seed = _seed(client, app)
    item_id = _create_item(client, seed, type_id=seed["support_id"])
    successor_id = _create_item(client, seed, type_id=seed["welding_id"])
    day = date(2026, 1, 5)
    with Session(app.extensions["smp_engine"]) as s:
        save_dependency(s, predecessor_id=item_id, successor_id=successor_id, dep_type="FS", lag_days=0)
        save_baseline(s)
        save_entry(s, item_id=item_id, team_id=seed["team_id"], day=day, qty="4")
        dep_id = s.scalars(select(ItemDependency)).one().id
        entry_id = s.scalars(select(DailyProgress)).one().id
        item = s.get(ScopeWorkItem, item_id)
        assert item is not None
        baseline = (item.baseline_start_date, item.baseline_end_date)
        assert all(baseline)

    page = client.get(f"/work-plan?view=GANTT&area={seed['area_id']}")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'href="/timeline"' not in html
    assert 'href="/daily-progress"' not in html
    assert "Linimasa Tim" in html
    for path in ("/timeline", "/daily-progress"):
        assert client.get(path).status_code == 404

    token = _csrf(html)
    for path, data in (
        ("/timeline/baseline", {}),
        ("/timeline/baseline/clear", {}),
        ("/timeline/dependencies", {"predecessor": str(item_id), "successor": str(successor_id)}),
        (f"/timeline/dependencies/{dep_id}/delete", {}),
        ("/daily-progress", {
            "item_id": str(item_id), "team_id": str(seed["team_id"]),
            "progress_date": day.isoformat(), "qty": "6",
        }),
        (f"/daily-progress/{entry_id}/delete", {}),
    ):
        assert client.post(path, data={"csrf_token": token, **data}).status_code == 404

    with Session(app.extensions["smp_engine"]) as s:
        assert s.scalars(select(ItemDependency)).one().id == dep_id
        entry = s.scalars(select(DailyProgress)).one()
        assert (entry.id, entry.qty) == (entry_id, 4000)
        item = s.get(ScopeWorkItem, item_id)
        assert item is not None
        assert (item.baseline_start_date, item.baseline_end_date) == baseline


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "csrf token tidak ditemukan"
    return match.group(1)


def _get_id(app: Flask, model: type, column: str, value: str) -> int:
    with Session(app.extensions["smp_engine"]) as s:
        obj = s.scalars(select(model).where(getattr(model, column) == value)).first()
        assert obj is not None
        return obj.id


def _seed(client: FlaskClient, app: Flask, *, monday_only: bool = False) -> dict[str, int]:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    for name in ("Support", "Welding"):
        client.post(
            "/catalog/types",
            data={"csrf_token": token, "code": name, "name": name, "uom": "Unit"},
        )
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    team_data = {
        "csrf_token": token,
        "code": "SUP-01",
        "name": "Tim Support 01",
        "headcount": "6",
        "primary_type_id": "",
        "status": "ACTIVE",
    }
    if monday_only:
        team_data["work_day"] = ["0"]
    client.post("/catalog/teams", data=team_data)

    token = _csrf(client.get("/planning").get_data(as_text=True))
    client.post(
        "/planning/areas",
        data={"csrf_token": token, "name": "Area A", "description": ""},
    )
    area_id = _get_id(app, FacilityArea, "name", "Area A")
    token = _csrf(client.get("/planning").get_data(as_text=True))
    client.post(
        "/planning/scopes",
        data={
            "csrf_token": token,
            "area_id": str(area_id),
            "area": str(area_id),
            "name": "Cakupan 1",
            "sequence": "1",
        },
    )
    return {
        "area_id": area_id,
        "scope_id": _get_id(app, Scope, "name", "Cakupan 1"),
        "support_id": _get_id(app, WorkItemType, "name", "Support"),
        "welding_id": _get_id(app, WorkItemType, "name", "Welding"),
        "team_id": _get_id(app, Team, "code", "SUP-01"),
    }


def _create_item(
    client: FlaskClient,
    seed: dict[str, int],
    *,
    type_id: int,
    qty: str = "10",
    rate: str = "2",
    start: str = "2026-01-05",
) -> int:
    token = _csrf(client.get("/planning").get_data(as_text=True))
    resp = client.post(
        "/planning/items",
        data={
            "csrf_token": token,
            "area_id": str(seed["area_id"]),
            "area": str(seed["area_id"]),
            "scope_id": str(seed["scope_id"]),
            "type_id": str(type_id),
            "qty_target": qty,
            "installed_to_date": "0",
            "daily_plan_per_team": rate,
            "is_overridden": "",
            "planned_start_date": start,
            "team_ids": [str(seed["team_id"])],
        },
    )
    assert resp.status_code == 302, resp.get_data(as_text=True)
    with Session(client.application.extensions["smp_engine"]) as s:
        item = s.scalars(
            select(ScopeWorkItem)
            .where(ScopeWorkItem.work_item_type_id == type_id)
            .order_by(ScopeWorkItem.id.desc())
        ).first()
        assert item is not None
        return item.id


def _timeline_rows(client: FlaskClient) -> list[dict[str, object]]:
    html = client.get("/timeline").get_data(as_text=True)
    match = re.search(
        r'<script type="application/json" id="timelineData">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert match, "data timeline tidak ditemukan"
    data = json.loads(match.group(1))
    return [row for group in data["groups"] for row in group["rows"]]


def test_timeline_renders_item_dates(client: FlaskClient, app: Flask) -> None:
    seed = _seed(client, app)
    _create_item(client, seed, type_id=seed["support_id"])

    resp = client.get("/timeline")
    assert resp.status_code == 200
    rows = _timeline_rows(client)
    assert len(rows) == 1
    assert rows[0]["start"] == "2026-01-05"
    assert rows[0]["end"] == "2026-01-09"
    assert rows[0]["duration"] == 5
    assert rows[0]["critical"] is False


def test_baseline_snapshot_and_variance(client: FlaskClient, app: Flask) -> None:
    seed = _seed(client, app)
    item_id = _create_item(client, seed, type_id=seed["support_id"])

    token = _csrf(client.get("/timeline").get_data(as_text=True))
    resp = client.post("/timeline/baseline", data={"csrf_token": token})
    assert resp.status_code == 302
    with Session(app.extensions["smp_engine"]) as s:
        item = s.get(ScopeWorkItem, item_id)
        assert item is not None
        assert item.baseline_start_date == date(2026, 1, 5)
        assert item.baseline_end_date == date(2026, 1, 9)
        assignment = s.scalars(
            select(WorkItemTeamAssignment).where(
                WorkItemTeamAssignment.scope_work_item_id == item_id
            )
        ).one()
        assignment.daily_plan = 1000
        recalculate(s)
        s.commit()

    rows = _timeline_rows(client)
    assert rows[0]["baselineEnd"] == "2026-01-09"
    assert rows[0]["end"] == "2026-01-15"
    assert rows[0]["variance"] == 5


def test_dependency_shifts_start_and_marks_critical(
    client: FlaskClient, app: Flask
) -> None:
    seed = _seed(client, app)
    support_id = _create_item(client, seed, type_id=seed["support_id"])
    welding_id = _create_item(client, seed, type_id=seed["welding_id"])

    token = _csrf(client.get("/timeline").get_data(as_text=True))
    resp = client.post(
        "/timeline/dependencies",
        data={
            "csrf_token": token,
            "predecessor": str(support_id),
            "successor": str(welding_id),
            "dep_type": "FS",
            "lag_days": "0",
        },
    )
    assert resp.status_code == 302

    rows = {row["id"]: row for row in _timeline_rows(client)}
    assert rows[welding_id]["start"] == "2026-01-10"
    assert rows[welding_id]["end"] == "2026-01-15"
    assert rows[welding_id]["critical"] is True
    assert rows[welding_id]["float"] == 0

    token = _csrf(client.get("/timeline").get_data(as_text=True))
    cycle = client.post(
        "/timeline/dependencies",
        data={
            "csrf_token": token,
            "predecessor": str(welding_id),
            "successor": str(support_id),
            "dep_type": "FS",
            "lag_days": "0",
        },
    )
    assert cycle.status_code == 302
    with Session(app.extensions["smp_engine"]) as s:
        assert s.scalars(select(ItemDependency)).all().__len__() == 1


def test_team_workdays_extend_duration(client: FlaskClient, app: Flask) -> None:
    seed = _seed(client, app, monday_only=True)
    _create_item(client, seed, type_id=seed["support_id"])

    rows = _timeline_rows(client)
    assert rows[0]["start"] == "2026-01-05"
    assert rows[0]["end"] == "2026-02-02"
    assert rows[0]["duration"] == 5


def test_daily_progress_reduces_remaining(client: FlaskClient, app: Flask) -> None:
    seed = _seed(client, app)
    item_id = _create_item(client, seed, type_id=seed["support_id"])

    page = client.get("/daily-progress")
    assert page.status_code == 200
    token = _csrf(page.get_data(as_text=True))
    resp = client.post(
        "/daily-progress",
        data={
            "csrf_token": token,
            "item_id": str(item_id),
            "team_id": str(seed["team_id"]),
            "progress_date": "2026-01-05",
            "qty": "4",
            "note": "Pagi",
        },
    )
    assert resp.status_code == 302
    with Session(app.extensions["smp_engine"]) as s:
        item = s.get(ScopeWorkItem, item_id)
        assert item is not None
        assert item.remaining_qty == 6000
        entry = s.scalars(select(DailyProgress)).one()
        entry_id = entry.id

    rows = _timeline_rows(client)
    assert rows[0]["remaining"] == 6

    token = _csrf(client.get("/daily-progress").get_data(as_text=True))
    resp = client.post(
        f"/daily-progress/{entry_id}/delete", data={"csrf_token": token}
    )
    assert resp.status_code == 302
    with Session(app.extensions["smp_engine"]) as s:
        item = s.get(ScopeWorkItem, item_id)
        assert item is not None
        assert item.remaining_qty == 10000


def test_daily_progress_rejects_unassigned_team(
    client: FlaskClient, app: Flask
) -> None:
    seed = _seed(client, app)
    item_id = _create_item(client, seed, type_id=seed["support_id"])
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/teams",
        data={
            "csrf_token": token,
            "code": "WLD-01",
            "name": "Tim Welding 01",
            "headcount": "4",
            "primary_type_id": "",
            "status": "ACTIVE",
        },
    )
    other_team = _get_id(app, Team, "code", "WLD-01")

    token = _csrf(client.get("/daily-progress").get_data(as_text=True))
    resp = client.post(
        "/daily-progress",
        data={
            "csrf_token": token,
            "item_id": str(item_id),
            "team_id": str(other_team),
            "progress_date": "2026-01-05",
            "qty": "1",
        },
    )
    assert resp.status_code == 400
    assert "tidak dialokasikan" in resp.get_data(as_text=True)
