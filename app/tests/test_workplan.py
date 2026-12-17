"""Uji Rencana Kerja (F07): alur tim, Gantt, idle time, filter area/tim."""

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


def _seed(client: FlaskClient, app: Flask) -> tuple[int, int]:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/types",
        data={"csrf_token": token, "code": "Support", "name": "Support", "uom": "Unit"},
    )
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
    scope_id = _get_id(app, Scope, "name", "Cakupan 1")
    type_id = _get_id(app, WorkItemType, "name", "Support")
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
            "qty_target": "100",
            "installed_to_date": "0",
            "daily_plan_per_team": "6",
            "is_overridden": "",
            "planned_start_date": "2026-01-05",
            "team_ids": [str(team_id)],
        },
    )
    assert resp.status_code == 302
    return area_id, team_id


def _add_item(
    client: FlaskClient,
    app: Flask,
    *,
    type_name: str,
    start: str,
    team_id: int | None = None,
) -> None:
    area_id = _get_id(app, FacilityArea, "name", "Area A")
    scope_id = _get_id(app, Scope, "name", "Cakupan 1")
    if team_id is None:
        team_id = _get_id(app, Team, "code", "SUP-01")
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/types",
        data={"csrf_token": token, "code": type_name, "name": type_name, "uom": "Unit"},
    )
    type_id = _get_id(app, WorkItemType, "name", type_name)
    token = _csrf(client.get("/planning").get_data(as_text=True))
    resp = client.post(
        "/planning/items",
        data={
            "csrf_token": token,
            "area_id": str(area_id),
            "area": str(area_id),
            "scope_id": str(scope_id),
            "type_id": str(type_id),
            "qty_target": "10",
            "installed_to_date": "0",
            "daily_plan_per_team": "2",
            "is_overridden": "1",
            "planned_start_date": start,
            "team_ids": [str(team_id)],
        },
    )
    assert resp.status_code == 302


def test_work_plan_requires_login(app: Flask) -> None:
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
    resp = client.get("/work-plan")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_work_plan_empty_state(client: FlaskClient) -> None:
    resp = client.get("/work-plan")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Belum ada penugasan tim" in html
    assert "Man-Hours" not in html


def test_work_plan_view_switch_is_progressive(client: FlaskClient, app: Flask) -> None:
    """Ganti tampilan tanpa reload: tab tetap tautan biasa, penukar dimuat."""
    _seed(client, app)
    html = client.get("/work-plan").get_data(as_text=True)
    assert 'class="gran-btn" href="/work-plan?area=ALL&amp;team=&amp;view=GANTT"' in html
    assert "js/workplan.js" in html
    assert "js/swapper.js" in html


def test_work_plan_flow_reads_result_tables(client: FlaskClient, app: Flask) -> None:
    area_id, _team_id = _seed(client, app)
    html = client.get(f"/work-plan?area={area_id}").get_data(as_text=True)
    assert "Rencana Kerja Tim" in html
    assert "Tim Support 01" in html
    assert "Cakupan 1" in html
    assert "5 Jan 2026" in html
    assert "Alur Pergerakan Tim" in html
    assert "card-scope" in html
    assert "Rencana Penugasan Tim" in html
    assert "Tidak ada jeda antarpenugasan" in html
    assert "Man-Hours" not in html
    # Data item juga dikirim di tampilan alur untuk modal detail.
    assert "workplanData" in html
    assert 'id="taskModal"' in html
    assert '<form method="dialog">' in html
    assert html.index('id="taskDetailAllocation"') < html.index('id="taskDetailItem"')
    assert '<button type="button" class="assignment-task" data-task-id=' in html
    # Tombol layar penuh tersedia di kedua tampilan.
    assert 'id="tlExpandBtn"' in html
    assert 'id="diagramModal"' in html


