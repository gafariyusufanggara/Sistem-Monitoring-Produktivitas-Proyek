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
    FacilityArea,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemType,
)
from smp.services.engine import WEIGHT_SCALE, compute_metrics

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
        "/catalog/types", data={"csrf_token": token, "name": name, "uom": uom}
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
            "sequence": str(sequence),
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
# Cakupan: penomoran rapat, geser, hapus
# --------------------------------------------------------------------------
def test_scope_sequence_dense(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    _create_scope(client, area_id, "Cakupan 2", 2)
    _create_scope(client, area_id, "Cakupan 3", 2)  # sisipkan di posisi 2
    with _session(app) as s:
        rows = list(
            s.scalars(select(Scope).order_by(Scope.sequence_order))
        )
        assert [r.sequence_order for r in rows] == [1, 2, 3]
        assert [r.name for r in rows] == ["Cakupan 1", "Cakupan 3", "Cakupan 2"]
        # Kode mengikuti urutan pembuatan, bukan posisi setelah reorder.
        assert [r.code for r in rows] == ["SC-01", "SC-03", "SC-02"]


def test_scope_move_reorders(client: FlaskClient, app: Flask) -> None:
    _create_area(client, "Area A")
    area_id = _area_id(app)
    _create_scope(client, area_id, "Cakupan 1", 1)
    _create_scope(client, area_id, "Cakupan 2", 2)
    second = _scope_id(app, "Cakupan 2")
    resp = client.post(
        f"/planning/scopes/{second}/move",
        data={"csrf_token": _token(client), "direction": "-1", "area": str(area_id)},
    )
    assert resp.status_code == 302
    with _session(app) as s:
        rows = list(s.scalars(select(Scope).order_by(Scope.sequence_order)))
        assert [r.name for r in rows] == ["Cakupan 2", "Cakupan 1"]
        assert [r.sequence_order for r in rows] == [1, 2]


def test_scope_delete_renumbers(client: FlaskClient, app: Flask) -> None:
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
        assert [r.sequence_order for r in rows] == [1, 2]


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
        qty_target=100_000, installed_to_date=10_000, daily_plan=6_000, n_teams=1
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

    # Item berikutnya tanpa kunci tanggal wajib mengikuti rantai estafet.
    _create_scope(client, area_id, "Cakupan 2", 2)
    second_scope = _scope_id(app, "Cakupan 2")
    resp = _create_item(
        client, area_id=area_id, scope_id=second_scope, type_id=type_id,
        qty="60", daily="5", team_ids=[team_id],
    )
    assert resp.status_code == 302
    with _session(app) as s:
        chained = s.scalars(
            select(ScopeWorkItem).where(ScopeWorkItem.scope_id == second_scope)
        ).one()
        chained_id, chained_end = chained.id, chained.estimated_end_date
    assert chained_end is not None and chained_end > saved_end

    resp = client.post(
        "/planning/items/preview",
        data={
            "csrf_token": _token(client),
            "item_id": str(chained_id),
            "scope_id": str(second_scope),
            "type_id": str(type_id),
            "qty_target": "60",
            "installed_to_date": "0",
            "daily_plan_per_team": "5",
            "team_ids": [str(team_id)],
        },
    )
    assert resp.status_code == 200
    assert resp.get_json()["preview"]["end"] == chained_end.isoformat()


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
