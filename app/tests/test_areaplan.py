"""Uji Rencana Area (F07): hierarki area, urutan cakupan, filter area."""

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
    DailyPlanBucket,
    FacilityArea,
    Scope,
    ScopeWorkItem,
    Team,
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
    token = _csrf(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={"csrf_token": token, "email": EMAIL, "password": PASSWORD},
    )
    assert resp.status_code == 302
    return client


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "csrf token tidak ditemukan"
    return match.group(1)


def _get_id(app: Flask, model: type, column: str, value: str) -> int:
    with Session(app.extensions["smp_engine"]) as s:
        obj = s.scalars(select(model).where(getattr(model, column) == value)).first()
        assert obj is not None
        return obj.id


def _create_area(client: FlaskClient, app: Flask, name: str) -> int:
    token = _csrf(client.get("/planning").get_data(as_text=True))
    client.post(
        "/planning/areas",
        data={"csrf_token": token, "name": name, "description": ""},
    )
    return _get_id(app, FacilityArea, "name", name)


def _create_scope(
    client: FlaskClient, app: Flask, area_id: int, name: str, sequence: int
) -> int:
    token = _csrf(client.get("/planning").get_data(as_text=True))
    client.post(
        "/planning/scopes",
        data={
            "csrf_token": token,
            "area_id": str(area_id),
            "area": str(area_id),
            "name": name,
            "sequence": str(sequence),
        },
    )
    return _get_id(app, Scope, "name", name)


def _create_item(
    client: FlaskClient,
    app: Flask,
    *,
    area_id: int,
    scope_id: int,
    type_name: str,
    start: str,
) -> None:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/types",
        data={"csrf_token": token, "code": type_name, "name": type_name, "uom": "Unit"},
    )
    type_id = _get_id(app, WorkItemType, "name", type_name)
    team_id = _get_id(app, Team, "code", "SUP-01")
    token = _csrf(client.get("/planning").get_data(as_text=True))
    resp = client.post(
        "/planning/items",
        data={
            "csrf_token": token,
            "area_id": str(area_id),
            "area": str(area_id),
            "scope_id": str(scope_id),
            "type_id": str(type_id),
            "qty_target": "20",
            "installed_to_date": "0",
            "daily_plan_per_team": "2",
            "is_overridden": "1",
            "planned_start_date": start,
            "team_ids": [str(team_id)],
        },
    )
    assert resp.status_code == 302


def _seed(client: FlaskClient, app: Flask) -> tuple[int, int]:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/teams",
        data={
            "csrf_token": token,
            "code": "SUP-01",
            "name": "Tim Support 01",
            "headcount": "6",
            "primary_type_id": "",
            "status": "ACTIVE",
        },
    )
    area_a = _create_area(client, app, "Area A")
    scope_a1 = _create_scope(client, app, area_a, "Cakupan 1", 1)
    scope_a2 = _create_scope(client, app, area_a, "Cakupan 2", 2)
    _create_item(
        client, app,
        area_id=area_a, scope_id=scope_a1, type_name="Support",
        start="2026-01-05",
    )
    _create_item(
        client, app,
        area_id=area_a, scope_id=scope_a2, type_name="Painting",
        start="2026-01-05",
    )
    area_b = _create_area(client, app, "Area B")
    scope_b1 = _create_scope(client, app, area_b, "Cakupan B1", 1)
    _create_item(
        client, app,
        area_id=area_b, scope_id=scope_b1, type_name="Coating",
        start="2026-02-02",
    )
    return area_a, area_b


def test_area_plan_requires_login(app: Flask) -> None:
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
    resp = client.get("/area-plan")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_area_plan_empty_state(client: FlaskClient) -> None:
    resp = client.get("/area-plan")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Belum ada area fasilitas" in html
    assert "Man-Hours" not in html


def test_area_plan_switch_is_progressive(client: FlaskClient) -> None:
    """Ganti area tanpa reload: filter tetap formulir GET, penukar dimuat."""
    html = client.get("/area-plan").get_data(as_text=True)
    assert '<form class="ap-control" method="get"' in html
    assert "this.form.requestSubmit()" in html
    assert "js/areaplan.js" in html
    assert "js/swapper.js" in html


