"""Uji Dashboard (F07): ringkasan hasil, state kosong, dan tombol Kunci Baseline."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp import create_app
from smp.models import FacilityArea, ProjectSettings, Scope, Team, WorkItemType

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


def _session(app: Flask) -> Session:
    return Session(app.extensions["smp_engine"])


def _get_id(app: Flask, model: type, column: str, value: str) -> int:
    with _session(app) as s:
        obj = s.scalars(select(model).where(getattr(model, column) == value)).first()
        assert obj is not None
        return obj.id


def _seed(client: FlaskClient, app: Flask) -> None:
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


def test_dashboard_requires_login(app: Flask) -> None:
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
    resp = client.get("/")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_dashboard_empty_state(client: FlaskClient) -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Belum ada data baseline" in html
    assert "Belum ada tim terdaftar" in html
    assert "0,00%" in html


def test_dashboard_reads_result_tables(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "dari total 100,00 persen" in html
    assert "Progres area" in html
    assert "0,00% dari total proyek" in html
    assert "Area A" in html
    assert "Cakupan 1" in html
    assert "Tim Support 01" in html
    # 100 unit / (1 tim x 6/hari) = 17 hari kerja, mulai Senin 5 Jan 2026.
    assert "23 Jan 2026" in html
    # 5–23 Jan 2026: 19 hari kalender, 3 minggu, 1 bulan, 17 hari kerja.
    assert "19 <span class=\"kpi-unit\">hari kalender</span>" in html
    assert "3 minggu, 1 bulan" in html
    assert "17 hari kerja" in html
    assert "Belum ada data baseline" not in html
    assert "Man-Hours" not in html


def test_dashboard_lock_toggle(client: FlaskClient, app: Flask) -> None:
    token = _csrf(client.get("/").get_data(as_text=True))
    resp = client.post("/lock", data={"csrf_token": token, "locked": "1"})
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/"
    with _session(app) as s:
        settings = s.get(ProjectSettings, 1)
        assert settings is not None
        assert settings.is_baseline_locked == 1
    html = client.get("/").get_data(as_text=True)
    assert "Baseline Dikunci" in html
    assert "Buka Kunci" in html


def test_design_layer_and_icon_sprite_are_loaded(client: FlaskClient) -> None:
    """Lapisan polish dan sprite ikon dimuat agar header dan tombol konsisten."""
    html = client.get("/").get_data(as_text=True)
    assert "css/polish.css" in html
    assert 'id="i-plus"' in html
    assert 'class="page-icon"' in html
