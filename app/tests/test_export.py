"""Uji ekspor Excel laporan Rencana Kerja (TRD FR15, AC9)."""

from __future__ import annotations

import io
import re
from datetime import date
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
from openpyxl import load_workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp import create_app
from smp.models import (
    FacilityArea,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.calendar import save_holiday
from smp.services.engine import recalculate

PASSWORD = "rahasia-panjang-1"
EMAIL = "admin@example.test"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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


def _seed(client: FlaskClient, app: Flask, *, area: str = "Area A", scopes: int = 1) -> int:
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
        data={"csrf_token": token, "name": area, "description": ""},
    )
    with Session(app.extensions["smp_engine"]) as s:
        area_id = s.scalars(select(FacilityArea).where(FacilityArea.name == area)).one().id
        type_id = s.scalars(select(WorkItemType).where(WorkItemType.name == "Support")).one().id
        team_id = s.scalars(select(Team).where(Team.code == "SUP-01")).one().id
    for sequence in range(1, scopes + 1):
        token = _csrf(client.get("/planning").get_data(as_text=True))
        client.post(
            "/planning/scopes",
            data={
                "csrf_token": token,
                "area_id": str(area_id),
                "area": str(area_id),
                "name": f"Cakupan {sequence}",
                "sequence": str(sequence),
            },
        )
        with Session(app.extensions["smp_engine"]) as s:
            scope_id = s.scalars(
                select(Scope).where(
                    Scope.facility_area_id == area_id,
                    Scope.sequence_order == sequence,
                )
            ).one().id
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


def test_export_requires_login(app: Flask) -> None:
    resp = app.test_client().get("/reports/excel")
    assert resp.status_code == 302
    # Sebelum setup gerbangnya /setup; setelahnya /login.
    assert resp.headers["Location"] in ("/setup", "/login?next=/reports/excel")


