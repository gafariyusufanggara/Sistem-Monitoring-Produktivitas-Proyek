"""Uji Rencana Produktivitas (F07): histogram personel, rincian, filter periode."""

from __future__ import annotations

import re
from datetime import timedelta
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
from smp.services.productivity import productivity_view
from smp.services.progress import _period_key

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
    team_code: str,
    start: str,
) -> None:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/types",
        data={"csrf_token": token, "code": type_name, "name": type_name, "uom": "Unit"},
    )
    type_id = _get_id(app, WorkItemType, "name", type_name)
    team_id = _get_id(app, Team, "code", team_code)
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
    for code, name, headcount in (
        ("SUP-01", "Tim Support 01", "6"),
        ("PNT-01", "Tim Painting 01", "5"),
        ("COT-01", "Tim Coating 01", "4"),
    ):
        token = _csrf(client.get("/catalog").get_data(as_text=True))
        client.post(
            "/catalog/teams",
            data={
                "csrf_token": token,
                "code": code,
                "name": name,
                "headcount": headcount,
                "primary_type_id": "",
                "status": "ACTIVE",
            },
        )
    area_a = _create_area(client, app, "Area A")
    scope_a1 = _create_scope(client, app, area_a, "Cakupan 1", 1)
    scope_a2 = _create_scope(client, app, area_a, "Cakupan 2", 2)
    _create_item(
        client,
        app,
        area_id=area_a,
        scope_id=scope_a1,
        type_name="Support",
        team_code="SUP-01",
        start="2026-01-05",
    )
    _create_item(
        client,
        app,
        area_id=area_a,
        scope_id=scope_a2,
        type_name="Painting",
        team_code="PNT-01",
        start="2026-01-05",
    )
    area_b = _create_area(client, app, "Area B")
    scope_b1 = _create_scope(client, app, area_b, "Cakupan B1", 1)
    _create_item(
        client,
        app,
        area_id=area_b,
        scope_id=scope_b1,
        type_name="Coating",
        team_code="COT-01",
        start="2026-02-02",
    )
    return area_a, area_b


def test_productivity_requires_login(app: Flask) -> None:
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
    resp = client.get("/productivity")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_productivity_empty_state(client: FlaskClient) -> None:
    resp = client.get("/productivity")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Belum ada pekerjaan terjadwal" in html
    assert 'colspan="7" class="table-empty-cell">Belum ada periode rencana.' in html
    assert "Man-Hours" not in html


