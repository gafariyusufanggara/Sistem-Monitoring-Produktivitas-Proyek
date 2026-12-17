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


def _create_type(client: FlaskClient, name: str, uom: str = "Unit", *, code: str = "WT-01"):
    return client.post(
        "/catalog/types",
        data={"csrf_token": _token(client), "name": name, "uom": uom, "code": code},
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


def test_catalog_summary_precedes_tabs(client: FlaskClient) -> None:
    resp = client.get("/catalog")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    title = html.index('id="catalog-title"')
    summary = html.index('aria-label="Ringkasan katalog"')
    tabs = html.index('role="tablist"')
    assert title < summary < tabs
    assert html[summary:tabs].count('class="kpi"') == 4


def test_create_team_and_type(client: FlaskClient) -> None:
    assert _create_team(client, "sup-01", "Tim Support 01").status_code == 302
    assert _create_type(client, "Pipe Support", "Unit").status_code == 302
    assert _create_type(client, "Pipe Welding", "Joint", code="WT-02").status_code == 302
    html = client.get("/catalog").get_data(as_text=True)
    assert "Tim Support 01" in html
    assert "SUP-01" in html
    assert "WT-01" in html
    assert "WT-02" in html
    assert 'id="teamGrid"' in html
    assert 'id="typeGrid"' in html
    assert '>Tambah Jenis Item Pekerjaan</button>' in html
    assert '<h3 id="typeTitle">Tambah Jenis Item Pekerjaan</h3>' in html
    type_form = html.split('<form id="typeForm"', 1)[1].split('</form>', 1)[0]
    autofocus_fields = re.findall(r'<input\b[^>]*\bautofocus\b[^>]*>', type_form)
    assert len(autofocus_fields) == 1
    assert 'id="typeCode"' in autofocus_fields[0]
    assert 'Simpan Jenis Item Pekerjaan' in html
    assert 'class="catalog-card"' in html
    assert "<dt>Personel</dt>" in html
    type_grid = html.split('id="typeGrid"', 1)[1].split('</ul>', 1)[0]
    assert "<dt>Satuan ukur</dt><dd>Joint</dd>" in type_grid
    assert "<dt>Volume target</dt>" not in type_grid
    assert "<dt>Total target di cakupan</dt>" not in type_grid


def test_duplicate_team_code_is_rejected(client: FlaskClient) -> None:
    _create_team(client, "SUP-01", "Tim Support 01")
    resp = _create_team(client, "sup-01", "Tim Support 02")
    assert resp.status_code == 400
    assert "Kode tim sudah dipakai" in resp.get_data(as_text=True)


def test_headcount_below_one_is_rejected(client: FlaskClient) -> None:
    resp = _create_team(client, "SUP-01", "Tim Support 01", headcount="0")
    assert resp.status_code == 400
    assert "Jumlah personel minimal 1 orang" in resp.get_data(as_text=True)


def test_same_type_name_accepts_distinct_codes(client: FlaskClient) -> None:
    assert _create_type(client, "Pipe Support").status_code == 302
    assert _create_type(client, "Pipe Support", code=" wt-02 ").status_code == 302
    html = client.get("/catalog?panel=Types").get_data(as_text=True)
    assert "WT-01" in html and "WT-02" in html


def test_duplicate_type_code_is_rejected(client: FlaskClient) -> None:
    assert _create_type(client, "Pipe Support").status_code == 302
    resp = _create_type(client, "Pipe Welding", code=" wt-01 ")
    assert resp.status_code == 400
    assert "Kode unik item sudah dipakai" in resp.get_data(as_text=True)


def test_update_type_keeps_code_or_accepts_a_new_unique_code(
    app: Flask, client: FlaskClient
) -> None:
    assert _create_type(client, "Pipe Support").status_code == 302
    assert _create_type(client, "Pipe Support", code="WT-02").status_code == 302
    with Session(app.extensions["smp_engine"]) as session:
        item = session.query(WorkItemType).filter_by(code="WT-01").one()
        item_id = item.id

    for code, status in (("WT-01", 302), ("wt-02", 400), ("pip-01", 302)):
        resp = client.post(
            f"/catalog/types/{item_id}",
            data={"csrf_token": _token(client), "code": code, "name": "Pipe Support", "uom": "Unit"},
        )
        assert resp.status_code == status
    with Session(app.extensions["smp_engine"]) as session:
        item = session.get(WorkItemType, item_id)
        assert item is not None and item.code == "PIP-01"


def test_type_code_is_required(client: FlaskClient) -> None:
    resp = _create_type(client, "Pipe Support", code="")
    assert resp.status_code == 400
    assert "Kode unik item wajib diisi" in resp.get_data(as_text=True)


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
    assert "Tim masih ditugaskan ke item pekerjaan." in html
    assert "<dt>Ditugaskan ke</dt><dd>1 item pekerjaan</dd>" in html
    assert "<dt>Dipakai di</dt><dd>1 cakupan</dd>" in html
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
    html = client.get("/catalog").get_data(as_text=True)
    assert "Baseline terkunci. Katalog hanya bisa dilihat." in html
    assert 'data-open-modal="team"' not in html
    assert 'data-open-modal="type"' not in html
    assert "Pilih Tambah Tim." not in html
    assert "Pilih Tambah Jenis Item Pekerjaan." not in html

    resp = _create_team(client, "SUP-01", "Tim Support 01")
    assert resp.status_code == 409
    with Session(app.extensions["smp_engine"]) as s:
        assert s.query(Team).count() == 0
