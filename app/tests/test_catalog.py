from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy.orm import Session

from smp import create_app
from smp.models import (
    FacilityArea,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)

PASSWORD = "rahasia-panjang-1"
EMAIL = "admin@example.test"


@pytest.fixture()
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return create_app()


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    client = app.test_client()
    token = _csrf(client.get("/setup").get_data(as_text=True))
    resp = client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": "Proyek Uji",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    assert resp.status_code == 302
    login_token = _csrf(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={"csrf_token": login_token, "email": EMAIL, "password": PASSWORD},
    )
    assert resp.status_code == 302
    return client


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "csrf token tidak ditemukan"
    return match.group(1)


def _token(client: FlaskClient) -> str:
    return _csrf(client.get("/catalog").get_data(as_text=True))


def _create_team(client: FlaskClient, code: str, name: str, headcount: str = "6"):
    return client.post(
        "/catalog/teams",
        data={
            "csrf_token": _token(client),
            "code": code,
            "name": name,
            "headcount": headcount,
            "primary_type_id": "",
            "status": "ACTIVE",
        },
    )


def _create_type(client: FlaskClient, name: str, uom: str = "Unit"):
    return client.post(
        "/catalog/types",
        data={"csrf_token": _token(client), "name": name, "uom": uom},
    )


def test_catalog_requires_login(app: Flask) -> None:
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
    resp = client.get("/catalog")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_create_team_and_type(client: FlaskClient) -> None:
    assert _create_team(client, "sup-01", "Tim Support 01").status_code == 302
    assert _create_type(client, "Pipe Support", "Unit").status_code == 302
    assert _create_type(client, "Pipe Welding", "Joint").status_code == 302
    html = client.get("/catalog").get_data(as_text=True)
    assert "Tim Support 01" in html
    assert "SUP-01" in html
    assert "WT-01" in html
    assert "WT-02" in html
    assert 'id="teamGrid"' in html
    assert 'id="typeGrid"' in html
    assert 'class="catalog-card"' in html
    assert "<dt>Personel</dt>" in html
    assert "<dt>Volume target</dt>" in html


def test_duplicate_team_code_is_rejected(client: FlaskClient) -> None:
    _create_team(client, "SUP-01", "Tim Support 01")
    resp = _create_team(client, "sup-01", "Tim Support 02")
    assert resp.status_code == 400
    assert "Kode tim sudah dipakai" in resp.get_data(as_text=True)


def test_headcount_below_one_is_rejected(client: FlaskClient) -> None:
    resp = _create_team(client, "SUP-01", "Tim Support 01", headcount="0")
    assert resp.status_code == 400
    assert "Jumlah personel minimal 1 orang" in resp.get_data(as_text=True)


def test_duplicate_type_name_is_rejected(client: FlaskClient) -> None:
    _create_type(client, "Pipe Support", "Unit")
    resp = _create_type(client, "pipe support", "Joint")
    assert resp.status_code == 400
    assert "Nama jenis item sudah ada" in resp.get_data(as_text=True)


def test_team_allocation_blocks_delete(app: Flask, client: FlaskClient) -> None:
    _create_type(client, "Pipe Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    with Session(app.extensions["smp_engine"]) as s:
        team = s.query(Team).one()
        work_type = s.query(WorkItemType).one()
        area = FacilityArea(code="AREA-01", name="On Plot")
        s.add(area)
        s.flush()
        scope = Scope(
            facility_area_id=area.id, sequence_order=1, code="SC-01", name="Cakupan 1"
        )
        s.add(scope)
        s.flush()
        item = ScopeWorkItem(
            scope_id=scope.id,
            work_item_type_id=work_type.id,
            qty_target=100,
            installed_to_date=0,
            daily_plan_per_team=6,
            planned_start_date=date(2026, 1, 5),
            remaining_qty=100,
            duration_full_workdays=17,
            duration_workdays=17,
            effort_mh=136,
            installed_effort_mh=0,
            weight_percentage=0,
            installed_weight_percentage=0,
            planned_weight_percentage=0,
        )
        s.add(item)
        s.flush()
        s.add(WorkItemTeamAssignment(scope_work_item_id=item.id, team_id=team.id))
        s.commit()
        team_id = team.id
    html = client.get("/catalog").get_data(as_text=True)
    assert "Lepaskan alokasi sebelum menghapus." in html
    resp = client.post(
        f"/catalog/teams/{team_id}/delete", data={"csrf_token": _token(client)}
    )
    assert resp.status_code == 400


def test_update_team_changes_headcount(app: Flask, client: FlaskClient) -> None:
    _create_team(client, "SUP-01", "Tim Support 01")
    with Session(app.extensions["smp_engine"]) as s:
        team_id = s.query(Team).one().id
    resp = client.post(
        f"/catalog/teams/{team_id}",
        data={
            "csrf_token": _token(client),
            "code": "SUP-01",
            "name": "Tim Support 01",
            "headcount": "9",
            "primary_type_id": "",
            "status": "INACTIVE",
        },
    )
    assert resp.status_code == 302
    with Session(app.extensions["smp_engine"]) as s:
        team = s.get(Team, team_id)
        assert team is not None
        assert team.headcount == 9
        assert team.status == "INACTIVE"


def test_delete_team_removes_row(app: Flask, client: FlaskClient) -> None:
    _create_team(client, "SUP-01", "Tim Support 01")
    with Session(app.extensions["smp_engine"]) as s:
        team_id = s.query(Team).one().id
    resp = client.post(
        f"/catalog/teams/{team_id}/delete", data={"csrf_token": _token(client)}
    )
    assert resp.status_code == 302
    with Session(app.extensions["smp_engine"]) as s:
        assert s.query(Team).count() == 0


def test_type_used_by_team_blocks_delete(app: Flask, client: FlaskClient) -> None:
    _create_type(client, "Pipe Support", "Unit")
    with Session(app.extensions["smp_engine"]) as s:
        work_type = s.query(WorkItemType).one()
        s.add(
            Team(
                code="SUP-01",
                name="Tim Support 01",
                headcount=6,
                primary_work_item_type_id=work_type.id,
                status="ACTIVE",
            )
        )
        s.commit()
        type_id = work_type.id
    resp = client.post(
        f"/catalog/types/{type_id}/delete", data={"csrf_token": _token(client)}
    )
    assert resp.status_code == 400


def test_locked_baseline_rejects_changes(app: Flask, client: FlaskClient) -> None:
    with Session(app.extensions["smp_engine"]) as s:
        settings = s.get(ProjectSettings, 1)
        assert settings is not None
        settings.is_baseline_locked = 1
        s.commit()
    resp = _create_team(client, "SUP-01", "Tim Support 01")
    assert resp.status_code == 409
    with Session(app.extensions["smp_engine"]) as s:
        assert s.query(Team).count() == 0