def test_work_plan_gantt_embeds_chart_data(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    html = client.get("/work-plan?view=GANTT").get_data(as_text=True)
    assert "Linimasa Tim" in html
    assert 'id="workplanData"' in html
    assert '"items"' in html
    assert "js/workplan.js" in html
    assert "Alur Pergerakan Tim" not in html
    assert 'id="tlExpandBtn"' in html
    # Bar chart dan baris tabel memakai id item yang sama agar klik bar menyorot baris.
    chart_ids = re.findall(r'"id": (\d+)', html)
    assert chart_ids
    assert all(f'data-key="{item_id}"' in html for item_id in chart_ids)


@pytest.mark.parametrize('a_end, unallocated', [('', 0), ('2026-01-06', 14)])
def test_work_plan_uses_staggered_allocations(
    client: FlaskClient, app: Flask, a_end: str, unallocated: int,
) -> None:
    area_id, a = _seed(client, app)
    token = _csrf(client.get('/catalog').get_data(as_text=True))
    assert client.post('/catalog/teams', data={
        'csrf_token': token, 'code': 'SUP-02', 'name': 'Tim Bantuan',
        'headcount': '5', 'status': 'ACTIVE',
    }).status_code == 302
    b = _get_id(app, Team, 'code', 'SUP-02')
    scope = _get_id(app, Scope, 'name', 'Cakupan 1')
    token = _csrf(client.get('/catalog').get_data(as_text=True))
    assert client.post('/catalog/types', data={
        'csrf_token': token, 'code': 'CTI06', 'name': 'CTI06', 'uom': 'Unit',
    }).status_code == 302
    kind = _get_id(app, WorkItemType, 'code', 'CTI06')
    token = _csrf(client.get('/planning').get_data(as_text=True))
    assert client.post('/planning/items', data={
        'csrf_token': token, 'area_id': area_id, 'scope_id': scope, 'type_id': kind,
        'qty_target': '34', 'installed_to_date': '0', 'schedule_by_team': '1',
        'team_ids': [a, b], f'team_daily_plan_{a}': '5', f'team_daily_plan_{b}': '10',
        f'team_start_{a}': '2026-01-05', f'team_end_{a}': a_end,
        f'team_start_{b}': '2026-01-07', f'team_end_{b}': '2026-01-07',
    }).status_code == 302

    html = client.get(f'/work-plan?team={b}&view=GANTT').get_data(as_text=True)
    match = re.search(r'id="workplanData">(.*?)</script>', html, re.DOTALL)
    assert match
    [item] = json.loads(match.group(1))['items']
    assert item['start'] == item['end'] == '2026-01-07'
    assert item['duration'] == 1
    assert item['unallocated'] == str(unallocated)
    assert item['finishLabel'] == (None if unallocated else '9 Jan 2026')
    assert 'Alokasi terjadwal' in html
    assert '10 Unit' in html and '17 Unit' not in html
    assert ('14 Unit belum terjadwal' in html) == bool(unallocated)
    all_teams = client.get('/work-plan?view=GANTT').get_data(as_text=True)
    match = re.search(r'id="workplanData">(.*?)</script>', all_teams, re.DOTALL)
    assert match
    items = json.loads(match.group(1))['items']
    assert [entry['teamId'] for entry in items] == [a, a, b]
    shared = [entry for entry in items if entry['id'] == item['id']]
    assert len({entry['rowKey'] for entry in shared}) == 2
    assert [entry['allocated'] for entry in shared] == ['10' if unallocated else '24', '10']
    assert all(f'data-assignment="{entry["rowKey"]}"' in all_teams for entry in shared)


def test_work_plan_idle_and_overlap(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    _add_item(client, app, type_name="Painting", start="2026-02-16")
    html = client.get("/work-plan").get_data(as_text=True)
    assert "Jeda 19 hari kerja" in html
    assert "Kosong pada 24 Jan – 14 Feb" in html
    assert "Tidak ada celah" not in html


def test_work_plan_detects_overlap(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    _add_item(client, app, type_name="Painting", start="2026-01-16")
    html = client.get("/work-plan").get_data(as_text=True)
    assert "Tumpang tindih jadwal tim terdeteksi" in html
    assert "Cakupan 1" in html

    gantt = client.get('/work-plan?view=GANTT').get_data(as_text=True)
    match = re.search(r'id="workplanData">(.*?)</script>', gantt, re.DOTALL)
    assert match
    items = json.loads(match.group(1))['items']
    assert len(items) == 2
    # Sunday falls between the first and last conflict but has no allocation.
    expected = ['2026-01-16', '2026-01-17', '2026-01-19', '2026-01-20', '2026-01-21']
    assert [item['conflictDates'] for item in items] == [expected, expected]
    assert 'Tanggal bentrok' in gantt


def test_work_plan_gantt_filters_by_team(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/teams",
        data={
            "csrf_token": token,
            "code": "WLD-01",
            "name": "Tim Welding",
            "headcount": "4",
            "primary_type_id": "",
            "status": "ACTIVE",
        },
    )
    welding_id = _get_id(app, Team, "code", "WLD-01")
    _add_item(
        client, app, type_name="Welding", start="2026-02-01", team_id=welding_id
    )
    support_id = _get_id(app, Team, "code", "SUP-01")

    def chart_items(query: str) -> list[dict[str, object]]:
        html = client.get(query).get_data(as_text=True)
        payload = re.search(r'id="workplanData">(.*?)</script>', html, re.DOTALL)
        assert payload, "chart data tidak ditemukan"
        return json.loads(payload.group(1))["items"]

    assert len(chart_items("/work-plan?view=GANTT")) == 2
    filtered = chart_items(f"/work-plan?team={support_id}&view=GANTT")
    assert len(filtered) == 1
    assert filtered[0]["teamNames"] == "Tim Support 01"


def test_work_plan_filters_and_fallbacks(client: FlaskClient, app: Flask) -> None:
    area_id, team_id = _seed(client, app)
    filtered = client.get(
        f"/work-plan?area={area_id}&team={team_id}&view=GANTT"
    ).get_data(as_text=True)
    assert "Area A" in filtered
    assert f'value="{area_id}" selected' in filtered
    # Area/tim/view tidak dikenal jatuh ke seluruh data & tampilan alur.
    fallback = client.get("/work-plan?area=999&team=999&view=XX").get_data(as_text=True)
    assert "Alur Pergerakan Tim" in fallback
    assert "Cakupan 1" in fallback