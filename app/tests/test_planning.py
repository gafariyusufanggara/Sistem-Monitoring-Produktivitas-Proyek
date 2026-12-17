"""Uji Area & Pekerjaan (F06): CRUD area/cakupan/item, penomoran rapat, alokasi
tim, pratinjau, dan lock.

Rute butuh login; fixture menyiapkan admin lewat /setup lalu /login, seperti
test_catalog. Tiap uji memakai basis data sementara.
"""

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
    ProjectCalendarException,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import WEIGHT_SCALE, compute_metrics
from smp.services.timeline import save_dependency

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
    return _csrf(client.get("/planning").get_data(as_text=True))


def _session(app: Flask) -> Session:
    return Session(app.extensions["smp_engine"])


# --- penyemai lewat rute katalog -------------------------------------------
def _create_type(client: FlaskClient, name: str, uom: str = "Unit") -> None:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    resp = client.post(
        "/catalog/types", data={"csrf_token": token, "code": name, "name": name, "uom": uom}
    )
    assert resp.status_code == 302


def _create_team(client: FlaskClient, code: str, name: str, headcount: str = "6") -> None:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    resp = client.post(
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
    assert resp.status_code == 302


# --- pembantu kueri --------------------------------------------------------
def _one(s: Session, model: type) -> object:
    return s.scalars(select(model)).first()


def _type_id(app: Flask, name: str) -> int:
    with _session(app) as s:
        obj = s.scalars(select(WorkItemType).where(WorkItemType.name == name)).first()
        assert obj is not None
        return obj.id


def _team_id(app: Flask, code: str) -> int:
    with _session(app) as s:
        obj = s.scalars(select(Team).where(Team.code == code)).first()
        assert obj is not None
        return obj.id


def _area_id(app: Flask) -> int:
    with _session(app) as s:
        obj = _one(s, FacilityArea)
        assert obj is not None
        return obj.id


def _scope_id(app: Flask, name: str) -> int:
    with _session(app) as s:
        obj = s.scalars(select(Scope).where(Scope.name == name)).first()
        assert obj is not None
        return obj.id


def _create_area(client: FlaskClient, name: str, description: str = "") -> None:
    resp = client.post(
        "/planning/areas",
        data={"csrf_token": _token(client), "name": name, "description": description},
    )
    assert resp.status_code == 302


def _create_scope(client: FlaskClient, area_id: int, name: str, sequence: int = 1) -> None:
    resp = client.post(
        "/planning/scopes",
        data={
            "csrf_token": _token(client),
            "area_id": str(area_id),
            "area": str(area_id),
            "name": name,
        },
    )
    assert resp.status_code == 302


def _create_item(
    client: FlaskClient,
    *,
    area_id: int,
    scope_id: int,
    type_id: int,
    qty: str,
    installed: str = "0",
    daily: str = "6",
    team_ids: list[int] | None = None,
    team_daily: dict[int, str] | None = None,
    overridden: bool = False,
    start: str = "",
):
    data = {
        "csrf_token": _token(client),
        "area_id": str(area_id),
        "area": str(area_id),
        "scope_id": str(scope_id),
        "type_id": str(type_id),
        "qty_target": qty,
        "installed_to_date": installed,
        "daily_plan_per_team": daily,
        "is_overridden": "1" if overridden else "",
        "planned_start_date": start,
    }
    if team_ids:
        data["team_ids"] = [str(t) for t in team_ids]
    for tid, rate in (team_daily or {}).items():
        data[f"team_daily_plan_{tid}"] = rate
    return client.post("/planning/items", data=data)


# --------------------------------------------------------------------------
# Autentikasi & halaman
# --------------------------------------------------------------------------
def test_planning_requires_login(app: Flask) -> None:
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
    resp = client.get("/planning")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_planning_page_loads(client: FlaskClient) -> None:
    resp = client.get("/planning")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Area &amp; Pekerjaan" in html
    assert "Belum ada area" in html


def test_planning_displays_codes_only_in_item_table(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area Proses")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Instalasi Pipa")
    _create_type(client, "Support")
    result = _create_item(
        client,
        area_id=area_id,
        scope_id=_scope_id(app, "Instalasi Pipa"),
        type_id=_type_id(app, "Support"),
        qty="10",
        installed="10",
        daily="",
        start="2026-01-05",
    )
    assert result.status_code == 302

    html = client.get(f"/planning?area={area_id}").get_data(as_text=True)
    assert '<h2 id="activeAreaTitle">Area Proses</h2>' in html
    assert 'data-scope-search="instalasi pipa"' in html
    assert "AREA-01" not in html
    assert "SC-01" not in html
    assert '<span class="cell-note">Kode: SUPPORT</span>' in html
    assert re.search(r'<option [^>]*>Support \(Unit\)</option>', html)


def test_area_tab_switch_is_progressive(client: FlaskClient, app: Flask) -> None:
    """Pindah tab area tanpa reload: tautan tetap jalan tanpa JS, JS swapping aktif."""
    _create_area(client, "Area A")
    _create_area(client, "Area B")
    html = client.get("/planning").get_data(as_text=True)
    with _session(app) as s:
        ids = [row.id for row in s.scalars(select(FacilityArea).order_by(FacilityArea.id))]
    assert len(ids) == 2
    # Tab tetap tautan biasa (href ?area=ID) agar tetap berfungsi tanpa JavaScript.
    for area_id in ids:
        assert f'href="/planning?area={area_id}"' in html
    # Skrip penukar dimuat untuk jalur AJAX.
    assert "js/planning.js" in html
    # Area terpilih ditandai untuk fokus/setelah swap.
    assert 'aria-current="page"' in html


def test_planning_json_exposes_areas_for_edit(client: FlaskClient, app: Flask) -> None:
    # Regresi: planning.js membaca planning.areas untuk mengisi form Edit Area;
    # tanpa key ini handler kebab "Edit area" melempar TypeError dan modal
    # tidak muncul.
    _create_area(client, "Area Proses", "Zona proses produksi")
    html = client.get("/planning").get_data(as_text=True)
    blob = re.search(
        r'<script id="planningData" type="application/json">(.*?)</script>',
        html,
        re.DOTALL,
    ).group(1)
    data = json.loads(blob)
    assert [a["name"] for a in data["areas"]] == ["Area Proses"]
    assert data["areas"][0]["description"] == "Zona proses produksi"
    assert data["areas"][0]["id"]


# --------------------------------------------------------------------------
# Area
# --------------------------------------------------------------------------
def test_create_area(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area Proses", "Zona proses produksi")
    with _session(app) as s:
        area = _one(s, FacilityArea)
        assert area is not None
        assert area.name == "Area Proses"
        assert area.code == "AREA-01"
        assert area.description == "Zona proses produksi"


def test_create_area_requires_name(client: FlaskClient, app: Flask) -> None:
    resp = client.post(
        "/planning/areas", data={"csrf_token": _token(client), "name": "   "}
    )
    assert resp.status_code == 400
    assert "Nama area wajib diisi" in resp.get_data(as_text=True)
    with _session(app) as s:
        assert _one(s, FacilityArea) is None


def test_area_codes_increment(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area A")
    _create_area(client, "Area B")
    with _session(app) as s:
        codes = sorted(a.code for a in s.scalars(select(FacilityArea)))
        assert codes == ["AREA-01", "AREA-02"]


# --------------------------------------------------------------------------
# Cakupan: urutan otomatis dari tanggal, tanpa nomor urut manual
# --------------------------------------------------------------------------
def test_scope_creation_order_is_internal(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    _create_scope(client, area_id, "Cakupan 2", 2)
    _create_scope(client, area_id, "Cakupan 3", 1)  # nomor lama diabaikan
    with _session(app) as s:
        rows = list(s.scalars(select(Scope).order_by(Scope.sequence_order)))
        assert [r.name for r in rows] == ["Cakupan 1", "Cakupan 2", "Cakupan 3"]
        assert [r.sequence_order for r in rows] == [1, 2, 3]
        assert [r.code for r in rows] == ["SC-01", "SC-02", "SC-03"]


def test_scope_move_route_is_gone(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    _create_scope(client, area_id, "Cakupan 2", 2)
    second = _scope_id(app, "Cakupan 2")
    resp = client.post(
        f"/planning/scopes/{second}/move",
        data={"csrf_token": _token(client), "direction": "-1", "area": str(area_id)},
    )
    assert resp.status_code == 404
    with _session(app) as s:
        rows = list(s.scalars(select(Scope).order_by(Scope.sequence_order)))
        assert [r.name for r in rows] == ["Cakupan 1", "Cakupan 2"]


def test_scope_delete_keeps_remaining_order(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    _create_scope(client, area_id, "Cakupan 2", 2)
    _create_scope(client, area_id, "Cakupan 3", 3)
    first = _scope_id(app, "Cakupan 1")
    resp = client.post(
        f"/planning/scopes/{first}/delete",
        data={"csrf_token": _token(client), "area": str(area_id)},
    )
    assert resp.status_code == 302
    with _session(app) as s:
        rows = list(s.scalars(select(Scope).order_by(Scope.sequence_order)))
        assert [r.name for r in rows] == ["Cakupan 2", "Cakupan 3"]
        assert [r.sequence_order for r in rows] == [2, 3]


# --------------------------------------------------------------------------
# Item: perhitungan, validasi tim, duplikat, sisa
# --------------------------------------------------------------------------
def test_create_item_computes_weight(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    type_id = _type_id(app, "Support")
    team_id = _team_id(app, "SUP-01")

    resp = _create_item(
        client,
        area_id=area_id,
        scope_id=scope_id,
        type_id=type_id,
        qty="100",
        daily="6",
        team_ids=[team_id],
        start="2026-01-05",
    )
    assert resp.status_code == 302
    with _session(app) as s:
        item = _one(s, ScopeWorkItem)
        assert item is not None
        assert item.qty_target == 100_000
        assert item.daily_plan_per_team == 6_000
        assert item.remaining_qty == 100_000
        # 100 / (1 tim * 6) = 17 hari kerja (ceil)
        assert item.duration_workdays == 17
        assert item.weight_percentage == WEIGHT_SCALE  # satu item -> 100%
        # tanggal mulai item pertama menetapkan default_start_date
        settings = s.get(ProjectSettings, 1)
        assert settings is not None
        assert settings.default_start_date == date(2026, 1, 5)


def test_item_uses_per_team_daily_plan(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_type(client, "Welding", "Joint")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_team(client, "SUP-02", "Tim Support 02")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    type_id = _type_id(app, "Support")
    welding_id = _type_id(app, "Welding")
    team_a = _team_id(app, "SUP-01")
    team_b = _team_id(app, "SUP-02")

    resp = _create_item(
        client,
        area_id=area_id,
        scope_id=scope_id,
        type_id=type_id,
        qty="100",
        daily="6",
        team_ids=[team_a, team_b],
        team_daily={team_a: "5", team_b: "3"},
        start="2026-01-05",
    )
    assert resp.status_code == 302
    with _session(app) as s:
        item = _one(s, ScopeWorkItem)
        assert item is not None
        # Kapasitas = 5 + 3 = 8/hari, bukan 2 x 6.
        assert item.duration_workdays == 13
        rates = {
            row.team_id: row.daily_plan
            for row in s.scalars(select(WorkItemTeamAssignment))
        }
        assert rates == {team_a: 5_000, team_b: 3_000}
        first_day = s.scalars(
            select(DailyPlanBucket)
            .where(DailyPlanBucket.plan_date == date(2026, 1, 5))
            .order_by(DailyPlanBucket.team_id)
        ).all()
        assert [(b.team_id, b.planned_qty) for b in first_day] == [
            (team_a, 5_000),
            (team_b, 3_000),
        ]

    resp = _create_item(
        client,
        area_id=area_id,
        scope_id=scope_id,
        type_id=welding_id,
        qty="10",
        daily="6",
        team_ids=[team_a],
        team_daily={team_a: "0"},
        start="2026-01-05",
    )
    assert resp.status_code == 400
    assert "Isi produksi harian untuk setiap tim terpilih" in resp.get_data(
        as_text=True
    )

    resp = _create_item(
        client,
        area_id=area_id,
        scope_id=scope_id,
        type_id=welding_id,
        qty="10",
        daily="",
        team_ids=[team_a],
        start="2026-01-05",
    )
    assert resp.status_code == 400
    assert "Isi produksi harian untuk setiap tim terpilih" in resp.get_data(
        as_text=True
    )


def test_item_requires_active_team_for_remaining(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    type_id = _type_id(app, "Support")
    resp = _create_item(
        client,
        area_id=area_id,
        scope_id=scope_id,
        type_id=type_id,
        qty="100",
        daily="6",
        team_ids=[],
        start="2026-01-05",
    )
    assert resp.status_code == 400
    assert "Pilih minimal satu tim aktif" in resp.get_data(as_text=True)
    with _session(app) as s:
        assert _one(s, ScopeWorkItem) is None


def test_duplicate_type_in_scope_rejected(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    type_id = _type_id(app, "Support")
    team_id = _team_id(app, "SUP-01")
    first = _create_item(
        client, area_id=area_id, scope_id=scope_id, type_id=type_id,
        qty="100", daily="6", team_ids=[team_id], start="2026-01-05",
    )
    assert first.status_code == 302
    second = _create_item(
        client, area_id=area_id, scope_id=scope_id, type_id=type_id,
        qty="50", daily="6", team_ids=[team_id],
    )
    assert second.status_code == 400
    assert "sudah ada di cakupan ini" in second.get_data(as_text=True)


def test_second_scope_same_type_chains_without_start(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    _create_scope(client, area_id, "Cakupan 2", 2)
    scope1 = _scope_id(app, "Cakupan 1")
    scope2 = _scope_id(app, "Cakupan 2")
    type_id = _type_id(app, "Support")
    team_id = _team_id(app, "SUP-01")

    first = _create_item(
        client, area_id=area_id, scope_id=scope1, type_id=type_id,
        qty="100", daily="6", team_ids=[team_id], start="2026-01-05",
    )
    assert first.status_code == 302
    # Item sejenis di cakupan berikutnya tidak wajib tanggal mulai (estafet).
    second = _create_item(
        client, area_id=area_id, scope_id=scope2, type_id=type_id,
        qty="60", daily="6", team_ids=[team_id],
    )
    assert second.status_code == 302
    with _session(app) as s:
        items = list(s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)))
        assert len(items) == 2
        # item kedua mulai setelah item pertama selesai
        assert items[1].estimated_end_date is not None


def test_delete_item_rebalances_weight(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_type(client, "Welding", "Joint")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    support = _type_id(app, "Support")
    welding = _type_id(app, "Welding")
    team_id = _team_id(app, "SUP-01")

    _create_item(client, area_id=area_id, scope_id=scope_id, type_id=support,
                 qty="100", daily="6", team_ids=[team_id], start="2026-01-05")
    _create_item(client, area_id=area_id, scope_id=scope_id, type_id=welding,
                 qty="60", daily="5", team_ids=[team_id], start="2026-01-05")
    with _session(app) as s:
        total = sum(i.weight_percentage for i in s.scalars(select(ScopeWorkItem)))
        assert total == WEIGHT_SCALE
        first = s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)).first()
        assert first is not None
        first_id = first.id
    resp = client.post(
        f"/planning/items/{first_id}/delete",
        data={"csrf_token": _token(client), "area": str(area_id)},
    )
    assert resp.status_code == 302
    with _session(app) as s:
        remaining = list(s.scalars(select(ScopeWorkItem)))
        assert len(remaining) == 1
        assert remaining[0].weight_percentage == WEIGHT_SCALE


# --------------------------------------------------------------------------
# Pratinjau (FR11): rumus sama dengan mesin
# --------------------------------------------------------------------------
def test_preview_matches_engine(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    type_id = _type_id(app, "Support")
    team_id = _team_id(app, "SUP-01")

    resp = client.post(
        "/planning/items/preview",
        data={
            "csrf_token": _token(client),
            "scope_id": str(scope_id),
            "type_id": str(type_id),
            "qty_target": "100",
            "installed_to_date": "10",
            "daily_plan_per_team": "6",
            "team_ids": [str(team_id)],
        },
    )
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    preview = data["preview"]
    expected = compute_metrics(
        qty_target=100_000, installed_to_date=10_000, daily_plans=[6_000]
    )
    assert preview["remaining"] == expected.remaining
    assert preview["duration"] == expected.dur_rem
    assert preview["capacity"] == expected.capacity
    assert preview["weight"] == 100.0  # satu-satunya item
    assert preview["uom"] == "Unit"


def test_preview_rejects_bad_ids(client: FlaskClient) -> None:
    resp = client.post(
        "/planning/items/preview",
        data={"csrf_token": _token(client), "scope_id": "x", "type_id": "y"},
    )
    assert resp.status_code == 400
    assert resp.get_json()["ok"] is False


def test_preview_uses_per_team_daily_plan(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_team(client, "SUP-02", "Tim Support 02")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    type_id = _type_id(app, "Support")
    team_a = _team_id(app, "SUP-01")
    team_b = _team_id(app, "SUP-02")

    resp = client.post(
        "/planning/items/preview",
        data={
            "csrf_token": _token(client),
            "scope_id": str(scope_id),
            "type_id": str(type_id),
            "qty_target": "100",
            "installed_to_date": "0",
            "daily_plan_per_team": "6",
            "team_ids": [str(team_a), str(team_b)],
            f"team_daily_plan_{team_a}": "5",
            f"team_daily_plan_{team_b}": "3",
        },
    )
    assert resp.status_code == 200
    preview = resp.get_json()["preview"]
    assert preview["capacity"] == 8_000
    assert preview["duration"] == 13
    assert preview["team_count"] == 2


def test_preview_excludes_edited_item_so_weight_matches_saved(
    client: FlaskClient, app: Flask
) -> None:
    _create_type(client, "Support", "Unit")
    _create_type(client, "Welding", "Joint")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    support = _type_id(app, "Support")
    welding = _type_id(app, "Welding")
    team_id = _team_id(app, "SUP-01")
    _create_item(client, area_id=area_id, scope_id=scope_id, type_id=support,
                 qty="100", daily="6", team_ids=[team_id], start="2026-01-05")
    _create_item(client, area_id=area_id, scope_id=scope_id, type_id=welding,
                 qty="60", daily="5", team_ids=[team_id], start="2026-01-05")
    with _session(app) as s:
        first = s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)).first()
        assert first is not None
        first_id = first.id
        saved_weight = round(first.weight_percentage / 1_000_000, 2)

    data = {
        "csrf_token": _token(client),
        "scope_id": str(scope_id),
        "type_id": str(support),
        "qty_target": "100",
        "installed_to_date": "0",
        "daily_plan_per_team": "6",
        "team_ids": [str(team_id)],
        "item_id": str(first_id),
    }
    resp = client.post("/planning/items/preview", data=data)
    assert resp.status_code == 200
    # Item yang sedang diedit tidak boleh dihitung dua kali.
    assert resp.get_json()["preview"]["weight"] == saved_weight


def test_preview_end_date_matches_engine(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    type_id = _type_id(app, "Support")
    team_id = _team_id(app, "SUP-01")
    resp = _create_item(
        client, area_id=area_id, scope_id=scope_id, type_id=type_id,
        qty="100", installed="10", daily="6", team_ids=[team_id],
        overridden=True, start="2026-01-05",
    )
    assert resp.status_code == 302
    with _session(app) as s:
        saved = s.scalars(select(ScopeWorkItem)).one()
        saved_id, saved_end = saved.id, saved.estimated_end_date
    assert saved_end is not None

    resp = client.post(
        "/planning/items/preview",
        data={
            "csrf_token": _token(client),
            "item_id": str(saved_id),
            "scope_id": str(scope_id),
            "type_id": str(type_id),
            "qty_target": "100",
            "installed_to_date": "10",
            "daily_plan_per_team": "6",
            "team_ids": [str(team_id)],
            "is_overridden": "1",
            "planned_start_date": "2026-01-05",
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["preview"]["end"] == saved_end.isoformat()

    # Item di cakupan lain memakai tanggal mulainya sendiri, bukan estafet.
    _create_scope(client, area_id, "Cakupan 2", 2)
    second_scope = _scope_id(app, "Cakupan 2")
    resp = _create_item(
        client, area_id=area_id, scope_id=second_scope, type_id=type_id,
        qty="60", daily="5", team_ids=[team_id], start="2026-02-02",
    )
    assert resp.status_code == 302
    with _session(app) as s:
        second = s.scalars(
            select(ScopeWorkItem).where(ScopeWorkItem.scope_id == second_scope)
        ).one()
        second_id = second.id
        second_start = second.planned_start_date
        second_end = second.estimated_end_date
    assert second_start == date(2026, 2, 2)
    assert second_end is not None and second_end >= date(2026, 2, 2)

    resp = client.post(
        "/planning/items/preview",
        data={
            "csrf_token": _token(client),
            "item_id": str(second_id),
            "scope_id": str(second_scope),
            "type_id": str(type_id),
            "qty_target": "60",
            "installed_to_date": "0",
            "daily_plan_per_team": "5",
            "team_ids": [str(team_id)],
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["preview"]["end"] == second_end.isoformat()


# --------------------------------------------------------------------------
# Lock
# --------------------------------------------------------------------------
def test_lock_blocks_mutation(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area A")
    token = _token(client)
    resp = client.post("/planning/lock", data={"csrf_token": token, "locked": "1"})
    assert resp.status_code == 302
    with _session(app) as s:
        settings = s.get(ProjectSettings, 1)
        assert settings is not None and settings.is_baseline_locked == 1
    # mutasi ditolak 409 saat terkunci
    blocked = client.post(
        "/planning/areas", data={"csrf_token": token, "name": "Area B"}
    )
    assert blocked.status_code == 409
    assert "Baseline terkunci" in blocked.get_data(as_text=True)


# --------------------------------------------------------------------------
# Jadwal berbasis tanggal + guard tumpang tindih
# --------------------------------------------------------------------------
def test_planning_scopes_sorted_by_schedule_date(
    client: FlaskClient, app: Flask
) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan Lambat", 1)
    _create_scope(client, area_id, "Cakupan Awal", 2)
    late_scope = _scope_id(app, "Cakupan Lambat")
    early_scope = _scope_id(app, "Cakupan Awal")
    type_id = _type_id(app, "Support")
    team_id = _team_id(app, "SUP-01")

    assert _create_item(
        client, area_id=area_id, scope_id=late_scope, type_id=type_id,
        qty="10", daily="2", team_ids=[team_id], start="2026-02-02",
    ).status_code == 302
    assert _create_item(
        client, area_id=area_id, scope_id=early_scope, type_id=type_id,
        qty="10", daily="2", team_ids=[team_id], start="2026-01-05",
    ).status_code == 302

    html = client.get(f"/planning?area={area_id}").get_data(as_text=True)
    assert html.index("Cakupan Awal") < html.index("Cakupan Lambat")


def test_planning_lists_completed_scope_by_effective_date(
    client: FlaskClient, app: Flask
) -> None:
    _create_type(client, "Support")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    for name in ("Tanpa Jadwal", "Mulai Senin", "Mulai Minggu"):
        _create_scope(client, area_id, name)
    type_id = _type_id(app, "Support")
    for name, start in (("Mulai Minggu", "2026-01-04"), ("Mulai Senin", "2026-01-05")):
        assert _create_item(
            client, area_id=area_id, scope_id=_scope_id(app, name), type_id=type_id,
            qty="10", installed="10", daily="", team_ids=[], start=start,
        ).status_code == 302

    html = client.get(f"/planning?area={area_id}").get_data(as_text=True)
    headings = re.findall(r'<h3 id="scopeHeading\d+">([^<]+)</h3>', html)
    assert headings == ["Mulai Senin", "Mulai Minggu", "Tanpa Jadwal"]
    sunday_card = html.split(">Mulai Minggu</h3>", 1)[1].split("</article>", 1)[0]
    assert "Periode rencana: 5 Jan 2026" in sunday_card
    assert re.findall(r'class="cell-number" data-label="No\.">(\d+)</td>', html) == ["1", "1"]
    empty_card = html.split(">Tanpa Jadwal</h3>", 1)[1].split("</article>", 1)[0]
    assert '<p class="scope-empty">Belum ada item pekerjaan di cakupan ini.</p>' in empty_card
    assert html.count('id="itemTeamsErr"') == 1
    assert 'id="scopeCountBadge"' in html
    assert "Belum dijadwalkan" in html


def test_planning_warns_overlapping_team(
    client: FlaskClient, app: Flask, monkeypatch: pytest.MonkeyPatch
) -> None:
    _create_type(client, "Support", "Unit")
    _create_type(client, "Welding", "Joint")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    scope_id = _scope_id(app, "Cakupan 1")
    team_id = _team_id(app, "SUP-01")
    _create_area(client, "Area B")
    with _session(app) as s:
        other_area_id = s.scalar(select(FacilityArea.id).where(FacilityArea.name == "Area B"))
    assert other_area_id is not None
    _create_scope(client, other_area_id, "Cakupan luar")
    other_scope_id = _scope_id(app, "Cakupan luar")
    assert _create_item(
        client, area_id=other_area_id, scope_id=other_scope_id,
        type_id=_type_id(app, "Support"), qty="10", daily="2",
        team_ids=[team_id], start="2026-01-05",
    ).status_code == 302

    # Dua item dengan tim yang sama pada rentang tanggal yang bertumpuk.
    assert _create_item(
        client, area_id=area_id, scope_id=scope_id,
        type_id=_type_id(app, "Support"), qty="10", daily="2",
        team_ids=[team_id], start="2026-01-05",
    ).status_code == 302
    draft = {
        "csrf_token": _token(client),
        "scope_id": str(scope_id),
        "type_id": str(_type_id(app, "Welding")),
        "qty_target": "10",
        "team_ids": [str(team_id)],
        f"team_daily_plan_{team_id}": "2",
        "planned_start_date": "2026-01-06",
    }
    preview = client.post("/planning/items/preview", data=draft)
    assert preview.json["preview"]["conflict_check"] == "checked"
    # Each plan takes five steps, but their combined preview exceeds the budget.
    with monkeypatch.context() as patch:
        patch.setattr("smp.services.engine.PREVIEW_WORK_LIMIT", 9)
        limited = client.post("/planning/items/preview", data=draft).json["preview"]
    assert limited["conflict_check"] == "unavailable"
    assert limited["conflicts"] == []
    assert preview.json["preview"]["conflicts"] == [
        {
            "team_id": team_id,
            "team": "Tim Support 01",
            "item": "Cakupan 1 (Support)",
            "start": "2026-01-06",
            "end": "2026-01-09",
            "days": 4,
        }
    ]
    _create_team(client, "SUP-02", "Tim Support 02")
    second = _team_id(app, "SUP-02")
    two_teams = {
        **draft, "area_id": str(area_id), "schedule_by_team": "1",
        "team_ids": [str(team_id), str(second)], f"team_start_{team_id}": "2026-01-06",
    }
    for fields in (
        {f"team_start_{second}": "2026-01-05"},
        {f"team_daily_plan_{second}": "2"},
    ):
        incomplete = {**two_teams, **fields}
        result = client.post("/planning/items/preview", data=incomplete).json["preview"]
        assert result["conflict_check"] == "partial"
        assert result["conflicts"] == preview.json["preview"]["conflicts"]
        assert result["start"] is None and result["end"] is None
        assert result["unallocated"] == 0
        assert client.post("/planning/items", data=incomplete).status_code == 400

    ready = {**two_teams, f"team_daily_plan_{second}": "2", f"team_start_{second}": "2026-01-06"}
    result = client.post("/planning/items/preview", data=ready).json["preview"]
    assert result["conflict_check"] == "checked"
    assert [conflict["team_id"] for conflict in result["conflicts"]] == [team_id]
    assert result["end"] == "2026-01-08"

    with _session(app) as s:
        assert len(list(s.scalars(select(ScopeWorkItem)))) == 2
    outside = client.get(f"/planning?area={other_area_id}").get_data(as_text=True)
    assert "Tumpang tindih jadwal tim terdeteksi" not in outside
    assert 'class="badge badge-warning-subtle planning-conflict-badge"' not in outside
    assert client.post(
        "/planning/items/preview", data={**draft, "planned_start_date": "2026-02-02"}
    ).json["preview"]["conflicts"] == []
    assert _create_item(
        client, area_id=area_id, scope_id=scope_id,
        type_id=_type_id(app, "Welding"), qty="10", daily="2",
        team_ids=[team_id], start="2026-01-06",
    ).status_code == 302
    with _session(app) as s:
        edit_id = s.scalar(select(ScopeWorkItem.id).where(
            ScopeWorkItem.work_item_type_id == int(draft["type_id"])
        ))
    assert client.post(
        "/planning/items/preview",
        data={**draft, "item_id": str(edit_id), "planned_start_date": "2026-02-02"},
    ).json["preview"]["conflicts"] == []

    html = client.get(f"/planning?area={area_id}").get_data(as_text=True)
    assert "Tumpang tindih jadwal tim terdeteksi" in html
    assert "Cakupan 1 (Support)" in html
    assert "Cakupan 1 (Welding)" in html
    assert re.findall(r'class="cell-number" data-label="No\.">(\d+)</td>', html) == ["1", "2"]

    # The same item type and team in a different, non-overlapping scope must not be marked.
    _create_scope(client, area_id, "Cakupan 2")
    assert _create_item(
        client, area_id=area_id, scope_id=_scope_id(app, "Cakupan 2"),
        type_id=_type_id(app, "Support"), qty="10", daily="2",
        team_ids=[team_id], start="2026-02-02",
    ).status_code == 302
    html = client.get(f"/planning?area={area_id}").get_data(as_text=True)
    rows = re.findall(r'<tr[^>]*\bdata-item-row\b[^>]*>(.*?)</tr>', html, re.DOTALL)
    assert len(rows) == 3
    assert ["Jadwal bentrok" in row for row in rows] == [True, True, False]


def test_team_assignment_dates_limit_shared_volume(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Pipa")
    _create_team(client, "A", "Tim A")
    _create_team(client, "B", "Tim B")
    _create_area(client, "Off Plot Barat")
    area_id = _area_id(app)
    _create_scope(client, area_id, "CTI06")
    a, b = _team_id(app, "A"), _team_id(app, "B")
    draft = {
        "csrf_token": _token(client), "area": str(area_id), "area_id": str(area_id),
        "scope_id": str(_scope_id(app, "CTI06")), "type_id": str(_type_id(app, "Pipa")),
        "qty_target": "34", "installed_to_date": "0", "planned_start_date": "2026-01-04",
        "team_ids": [str(a), str(b)], f"team_daily_plan_{a}": "5", f"team_daily_plan_{b}": "10",
        f"team_start_{b}": "2026-01-07", f"team_end_{b}": "2026-01-07",
    }
    preview = client.post("/planning/items/preview", data=draft).get_json()["preview"]
    assert preview["start"] == "2026-01-05"
    assert preview["end"] == "2026-01-09"
    assert preview["unallocated"] == 0
    assert preview["team_durations"] == [
        {"team_id": a, "team": "Tim A", "days": 5, "window_start": None, "window_end": None},
        {"team_id": b, "team": "Tim B", "days": 1,
         "window_start": "2026-01-07", "window_end": "2026-01-07"},
    ]
    same_days = {**draft, f"team_start_{b}": "2026-01-04", f"team_end_{b}": ""}
    assert client.post("/planning/items/preview", data=same_days).get_json()["preview"][
        "team_durations"
    ] == []
    separate_days = {**draft, "qty_target": "15", f"team_end_{a}": "2026-01-05"}
    assert [row["days"] for row in client.post(
        "/planning/items/preview", data=separate_days
    ).get_json()["preview"]["team_durations"]] == [1, 1]
    late = {**draft, f"team_start_{b}": "2026-12-19", f"team_end_{b}": "2026-12-20"}
    late_preview = client.post("/planning/items/preview", data=late).get_json()["preview"]
    assert late_preview["team_durations"][1] == {
        "team_id": b, "team": "Tim B", "days": 0,
        "window_start": "2026-12-19", "window_end": "2026-12-20",
    }
    weekend = {
        **late, "planned_start_date": "2026-12-18", "qty_target": "25",
        f"team_end_{a}": "2026-12-21",
    }
    weekend_preview = client.post("/planning/items/preview", data=weekend).get_json()["preview"]
    assert weekend_preview["team_durations"][1]["days"] == 1
    assert weekend_preview["duration"] == 3
    assert weekend_preview["calendar_holidays"] == 1  # Sunday
    assert weekend_preview["calendar_holiday_dates"] == ["2026-12-20"]
    assert weekend_preview["end"] == "2026-12-21"
    with _session(app) as s:
        s.add(ProjectCalendarException(
            calendar_date=date(2026, 12, 19), day_type="INACTIVE_SATURDAY",
        ))
        s.commit()
    holiday_preview = client.post("/planning/items/preview", data=weekend).get_json()["preview"]
    assert holiday_preview["team_durations"][1]["days"] == 0
    assert holiday_preview["duration"] == 2
    assert holiday_preview["calendar_holidays"] == 2  # Inactive Saturday and Sunday
    assert holiday_preview["calendar_holiday_dates"] == ["2026-12-19", "2026-12-20"]
    assert holiday_preview["end"] is None
    assert holiday_preview["unallocated"] == 15_000
    invalid = {**draft, f"team_end_{b}": "2026-01-06"}
    assert f"team_end_{b}" in client.post(
        "/planning/items/preview", data=invalid
    ).get_json()["preview"]["team_window_errors"]
    assert client.post("/planning/items", data=invalid).status_code == 400
    assert client.post("/planning/items", data=draft).status_code == 302
    with _session(app) as s:
        item = s.scalar(select(ScopeWorkItem))
        assert item is not None
        item_id = item.id
        assert item.estimated_end_date == date(2026, 1, 9)
        buckets = list(s.scalars(select(DailyPlanBucket)))
        assert sum(row.planned_qty for row in buckets) == 34_000
        assert [row.plan_date for row in buckets if row.team_id == b] == [date(2026, 1, 7)]
        assignment = s.scalar(select(WorkItemTeamAssignment).where(WorkItemTeamAssignment.team_id == b))
        assert assignment is not None and assignment.planned_end_date == date(2026, 1, 7)

    _create_type(client, "Uji")
    assert _create_item(
        client, area_id=area_id, scope_id=int(draft["scope_id"]),
        type_id=_type_id(app, "Uji"), qty="5", daily="5", team_ids=[a], start="2026-01-05",
    ).status_code == 302
    with _session(app) as s:
        successor_id = s.scalar(select(ScopeWorkItem.id).where(ScopeWorkItem.id != item_id))
        assert successor_id is not None
        save_dependency(s, predecessor_id=item_id, successor_id=successor_id, dep_type="FS", lag_days=0)
    with _session(app) as s:
        successor = s.get(ScopeWorkItem, successor_id)
        assert successor is not None and successor.estimated_start_date == date(2026, 1, 10)

    limited = {**draft, "item_id": str(item_id), f"team_end_{a}": "2026-01-06"}
    preview = client.post("/planning/items/preview", data=limited).get_json()["preview"]
    assert preview["start"] == "2026-01-05"
    assert preview["end"] is None
    assert preview["unallocated"] == 14_000
    assert preview["conflict_check"] == "checked"
    assert client.post(f"/planning/items/{item_id}", data=limited).status_code == 302
    with _session(app) as s:
        item = s.get(ScopeWorkItem, item_id)
        assert item is not None and item.estimated_end_date is None
        assert sum(row.planned_qty for row in s.scalars(select(DailyPlanBucket))) == 20_000
        successor = s.get(ScopeWorkItem, successor_id)
        assert successor is not None and successor.estimated_start_date is None


def test_item_requires_start_without_project_default(
    client: FlaskClient, app: Flask
) -> None:
    _create_type(client, "Support", "Unit")
    _create_team(client, "SUP-01", "Tim Support 01")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)

    resp = _create_item(
        client, area_id=area_id, scope_id=_scope_id(app, "Cakupan 1"),
        type_id=_type_id(app, "Support"), qty="10", daily="2",
        team_ids=[_team_id(app, "SUP-01")], start="",
    )
    assert resp.status_code == 400
    assert "Tentukan tanggal mulai item ini" in resp.get_data(as_text=True)


def test_team_schedule_form_derives_item_start(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support")
    _create_team(client, "A", "Tim A")
    _create_team(client, "B", "Tim B")
    _create_area(client, "Off Plot Barat")
    area_id = _area_id(app)
    _create_scope(client, area_id, "CTI06")
    a, b = _team_id(app, "A"), _team_id(app, "B")
    draft = {
        "csrf_token": _token(client), "area_id": str(area_id),
        "scope_id": str(_scope_id(app, "CTI06")), "type_id": str(_type_id(app, "Support")),
        "qty_target": "20", "team_ids": [str(a), str(b)], "schedule_by_team": "1",
        "completed_start": "2026-12-01",
        f"team_daily_plan_{a}": "5", f"team_daily_plan_{b}": "10",
        f"team_start_{a}": "2026-01-05", f"team_start_{b}": "2026-01-07",
    }
    html = client.get(f"/planning?area={area_id}").get_data(as_text=True)
    assert 'name="planned_start_date"' not in html
    invalid = {**draft, f"team_start_{b}": ""}
    resp = client.post("/planning/items", data=invalid)
    assert resp.status_code == 400
    assert "Isi tanggal mulai tim." in resp.get_data(as_text=True)
    assert client.post("/planning/items/preview", data=draft).get_json()["preview"]["end"] == "2026-01-07"
    assert client.post("/planning/items", data=draft).status_code == 302
    with _session(app) as s:
        item = s.scalar(select(ScopeWorkItem))
        assert item is not None
        item_id = item.id
        assert item.planned_start_date == date(2026, 1, 5)
        assert item.estimated_end_date == date(2026, 1, 7)

    moved = {**draft, "item_id": str(item_id), f"team_start_{a}": "2026-01-08"}
    assert client.post("/planning/items/preview", data=moved).get_json()["preview"]["end"] == "2026-01-08"
    assert client.post(f"/planning/items/{item_id}", data=moved).status_code == 302
    with _session(app) as s:
        item = s.get(ScopeWorkItem, item_id)
        assert item is not None
        assert item.planned_start_date == date(2026, 1, 7)
        assert item.estimated_end_date == date(2026, 1, 8)


def test_first_completed_item_can_be_saved_without_a_team(client: FlaskClient, app: Flask) -> None:
    _create_type(client, "Support")
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1")
    draft = {
        "csrf_token": _token(client), "area_id": str(area_id),
        "scope_id": str(_scope_id(app, "Cakupan 1")), "type_id": str(_type_id(app, "Support")),
        "qty_target": "10", "installed_to_date": "10", "schedule_by_team": "1",
    }
    assert client.post("/planning/items", data=draft).status_code == 400
    draft["completed_start"] = "2026-01-05"
    preview = client.post("/planning/items/preview", data=draft).get_json()["preview"]
    assert preview["start"] == preview["end"] == "2026-01-05"
    assert client.post("/planning/items", data=draft).status_code == 302
    with _session(app) as s:
        item = s.scalar(select(ScopeWorkItem))
        assert item is not None
        assert item.planned_start_date == date(2026, 1, 5)
        assert item.remaining_qty == 0
        assert s.scalar(select(WorkItemTeamAssignment)) is None