def test_export_workbook_matches_plan(client: FlaskClient, app: Flask) -> None:
    area_id = _seed(client, app)
    resp = client.get("/reports/excel")
    assert resp.status_code == 200
    assert resp.mimetype == XLSX
    assert "attachment" in resp.headers["Content-Disposition"]
    assert "filename=Laporan-Rencana-Kerja" in resp.headers["Content-Disposition"]
    assert resp.headers["Content-Disposition"].endswith(".xlsx")

    wb = load_workbook(io.BytesIO(resp.data))
    assert wb.sheetnames == [
        "Rencana Kerja",
        "Dashboard Progress",
        "Dashboard Tim",
        "Bobot Dasar",
        "Kalender Kerja",
    ]
    assert wb["Bobot Dasar"].sheet_state == "hidden"
    ws = wb["Rencana Kerja"]
    assert ws["A1"].value is None
    assert ws["A2"].value == "LAPORAN RENCANA KERJA"
    assert "A2:L2" in {str(rng) for rng in ws.merged_cells.ranges}
    assert ws["A2"].alignment.horizontal == "center"
    assert all(ws.cell(row=3, column=c).value is None for c in range(1, ws.max_column + 1))
    assert ws["A4"].value == "URAIAN PEKERJAAN"
    assert ws["I4"].value == "START"  # tidak ada kolom EFFORT di laporan
    assert ws["M5"].value == "W1"
    assert ws["M6"].value.date() == date(2026, 1, 5)
    assert ws["M6"].number_format == "ddd d"
    assert ws["A7"].value == "Area A"
    assert "A7:L7" in {str(rng) for rng in ws.merged_cells.ranges}
    assert ws["A8"].value == "1. Cakupan 1"
    assert ws["A9"].value == "Support"
    assert ws["B9"].value == 100
    assert ws["C9"].value == "Unit"
    assert ws["E9"].value == "=MAX(0,B9-D9)"
    assert ws["E9"].number_format == "#,##0"
    assert ws["F9"].value == "=IFERROR(ROUNDUP(E9/H9,0),0)"
    assert ws["H9"].value == 6
    assert ws["B9"].number_format == "#,##0"
    assert ws["D9"].number_format == "0"
    assert ws["I9"].number_format == "DD/MM/YYYY"
    assert ws["J9"].value == "=IF(F9=0,I9,_xlfn.WORKDAY.INTL(I9-1,F9,11))"
    assert ws["J9"].number_format == "DD/MM/YYYY"
    assert wb["Bobot Dasar"]["A7"].value == "Area A"
    assert wb["Bobot Dasar"]["A8"].value == "1. Cakupan 1"
    assert wb["Bobot Dasar"]["A9"].value == "Support"
    assert wb["Bobot Dasar"]["B9"].value == 136
    assert ws["K9"].value == (
        "=IFERROR('Bobot Dasar'!B9/SUM('Bobot Dasar'!B9:B9)*100,0)"
    )
    assert ws["L9"].value == "=IFERROR(K9*(D9+SUM(M9:AE9))/B9,0)"
    assert ws["K9"].number_format == '0.00"%"'
    assert ws["A4"].border.right.color.rgb[-6:] == "FFFFFF"
    assert ws["L6"].border.bottom.color.rgb[-6:] == "FFFFFF"
    assert ws["M6"].border.right.color.rgb[-6:] != "FFFFFF"
    # Sel di dalam merge bulan/minggu juga ber-border agar garis header utuh.
    assert ws["N4"].border.top.color.rgb[-6:] == "D1D5DB"
    assert ws["N5"].border.top.color.rgb[-6:] == "D1D5DB"

    # Grid harian dikosongkan untuk input aktual manual; formatnya siap ketik.
    assert ws["M9"].value is None
    assert ws["M9"].number_format == "General"
    assert ws["S9"].value is None  # Minggu
    assert ws.cell(row=9, column=ws.max_column).value is None
    assert ws.column_dimensions["M"].width >= 8
    rules = [rule for area in ws.conditional_formatting for rule in area.rules]
    assert len(rules) == 4
    assert rules[0].formula[0] == 'AND(M9<>"",M9<$H9)'
    assert rules[1].formula[0] == 'AND(M9<>"",M9>$H9)'
    assert rules[2].formula[0] == (
        "AND(M$6>=$I9,M$6<=$J9,WEEKDAY(M$6,2)<>7)"
    )
    assert rules[3].formula[0] == (
        "AND(M$6>=$I9,M$6<=$J9,WEEKDAY(M$6,2)=7)"
    )
    assert str(next(iter(ws.conditional_formatting)).sqref).startswith("M9:")
    assert ws.freeze_panes == "M7"
    assert ws.print_title_rows == "$4:$6"

    total = ws.max_row
    assert total == 10
    assert ws.cell(row=total, column=1).value == "TOTAL"
    assert ws.cell(row=total, column=11).value == "=SUM(K9:K9)"
    assert ws.cell(row=total, column=12).value == "=SUM(L9:L9)"
    assert ws.cell(row=total, column=13).value is None

    # Dashboard Progress: filter periode, KPI, rincian per area, rekap, chart.
    prog = wb["Dashboard Progress"]
    assert prog["A2"].value == "DASHBOARD PROGRESS"
    assert "A2:F2" in {str(rng) for rng in prog.merged_cells.ranges}
    assert prog["B4"].value == "Harian"
    assert prog["D4"].value == 1
    assert "Harian" in str(prog.data_validations.dataValidation[0].formula1)
    assert prog.column_dimensions["N"].hidden is True
    assert prog.column_dimensions["O"].hidden is True
    assert prog["A6"].value == "TOTAL ITEM"
    assert prog["A7"].value == 1
    assert prog["B7"].value == "=SUM('Rencana Kerja'!B9:B9)"
    assert prog["C7"].value == "=SUM('Dashboard Progress'!$Q$9:$Q$9)"
    assert prog["D7"].value == "=IFERROR(C7/B7*100,0)"
    assert prog["E7"].value == "=SUM('Dashboard Progress'!$R$9:$R$9)"
    assert prog["A9"].value == "RENCANA PERIODE"
    assert prog["A10"].value == "=SUM('Dashboard Progress'!$O$9:$O$9)"
    assert prog["B10"].value == "=SUM('Dashboard Progress'!$P$9:$P$9)"
    assert prog["C10"].value == "=B10-A10"
    assert prog["A13"].value == "AREA"
    assert prog["A14"].value == "Area A"
    assert prog["C14"].value == "=SUM('Dashboard Progress'!$O$9:$O$9)"
    assert prog["E14"].value == "=D14-C14"
    assert prog["A15"].value == "TOTAL"
    assert prog["A17"].value == "REKAP MINGGUAN"
    assert prog["A19"].value == "Jan 26 W1"
    assert prog["C19"].value == (
        "=SUM(OFFSET('Rencana Kerja'!$M$9:$M$9,0,0,1,3))"
    )
    assert prog["E19"].value == "=SUM($B$19:B19)"
    assert prog["A27"].value == "Januari 2026"
    assert prog["B27"].value == 100  # rencana per bulan = total rencana grid
    assert len(prog._charts) == 3

    # Dashboard Tim: tanpa kolom EFFORT, rencana vs aktual periode terpilih.
    tim = wb["Dashboard Tim"]
    assert tim["A2"].value == "DASHBOARD TIM"
    assert tim["A6"].value == "TOTAL TIM"
    assert tim["A7"].value == 1
    assert [tim.cell(row=13, column=c).value for c in range(1, 8)] == [
        "TIM",
        "ITEM",
        "RENCANA",
        "AKTUAL",
        "DEVIASI",
        "PROGRES (%)",
        "HARI < TARGET",
    ]
    assert tim["A14"].value == "Tim Support 01"
    assert tim["C14"].value == (
        "=SUMIF('Rencana Kerja'!$G$9:$G$9,\"*\"&$A14&\"*\","
        "'Dashboard Tim'!$O$9:$O$9)"
    )
    assert tim["G14"].value == (
        "=SUMIF('Rencana Kerja'!$G$9:$G$9,\"*\"&$A14&\"*\","
        "'Dashboard Tim'!$AA$9:$AA$9)"
    )
    assert tim["A15"].value == "TOTAL"
    assert len(tim._charts) == 2

    # Kolom bantu tersembunyi di dashboard membaca grid laporan.
    assert prog["O9"].value.startswith(
        "=IFERROR('Rencana Kerja'!H9*MAX(0,_xlfn.NETWORKDAYS.INTL("
    )
    assert prog["Q9"].value == "=SUM('Rencana Kerja'!$M9:$AE9)"
    assert "$N$1" in prog["P9"].value

    # Bobot Dasar tetap sheet bantu sederhana: hanya uraian + effort.
    basis = wb["Bobot Dasar"]
    assert basis["A9"].value == "Support"
    assert basis["B9"].value == 136
    assert basis["C9"].value is None

    cal = wb["Kalender Kerja"]
    assert cal["A2"].value == "KALENDER KERJA — Proyek Uji"
    assert cal["A3"].value is None
    assert cal["A4"].value == "TANGGAL"
    assert cal["A4"].border.right.color.rgb[-6:] == "FFFFFF"
    assert cal.freeze_panes == "A5"
    statuses = {cal.cell(row=r, column=3).value for r in range(5, cal.max_row + 1)}
    assert "Hari kerja" in statuses
    assert "Minggu" in statuses

    filtered = client.get(f"/reports/excel?area={area_id}")
    assert filtered.status_code == 200
    assert load_workbook(io.BytesIO(filtered.data))["Rencana Kerja"].max_row == 10
    empty = client.get("/reports/excel?area=999")
    assert empty.status_code == 200
    empty_ws = load_workbook(io.BytesIO(empty.data))["Rencana Kerja"]
    assert empty_ws.max_row == 7
    assert empty_ws.cell(row=7, column=1).value == "TOTAL"