def test_productivity_weekly_histogram(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    html = client.get("/productivity").get_data(as_text=True)
    assert "Puncak personel per periode" in html
    # Dua tim Area A bekerja serentak: 6 + 5 orang.
    assert "11 orang" in html
    assert "Tim pada hari puncak" in html
    assert "Tim Support 01" in html
    assert "Tim Painting 01" in html
    assert "Minggu 5-11 Jan 2026" in html
    assert "Utilisasi tim" in html
    assert "Beban kerja tim" in html
    assert "50%" in html
    assert "Hari kerja" in html
    assert "dari 3 tim" in html
    assert "dari 100% proyek" in html
    assert "Area Fasilitas" in html
    assert "card-scope" not in html
    assert "Tim Support 01" in html
    assert "<strong>10</strong> hari" in html
    assert "4 periode" in html
    assert "100,00%" in html
    assert "mp-column" in html
    assert "Man-Hours" not in html


def test_productivity_granularity_area_and_period(
    client: FlaskClient, app: Flask
) -> None:
    _area_a, area_b = _seed(client, app)
    monthly = client.get("/productivity?gran=MONTHLY").get_data(as_text=True)
    assert "Januari 2026" in monthly
    assert "Februari 2026" in monthly

    filtered = client.get(f"/productivity?area={area_b}&gran=WEEKLY").get_data(
        as_text=True
    )
    assert "Area B" in filtered
    assert "Tim Coating 01" in filtered
    assert "Tim Support 01" not in filtered
    assert f'value="{area_b}" selected' in filtered
    # Cakupan tetap tersedia meskipun hanya satu area dipilih.
    assert "Cakupan terjadwal" in filtered
    assert "dari 100% proyek" in filtered
    assert 'card-scope">Area B' in filtered

    fallback = client.get("/productivity?gran=TAHUNAN").get_data(as_text=True)
    assert 'aria-current="page">Mingguan' in fallback

    selected = client.get("/productivity?period=2026-01-12").get_data(as_text=True)
    assert 'class="mp-selected"' in selected
    table = selected.split('id="manpowerTable"', 1)[1].split("</table>", 1)[0]
    assert 'role="rowheader" scope="row"' in table
    assert 'aria-current="true"' in table
    assert '>Terpilih</span>' in table
    # Periode tidak dikenal jatuh ke periode tersibuk.
    unknown = client.get("/productivity?period=tidak-ada").get_data(as_text=True)
    assert "Rincian periode" in unknown
    assert 'class="mp-selected"' in unknown


def test_productivity_scheduled_scopes_match_buckets(
    client: FlaskClient, app: Flask
) -> None:
    area_a, area_b = _seed(client, app)
    _create_scope(client, app, area_a, "Cakupan kosong", 3)
    with Session(app.extensions["smp_engine"]) as s:
        # Nama area dan cakupan boleh sama; pengelompokan tetap memakai ID.
        area_b_obj = s.get(FacilityArea, area_b)
        area_a_obj = s.get(FacilityArea, area_a)
        assert area_a_obj is not None and area_b_obj is not None
        area_b_obj.name = area_a_obj.name
        area_codes = (area_a_obj.code, area_b_obj.code)
        scope_b = s.scalars(select(Scope).where(Scope.name == "Cakupan B1")).one()
        scope_b.name = "Cakupan 1"
        s.commit()
        items = {item.id: item for item in s.scalars(select(ScopeWorkItem))}
        scopes = {scope.id: scope for scope in s.scalars(select(Scope))}
        buckets = list(s.scalars(select(DailyPlanBucket)))
        area_for = lambda b: (
            scopes[items[b.scope_work_item_id].scope_id].facility_area_id
        )
        next(b for b in buckets if area_for(b) == area_b).plan_date = next(
            b.plan_date for b in buckets if area_for(b) == area_a
        )
        s.commit()
        before = [(b.id, b.planned_qty, b.planned_weight_percentage) for b in buckets]
        for gran in ("DAILY", "WEEKLY", "MONTHLY"):
            for area_id in (None, area_a, area_b):
                view = productivity_view(s, area_id=area_id, granularity=gran)
                for row in view.periods:
                    expected = {
                        items[b.scope_work_item_id].scope_id
                        for b in buckets
                        if _period_key(b.plan_date, gran) == row.key
                        and (
                            area_id is None
                            or scopes[
                                items[b.scope_work_item_id].scope_id
                            ].facility_area_id
                            == area_id
                        )
                    }
                    actual = {scope.id for area in row.areas for scope in area.scopes}
                    assert actual == expected
                    assert all(
                        scopes[scope.id].facility_area_id == area.id
                        for area in row.areas
                        for scope in area.scopes
                    )
                    assert all(
                        [scope.sequence_order for scope in area.scopes]
                        == sorted(scope.sequence_order for scope in area.scopes)
                        for area in row.areas
                    )
        assert before == [
            (b.id, b.planned_qty, b.planned_weight_percentage)
            for b in s.scalars(select(DailyPlanBucket))
        ]

    html = client.get("/productivity?gran=MONTHLY").get_data(as_text=True)
    table = html.split('id="manpowerTable"', 1)[1].split("</table>", 1)[0]
    assert "Area A" in table
    assert all(code not in html for code in area_codes)
    assert table.count("1. Cakupan 1") >= 2
    assert html.count(">Area A</option>") == 2
    assert "Cakupan 1" in table and "Cakupan 2" in table
    assert "Cakupan kosong" not in table
    filtered = client.get(f"/productivity?area={area_b}").get_data(as_text=True)
    table = filtered.split('id="manpowerTable"', 1)[1].split("</table>", 1)[0]
    assert "Cakupan 1" in table and "Cakupan 2" not in table


def test_productivity_many_scopes_remain_available(
    client: FlaskClient, app: Flask
) -> None:
    area_a, _ = _seed(client, app)
    with Session(app.extensions["smp_engine"]) as s:
        original = s.scalars(
            select(ScopeWorkItem).join(Scope).where(Scope.facility_area_id == area_a)
        ).first()
        assert original is not None
        bucket = s.scalars(
            select(DailyPlanBucket).where(
                DailyPlanBucket.scope_work_item_id == original.id
            )
        ).first()
        assert bucket is not None
        for sequence in range(3, 7):
            scope = Scope(
                facility_area_id=area_a,
                sequence_order=sequence,
                code=f"SCOPE-EXTRA-{sequence}",
                name="Cakupan tambahan"
                if sequence in (3, 4)
                else f"Cakupan tambahan {sequence}",
            )
            s.add(scope)
            s.flush()
            item = ScopeWorkItem(
                scope_id=scope.id,
                work_item_type_id=original.work_item_type_id,
                qty_target=original.qty_target,
                installed_to_date=original.installed_to_date,
                daily_plan_per_team=original.daily_plan_per_team,
                planned_start_date=original.planned_start_date,
                remaining_qty=original.remaining_qty,
                duration_full_workdays=original.duration_full_workdays,
                duration_workdays=original.duration_workdays,
                effort_mh=original.effort_mh,
                installed_effort_mh=0,
                weight_percentage=0,
                installed_weight_percentage=0,
                planned_weight_percentage=0,
            )
            s.add(item)
            s.flush()
            s.add(
                DailyPlanBucket(
                    scope_work_item_id=item.id,
                    team_id=bucket.team_id,
                    plan_date=bucket.plan_date + timedelta(days=sequence - 3),
                    planned_qty=bucket.planned_qty,
                    planned_effort_mh=bucket.planned_effort_mh,
                    planned_weight_percentage=0,
                )
            )
        s.commit()
    html = client.get(f"/productivity?area={area_a}&gran=MONTHLY").get_data(
        as_text=True
    )
    table = html.split('id="manpowerTable"', 1)[1].split("</table>", 1)[0]
    assert "Lihat 3 cakupan lainnya" in table
    assert "Cakupan tambahan 6" in table
    assert ">3. Cakupan tambahan</li>" in table
    assert ">4. Cakupan tambahan</li>" in table


def test_productivity_period_switch_is_progressive(
    client: FlaskClient, app: Flask
) -> None:
    """Pindah periode tanpa reload: tautan tetap bekerja tanpa JS, JS swapping aktif."""
    _seed(client, app)
    html = client.get("/productivity").get_data(as_text=True)
    # Tautan granula tetap tautan biasa agar tetap jalan tanpa JavaScript.
    assert 'href="/productivity?area=ALL&amp;gran=DAILY"' in html
    assert 'href="/productivity?area=ALL&amp;gran=MONTHLY"' in html
    # Skrip penukar dimuat untuk jalur AJAX.
    assert "js/productivity.js" in html
