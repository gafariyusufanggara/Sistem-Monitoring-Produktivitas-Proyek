"""Uji Rencana Progress (F07): Kurva-S, matriks periode, filter area/granularitas."""

from __future__ import annotations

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


def _seed(client: FlaskClient, app: Flask) -> int:
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    client.post(
        "/catalog/types",
        data={"csrf_token": token, "name": "Support", "uom": "Unit"},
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
    return area_id


def test_progress_requires_login(app: Flask) -> None:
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
    resp = client.get("/progress")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_progress_empty_state(client: FlaskClient) -> None:
    resp = client.get("/progress")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "Belum ada bucket rencana" in html
    assert "Belum ada periode" in html


def test_progress_daily_reads_result_tables(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    resp = client.get("/progress?gran=DAILY")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "5 Jan 2026" in html
    assert "Area A" in html
    assert "Support" in html
    # Kumulatif akhir mencapai target bobot proyek.
    assert "100,00%" in html
    assert 'data-label="Kumulatif">100,00%</td>' in html
    assert "polyline" in html
    # Satuan periode mengikuti granularitas yang dipilih.
    assert '<span class="progress-stat-unit">hari</span>' in html
    assert "23 Jan 2026" in html
    assert "Belum ada bucket rencana" not in html
    assert "Man-Hours" not in html


def test_progress_output_keeps_mixed_units_and_zero_values(
    client: FlaskClient, app: Flask
) -> None:
    area_id = _seed(client, app)
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    resp = client.post(
        "/catalog/types",
        data={"csrf_token": token, "name": "Coating", "uom": "m²"},
    )
    assert resp.status_code == 302
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    assert (
        client.post(
            "/catalog/types",
            data={"csrf_token": token, "name": "Welding", "uom": "Joint"},
        ).status_code
        == 302
    )
    token = _csrf(client.get("/catalog").get_data(as_text=True))
    assert (
        client.post(
            "/catalog/teams",
            data={
                "csrf_token": token,
                "code": "COAT-01",
                "name": "Tim Coating",
                "headcount": "6",
                "primary_type_id": "",
                "status": "ACTIVE",
            },
        ).status_code
        == 302
    )
    token = _csrf(client.get("/planning").get_data(as_text=True))
    assert (
        client.post(
            "/planning/items",
            data={
                "csrf_token": token,
                "area_id": str(area_id),
                "area": str(area_id),
                "scope_id": str(_get_id(app, Scope, "name", "Cakupan 1")),
                "type_id": str(_get_id(app, WorkItemType, "name", "Coating")),
                "qty_target": "100",
                "installed_to_date": "0",
                "daily_plan_per_team": "6",
                "planned_start_date": "2026-01-05",
                "team_ids": [str(_get_id(app, Team, "code", "COAT-01"))],
            },
        ).status_code
        == 302
    )

    for gran in ("DAILY", "WEEKLY", "MONTHLY"):
        html = client.get(f"/progress?area={area_id}&gran={gran}").get_data(
            as_text=True
        )
        row = re.search(
            r'<tr data-key="[^"]+" data-action="select-period">(.*?)</tr>',
            html,
            re.DOTALL,
        )
        assert row
        assert re.search(
            r"<span>Support</span><strong>[1-9][^<]* Unit</strong>", row.group(1)
        )
        assert re.search(
            r"<span>Coating</span><strong>[1-9][^<]* m²</strong>", row.group(1)
        )
        assert re.search(r"<span>Welding</span><strong>0 Joint</strong>", row.group(1))
        assert "Lihat 1 jenis lainnya" in row.group(1)
        assert 'data-label="Kumulatif"' in row.group(1)


def test_progress_monthly_and_area_filter(client: FlaskClient, app: Flask) -> None:
    area_id = _seed(client, app)
    monthly = client.get("/progress?gran=MONTHLY").get_data(as_text=True)
    assert "Januari 2026" in monthly
    assert '<span class="progress-stat-unit">bulan</span>' in monthly
    weekly = client.get("/progress?gran=WEEKLY").get_data(as_text=True)
    assert '<span class="progress-stat-unit">minggu</span>' in weekly
    filtered = client.get(f"/progress?area={area_id}&gran=WEEKLY").get_data(
        as_text=True
    )
    assert "Area A" in filtered
    assert "card-scope" in filtered
    # Granularitas tidak valid jatuh ke mingguan.
    fallback = client.get("/progress?gran=TAHUNAN").get_data(as_text=True)
    assert "Minggu" in fallback


def test_progress_area_filter_marks_area_target(
    client: FlaskClient, app: Flask
) -> None:
    """Filter area: kurva berhenti di bobot area, jadi targetnya digambar eksplisit."""
    area_a = _seed(client, app)
    token = _csrf(client.get("/planning").get_data(as_text=True))
    client.post(
        "/planning/areas",
        data={"csrf_token": token, "name": "Area B", "description": ""},
    )
    area_b = _get_id(app, FacilityArea, "name", "Area B")
    token = _csrf(client.get("/planning").get_data(as_text=True))
    client.post(
        "/planning/scopes",
        data={
            "csrf_token": token,
            "area_id": str(area_b),
            "area": str(area_b),
            "name": "Cakupan 2",
            "sequence": "1",
        },
    )
    scope_b = _get_id(app, Scope, "name", "Cakupan 2")
    type_id = _get_id(app, WorkItemType, "name", "Support")
    team_id = _get_id(app, Team, "code", "SUP-01")
    token = _csrf(client.get("/planning").get_data(as_text=True))
    resp = client.post(
        "/planning/items",
        data={
            "csrf_token": token,
            "area_id": str(area_b),
            "area": str(area_b),
            "scope_id": str(scope_b),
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

    filtered = client.get(f"/progress?area={area_a}").get_data(as_text=True)
    assert 'class="sc-target"' in filtered
    assert "Target 50,00%" in filtered
    assert "Target kumulatif area (dari 100% proyek)" in filtered
    assert 'class="sc-target"' not in client.get("/progress").get_data(as_text=True)


def test_progress_period_switch_is_progressive(client: FlaskClient, app: Flask) -> None:
    """Pindah periode tanpa reload: tautan tetap jalan tanpa JS, JS swapping aktif."""
    _seed(client, app)
    html = client.get("/progress").get_data(as_text=True)
    # Tombol granularitas tetap tautan biasa agar tetap berfungsi tanpa JavaScript.
    for gran in ("DAILY", "WEEKLY", "MONTHLY"):
        assert f'href="/progress?gran={gran}&amp;area=ALL"' in html
    # Skrip penukar dimuat untuk jalur AJAX; area terpilih ditandai untuk fokus.
    assert "js/progress.js" in html
    assert 'aria-current="page"' in html


def test_chart_labels_stay_readable_when_dense() -> None:
    from smp.services.progress import _build_chart

    values = [5.0 + index * 2 for index in range(43)]
    keys = [None, *[f"k{index}" for index in range(1, 43)]]
    chart = _build_chart(
        values,
        [(str(index), str(index)) for index in range(1, 43)],
        "Awal",
        keys,
        [0.0] * 43,
        [0] * 43,
    )
    assert len(chart.points) == 43
    assert chart.points[1].key == "k1"
    assert chart.points[0].band_x0 == chart.pad_l
    assert chart.points[-1].band_x1 == pytest.approx(chart.pad_l + chart.plot_w)
    assert chart.points[0].show_x and chart.points[-1].show_x
    # Titik periode pertama terlalu rapat dengan label "Awal".
    assert not chart.points[1].show_x
    assert sum(point.show_x for point in chart.points) <= 12
    assert chart.points[0].anchor == "start" and chart.points[-1].anchor == "end"


def test_chart_marks_peak_period() -> None:
    from smp.services.progress import _build_chart

    chart = _build_chart(
        [5.0, 8.0, 11.0, 14.0],
        [(f"P{index}", f"P{index}") for index in range(1, 5)],
        "Awal",
        [None, "k1", "k2", "k3"],
        [0.0, 3.0, 1.0, 2.0],
        [0, 6, 6, 6],
        peak_key="k2",
    )
    assert [point.is_peak for point in chart.points] == [False, False, True, False]