def test_export_numbers_scopes_inside_each_area(client: FlaskClient, app: Flask) -> None:
    _seed(client, app, area="Area A", scopes=2)
    _seed(client, app, area="Area B")
    resp = client.get("/reports/excel")
    assert resp.status_code == 200
    ws = load_workbook(io.BytesIO(resp.data))["Rencana Kerja"]
    # Area tanpa nomor; Cakupan dinomori ulang dari 1 di tiap Area; item tanpa nomor.
    assert [ws.cell(row=row, column=1).value for row in range(7, ws.max_row + 1)] == [
        "Area A",
        "1. Cakupan 1",
        "Support",
        "2. Cakupan 2",
        "Support",
        "Area B",
        "1. Cakupan 1",
        "Support",
        "TOTAL",
    ]


def test_export_holiday_reference_and_blank_grid(
    client: FlaskClient, app: Flask
) -> None:
    _seed(client, app)
    with Session(app.extensions["smp_engine"]) as s:
        item = s.scalars(select(ScopeWorkItem)).one()
        item.qty_target = 7500
        save_holiday(s, original=None, day="2026-01-06", description="Hari uji")
        recalculate(s)
        s.commit()

    wb = load_workbook(io.BytesIO(client.get("/reports/excel").data))
    ws = wb["Rencana Kerja"]
    assert [ws.cell(9, col).value for col in range(13, 16)] == [None, None, None]
    assert ws["O9"].number_format == "General"
    assert ws["J9"].value == (
        "=IF(F9=0,I9,_xlfn.WORKDAY.INTL(I9-1,F9,11,'Kalender Kerja'!$E$5:$E$5))"
    )
    assert wb["Kalender Kerja"]["E5"].value.date() == date(2026, 1, 6)