def test_area_plan_renders_hierarchy(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    html = client.get("/area-plan").get_data(as_text=True)
    assert '<h1 id="areaPlanTitle">Rencana Area</h1>' in html
    assert "assignment-arrow" not in html
    assert "Estafet Cakupan" not in html
    assert 'id="apScopeBadge" class="card-meta">3 cakupan' in html
    assert "Area A" in html
    assert "Area B" in html
    assert "Cakupan 1" in html
    assert "Cakupan 2" in html
    assert html.index("Cakupan 1") < html.index("Cakupan 2")
    assert "5 Jan 2026" in html
    assert ">Bobot</span>" in html
    assert "Tim terlibat" in html
    assert "Peta Hierarki Area" in html
    assert "Daftar Cakupan" in html
    assert 'id="apExpandBtn"' in html
    assert 'id="diagramModal"' in html
    assert "js/areaplan.js" in html
    assert "Man-Hours" not in html


def test_area_plan_table_groups_scopes_by_area(client: FlaskClient, app: Flask) -> None:
    _, area_b = _seed(client, app)
    empty_area = _create_area(client, app, 'Area Kosong')
    html = client.get('/area-plan').get_data(as_text=True)
    groups = re.findall(r'<tbody class="ap-scope-group" role="rowgroup">(.*?)</tbody>', html, re.DOTALL)
    expected = [('Area A', ('Cakupan 1', 'Cakupan 2')), ('Area B', ('Cakupan B1',))]
    assert len(groups) == len(expected)
    for group, (name, scopes) in zip(groups, expected, strict=True):
        assert f'<span data-ap-group-label>{name}' in group
        assert 'aria-expanded="true" hidden' in group
        assert '<th role="rowheader" scope="rowgroup" colspan="6">' in group
        assert group.count('<tr role="row" class="ap-scope-row">') == len(scopes)
        for sequence, scope in enumerate(scopes, start=1):
            assert f'<span class="ap-seq">{sequence:02d}</span>' in group
            assert f'<strong>{scope}</strong>' in group

    filtered = client.get(f'/area-plan?area={area_b}').get_data(as_text=True)
    assert filtered.count('<tbody class="ap-scope-group" role="rowgroup">') == 1
    assert '<span data-ap-group-label>Area B' in filtered
    assert '<span data-ap-group-label>Area A' not in filtered
    empty = client.get(f'/area-plan?area={empty_area}').get_data(as_text=True)
    assert '<tbody class="ap-scope-group" role="rowgroup">' not in empty
    assert 'colspan="6" class="table-empty-cell">Belum ada cakupan pada filter area ini.' in empty


def test_area_plan_table_numbers_match_diagram_order(client: FlaskClient, app: Flask) -> None:
    area, _ = _seed(client, app)
    early_scope = _create_scope(client, app, area, 'Cakupan mulai lebih awal', 3)
    _create_item(
        client, app, area_id=area, scope_id=early_scope, type_name='Electrical', start='2026-01-02',
    )

    html = client.get(f'/area-plan?area={area}').get_data(as_text=True)
    diagram = re.findall(r'Urutan tampil </span>(\d+)</span>\s*<span class="ap-node-text">\s*<strong>([^<]+)', html)
    table = re.findall(r'class="ap-seq">(\d+)</span></td>\s*<td[^>]+><strong>([^<]+)', html)
    expected = [('01', 'Cakupan mulai lebih awal'), ('02', 'Cakupan 1'), ('03', 'Cakupan 2')]
    assert diagram == table == expected


def test_area_plan_scope_cards_show_distinct_team_count(
    client: FlaskClient, app: Flask
) -> None:
    area_a, _ = _seed(client, app)
    scope_id = _get_id(app, Scope, "name", "Cakupan 1")
    _create_item(
        client,
        app,
        area_id=area_a,
        scope_id=scope_id,
        type_name="Electrical",
        start="2026-01-05",
    )
    _create_scope(client, app, area_a, "Cakupan kosong", 3)

    for path in ("/area-plan", f"/area-plan?area={area_a}"):
        html = client.get(path).get_data(as_text=True)
        assert re.search(
            r'<strong>Cakupan 1</strong>\s*'
            r'<span class="ap-node-stats"><span>2 item</span><span>1 tim</span></span>',
            html,
        )
        assert '<span class="assignment-date">5 Jan 2026' in html
        assert '<span class="assignment-date">-</span>' in html


def test_area_plan_scope_cards_open_item_detail(
    client: FlaskClient, app: Flask
) -> None:
    """Kartu cakupan dapat diklik: data item untuk modal ikut dikirim."""
    _seed(client, app)
    html = client.get("/area-plan").get_data(as_text=True)
    assert 'id="apScopeModal"' in html
    assert 'aria-labelledby="apScopeModalTitle"' in html
    assert "apScopeModalSub" not in html
    assert 'class="ap-scope-node" data-scope-id=' in html

    payload = re.search(r'id="areaPlanData">(.*?)</script>', html, re.DOTALL)
    assert payload, "data cakupan tidak ditemukan"
    scopes = json.loads(payload.group(1))
    cakupan = next(scope for scope in scopes if scope["name"] == "Cakupan 1")
    assert cakupan["area"] == "Area A"
    assert cakupan["period"].startswith("5 Jan 2026")
    assert cakupan["items"] == [
        {
            "type": "Support",
            "uom": "Unit",
            "target": "20",
            "installed": "0",
            "remaining": "20",
            "teams": ["Tim Support 01"],
        }
    ]


def test_area_plan_duration_counts_distinct_positive_dates(
    client: FlaskClient, app: Flask
) -> None:
    area_id, _ = _seed(client, app)
    scope_id = _get_id(app, Scope, "name", "Cakupan 1")
    empty_id = _create_scope(client, app, area_id, "Belum terjadwal", 3)
    _create_item(
        client, app, area_id=area_id, scope_id=scope_id,
        type_name="Insulation", start="2026-01-06",
    )
    with Session(app.extensions["smp_engine"]) as s:
        team_id = s.scalar(select(Team.id))
        assert team_id is not None
        items = s.scalars(select(ScopeWorkItem).where(ScopeWorkItem.scope_id == scope_id)).all()
        assert len(items) == 2
        s.add(DailyPlanBucket(
            scope_work_item_id=items[0].id, team_id=team_id,
            plan_date=date(2026, 1, 4), planned_qty=0, planned_weight_percentage=0,
        ))
        s.commit()

    html = client.get(f"/area-plan?area={area_id}").get_data(as_text=True)
    payload = re.search(r'id="areaPlanData">(.*?)</script>', html, re.DOTALL)
    assert payload
    scopes = {scope["id"]: scope for scope in json.loads(payload.group(1))}
    assert scopes[scope_id]["workdays"] == 11
    assert scopes[empty_id]["workdays"] == 0

    for scope_key in (scope_id, empty_id):
        card = re.search(rf'data-scope-id="{scope_key}"[^>]*>(.*?)</button>', html, re.DOTALL)
        assert card
        duration = f'Durasi: {scopes[scope_key]["workdays"]} hari kerja'
        assert duration in card.group(1)
        assert card.group(1).index(duration) < card.group(1).index('class="assignment-date"')

    headers = re.findall(r'<th role="columnheader"[^>]*>([^<]+)</th>', html)
    assert headers == ['No.', 'Cakupan', 'Item Pekerjaan', 'Bobot', 'Periode', 'Durasi']
    rows = re.findall(r'<tr role="row" class="ap-scope-row">(.*?)</tr>', html, re.DOTALL)
    for name, workdays in [('Cakupan 1', 11), ('Belum terjadwal', 0)]:
        row = next(row for row in rows if f'<strong>{name}</strong>' in row)
        columns = re.findall(r'<td role="cell" data-label="([^"]+)"[^>]*>(.*?)</td>', row, re.DOTALL)
        assert len(columns) == 6
        assert columns[-4][0] == 'Item Pekerjaan'
        assert columns[-2][0] == 'Periode'
        assert columns[-1] == ('Durasi', f'{workdays} hari kerja')


def test_area_plan_filters_area(client: FlaskClient, app: Flask) -> None:
    _area_a, area_b = _seed(client, app)
    html = client.get(f"/area-plan?area={area_b}").get_data(as_text=True)
    assert f'value="{area_b}" selected' in html
    assert "Area B" in html
    assert "Cakupan B1" in html
    assert "card-scope" in html
    assert "Cakupan 1" not in html
    assert 'id="apScopeBadge" class="card-meta">1 cakupan' in html
    # Area tidak dikenal jatuh ke seluruh data.
    fallback = client.get("/area-plan?area=999").get_data(as_text=True)
    assert 'value="ALL" selected' in fallback
    assert "Cakupan 1" in fallback
    assert "Cakupan B1" in fallback