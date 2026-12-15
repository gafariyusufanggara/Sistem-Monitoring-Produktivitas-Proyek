"""Uji Rencana Area (F07): hierarki area, urutan cakupan, filter area."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp import create_app
from smp.models import FacilityArea, Scope, Team, WorkItemType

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
        data={"csrf_token": token, "name": type_name, "uom": "Unit"},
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
    assert "Rencana Area &amp; Estafet Cakupan" in html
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
    assert "Urutan Estafet Cakupan" in html
    assert 'id="apExpandBtn"' in html
    assert 'id="diagramModal"' in html
    assert "js/areaplan.js" in html
    assert "Man-Hours" not in html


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
        assert "<strong>Cakupan 1</strong><span>2 item · 1 tim</span>" in html
        assert '<span class="assignment-date">5 Jan 2026' in html
        assert '<span class="assignment-date">-</span>' in html


def test_area_plan_scope_cards_open_item_detail(
    client: FlaskClient, app: Flask
) -> None:
    """Kartu cakupan dapat diklik: data item untuk modal ikut dikirim."""
    _seed(client, app)
    html = client.get("/area-plan").get_data(as_text=True)
    assert 'id="apScopeModal"' in html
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