def test_export_capacity_sums_multiple_teams(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    with Session(app.extensions["smp_engine"]) as s:
        item = s.scalars(select(ScopeWorkItem)).one()
        item.qty_target = 15001
        team = Team(code="SUP-02", name="Tim Support 02", headcount=1, status="ACTIVE")
        s.add(team)
        s.flush()
        s.add(WorkItemTeamAssignment(scope_work_item_id=item.id, team_id=team.id))
        s.flush()
        recalculate(s)
        s.commit()

    ws = load_workbook(io.BytesIO(client.get("/reports/excel").data))["Rencana Kerja"]
    assert ws["H9"].value == 12
    assert ws["M9"].value is None
    assert ws["N9"].value is None


def test_export_capacity_uses_active_teams(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    with Session(app.extensions["smp_engine"]) as s:
        item = s.scalars(select(ScopeWorkItem)).one()
        team = Team(code="OFF", name="Tim nonaktif", headcount=1, status="INACTIVE")
        s.add(team)
        s.flush()
        s.add(WorkItemTeamAssignment(scope_work_item_id=item.id, team_id=team.id))
        s.flush()
        recalculate(s)
        s.commit()

    ws = load_workbook(io.BytesIO(client.get("/reports/excel").data))["Rencana Kerja"]
    assert ws["H9"].value == 6
    assert ws["M9"].value is None
    assert "Tim nonaktif" not in ws["G9"].value


def test_export_user_text_stays_text(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    with Session(app.extensions["smp_engine"]) as s:
        s.scalars(select(FacilityArea)).one().name = "=1+1"
        item_type = s.scalars(select(WorkItemType)).one()
        item_type.name = "=2+2"
        item_type.default_uom = "=5+5"
        s.scalars(select(Team)).one().name = "=3+3"
        save_holiday(s, original=None, day="2026-01-06", description="=4+4")
        s.commit()

    wb = load_workbook(io.BytesIO(client.get("/reports/excel").data))
    for cell, value in (
        (wb["Rencana Kerja"]["A7"], "=1+1"),
        (wb["Rencana Kerja"]["A9"], "=2+2"),
        (wb["Rencana Kerja"]["C9"], "=5+5"),
        (wb["Rencana Kerja"]["G9"], "=3+3"),
        (wb["Bobot Dasar"]["A9"], "=2+2"),
        (wb["Kalender Kerja"]["D6"], "=4+4"),
    ):
        assert cell.value == value
        assert cell.data_type == "s"


def test_export_no_scheduled_days(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    with Session(app.extensions["smp_engine"]) as s:
        item = s.scalars(select(ScopeWorkItem)).one()
        item.installed_to_date = item.qty_target
        recalculate(s)
        s.commit()
    resp = client.get("/reports/excel")
    assert resp.status_code == 200
    ws = load_workbook(io.BytesIO(resp.data))["Rencana Kerja"]
    assert ws["A9"].value == "Support"
    assert ws.max_column == 12
    assert len(ws.conditional_formatting) == 0


def test_export_does_not_change_data(client: FlaskClient, app: Flask) -> None:
    _seed(client, app)
    with Session(app.extensions["smp_engine"]) as s:
        before = len(list(s.scalars(select(Team))))
    assert client.get("/reports/excel").status_code == 200
    with Session(app.extensions["smp_engine"]) as s:
        assert len(list(s.scalars(select(Team)))) == before