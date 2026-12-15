"""Ekspor laporan Rencana Kerja ke Excel (TRD FR15, AC9).

Membaca ``daily_plan_buckets`` dan kolom hasil ``scope_work_items``; tidak
menghitung ulang (FR12) dan tidak mengubah data tersimpan (FR15). Grid tanggal
memakai kuantitas rencana harian per item, sama seperti Gantt di layar.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, replace
from datetime import date, timedelta

from openpyxl import Workbook
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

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
from smp.services.calendar import is_working_day
from smp.services.progress import QTY_SCALE

MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# Sumber tunggal kolom tetap: (kunci, judul, lebar, jenis). Urutan = urutan kolom.
_COLUMNS = (
    ("item", "URAIAN PEKERJAAN", 34, "text"),
    ("qty", "VOLUME", 12, "qty"),
    ("uom", "SAT", 8, "text"),
    ("installed", "INSTALL S/D", 13, "qty"),
    ("remaining", "REMAINING", 12, "qty"),
    ("duration", "DURASI HARI", 11, "int"),
    ("team", "TIM", 20, "text"),
    ("capacity", "PROD / HARI", 12, "qty"),
    ("start", "START", 13, "date"),
    ("finish", "FINISH", 13, "date"),
    ("weight", "BOBOT (%)", 10, "pct"),
    ("progress", "PROGRES (%)", 10, "pct"),
)
_COL = {key: index for index, (key, *_rest) in enumerate(_COLUMNS, start=1)}
_NUMBER_FORMATS = {
    "int": "0",
    "mh": "#,##0",
    "date": "DD/MM/YYYY",
    "pct": '0.00"%"',
}
# Sheet bantu tersembunyi: effort per item (dasar rumus BOBOT) dan tanggal tiap
# kolom grid (dasar aturan warna batang), ditulis pada baris/kolom yang sama
# dengan sheet laporan.
_BASIS_SHEET = "DASAR"
_BASIS_COL = "B"
_BASIS_TEAM_COL = "C"

# Baris tetap sheet laporan: judul, jarak kosong, header, label tanggal, data.
_TITLE_ROW = 2
_HEADER_ROW = 4
_DAY_ROW = 5
_FIRST_DATA_ROW = 6


def _qty_format(value: float) -> str:
    """Format kuantitas per nilai: Excel selalu menampilkan pemisah desimal untuk
    format ber-".", sehingga bilangan bulat dan nol diberi format tanpa desimal."""
    if not value:
        return "0"
    return "#,##0" if float(value).is_integer() else "#,##0.###"


_DAY_WIDTH = 8
# Kolom bantu Kalender Kerja: daftar tanggal non-kerja untuk argumen holidays.
_HOLIDAY_COL = 5
_DAY_NAMES = ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")
_MONTHS = (
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)

_HEADER_FILL = PatternFill("solid", fgColor="1E293B")
_MONTH_FILL = PatternFill("solid", fgColor="E2E8F0")
_OFF_FILL = PatternFill("solid", fgColor="E5E7EB")
_TOTAL_FILL = PatternFill("solid", fgColor="F1F5F9")
_GROUP_FILL = PatternFill("solid", fgColor="FFF2CC")
_SCOPE_FILL = PatternFill("solid", fgColor="F1F5F9")
# Pasangan (batang hari kerja, batang hari tidak bekerja) per tim.
_BAR_COLORS = (
    ("4F46E5", "C7D2FE"),
    ("0D9488", "99F6E4"),
    ("D97706", "FDE68A"),
    ("DB2777", "FBCFE8"),
    ("7C3AED", "DDD6FE"),
    ("0369A1", "BAE6FD"),
)
_NO_TEAM_BAR = ("64748B", "E2E8F0")
_WHITE_BOLD = Font(bold=True, color="FFFFFF")
_BOLD = Font(bold=True)
_THIN = Side(style="thin", color="D1D5DB")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)
_WHITE_THIN = Side(style="thin", color="FFFFFF")
_HEADER_BORDER = Border(
    left=_WHITE_THIN, right=_WHITE_THIN, top=_WHITE_THIN, bottom=_WHITE_THIN
)
_CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
_RIGHT = Alignment(horizontal="right", vertical="center")
_LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)


@dataclass(frozen=True)
class _Row:
    id: int
    area: str
    scope: str
    item: str
    team: str
    teams: str
    uom: str
    qty: int | float
    installed: int | float
    capacity: int | float
    effort: float
    start: date | None


def _qty(value: int) -> int | float:
    """Bilangan kuantitas tersimpan berskala 10^-3 (lihat QTY_SCALE)."""
    return value // QTY_SCALE if value % QTY_SCALE == 0 else value / QTY_SCALE


def _ref(key: str, row: int) -> str:
    """Alamat sel satu kolom logis, mis. ``_ref("remaining", 9) -> "F9"``."""
    return f"{get_column_letter(_COL[key])}{row}"


def _abs_col(key: str) -> str:
    """Kolom absolut untuk rumus yang disalin ke kanan, mis. ``$I``."""
    return f"${get_column_letter(_COL[key])}"


def _slug(text: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-") or "Semua-Area"


def _collect(
    s: Session, area_id: int | None
) -> tuple[
    list[_Row],
    dict[int, dict[date, int | float]],
    dict[date, str],
    dict[date, str],
    str | None,
]:
    areas = {a.id: a for a in s.scalars(select(FacilityArea))}
    scopes = {sc.id: sc for sc in s.scalars(select(Scope))}
    types = {t.id: t for t in s.scalars(select(WorkItemType))}
    teams = {t.id: t for t in s.scalars(select(Team))}
    exception_rows = list(s.scalars(select(ProjectCalendarException)))
    exceptions = {row.calendar_date: row.day_type for row in exception_rows}
    notes = {
        row.calendar_date: row.description or ""
        for row in exception_rows
        if row.description
    }
    assigned: dict[int, list[int]] = {}
    for row in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        assigned.setdefault(row.scope_work_item_id, []).append(row.team_id)

    ordered: list[tuple[int, int, int, _Row]] = []
    for item in s.scalars(select(ScopeWorkItem)):
        scope = scopes.get(item.scope_id)
        if scope is None:
            continue
        if area_id is not None and scope.facility_area_id != area_id:
            continue
        area = areas.get(scope.facility_area_id)
        wtype = types.get(item.work_item_type_id)
        team_ids = sorted(
            tid
            for tid in assigned.get(item.id, [])
            if tid in teams and teams[tid].status == "ACTIVE"
        )
        ordered.append(
            (
                scope.facility_area_id,
                scope.sequence_order,
                item.id,
                _Row(
                    id=item.id,
                    area=area.name if area else "?",
                    scope=scope.name,
                    item=wtype.name if wtype else "?",
                    team=teams[team_ids[0]].name if team_ids else "",
                    teams=", ".join(teams[tid].name for tid in team_ids),
                    uom=wtype.default_uom if wtype else "",
                    qty=_qty(item.qty_target),
                    installed=_qty(item.installed_to_date),
                    capacity=_qty(item.daily_plan_per_team * len(team_ids)),
                    effort=item.effort_mh,
                    start=None,
                ),
            )
        )
    ordered.sort(key=lambda entry: entry[:3])
    rows = [entry[3] for entry in ordered]

    visible = {row.id for row in rows}
    plan: dict[int, dict[date, int | float]] = {}
    for item_id, day, qty in s.execute(
        select(
            DailyPlanBucket.scope_work_item_id,
            DailyPlanBucket.plan_date,
            func.sum(DailyPlanBucket.planned_qty),
        ).group_by(DailyPlanBucket.scope_work_item_id, DailyPlanBucket.plan_date)
    ):
        if item_id in visible:
            plan.setdefault(item_id, {})[day] = _qty(qty)

    # Tanggal diambil dari bucket rencana (sumber yang sama dengan Gantt), bukan
    # planned_start_date yang masih bisa lebih awal pada item berantai.
    rows = [
        replace(row, start=min(plan[row.id]) if row.id in plan else None) for row in rows
    ]
    area_name = areas[area_id].name if area_id in areas else None
    return rows, plan, exceptions, notes, area_name


def _write_title(ws) -> None:
    """Satu baris judul; keterangan panjang dihapus karena hanya menambah noise."""
    cell = ws.cell(
        row=_TITLE_ROW,
        column=1,
        value="LAPORAN RENCANA KERJA",
    )
    cell.font = Font(bold=True, size=14)
    cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[_TITLE_ROW].height = 22


def _write_header(ws, days: list[date], exceptions: dict[date, str]) -> None:
    """Dua baris header: nama kolom tetap, lalu bulan dan tanggal."""
    for index, (_key, name, width, _kind) in enumerate(_COLUMNS, start=1):
        ws.merge_cells(
            start_row=_HEADER_ROW, start_column=index, end_row=_DAY_ROW, end_column=index
        )
        cell = ws.cell(row=_HEADER_ROW, column=index, value=name)
        cell.font = _WHITE_BOLD
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER
        cell.border = _HEADER_BORDER
        ws.column_dimensions[get_column_letter(index)].width = width

    # Satu sel bulan membungkus deret kolom tanggal yang berurutan dalam bulan itu.
    start = 0
    while start < len(days):
        month = (days[start].year, days[start].month)
        end = start
        while end + 1 < len(days) and (days[end + 1].year, days[end + 1].month) == month:
            end += 1
        first_col = len(_COLUMNS) + start + 1
        ws.merge_cells(
            start_row=_HEADER_ROW,
            start_column=first_col,
            end_row=_HEADER_ROW,
            end_column=len(_COLUMNS) + end + 1,
        )
        cell = ws.cell(
            row=_HEADER_ROW, column=first_col, value=f"{_MONTHS[month[1] - 1]} {month[0]}"
        )
        cell.font = _BOLD
        cell.fill = _MONTH_FILL
        cell.alignment = _CENTER
        cell.border = _BORDER
        start = end + 1

    for column, day in enumerate(days, start=len(_COLUMNS) + 1):
        ws.column_dimensions[get_column_letter(column)].width = _DAY_WIDTH
        cell = ws.cell(
            row=_DAY_ROW, column=column, value=f"{_DAY_NAMES[day.weekday()]}\n{day.day}"
        )
        cell.alignment = _CENTER
        cell.border = _BORDER
        working = is_working_day(day, exceptions)
        cell.fill = _MONTH_FILL if working else _OFF_FILL
        cell.font = Font(size=8, bold=not working)
    ws.row_dimensions[_HEADER_ROW].height = 22
    ws.row_dimensions[_DAY_ROW].height = 30


def _write_band(ws, row: int, text: str, fill, last_col: int) -> None:
    """Baris grup (Area Fasilitas / Cakupan) membentang seluruh lebar, termasuk grid."""
    for column in range(1, last_col + 1):
        cell = ws.cell(row=row, column=column)
        cell.fill = fill
        cell.border = _BORDER
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=last_col)
    cell = ws.cell(row=row, column=1, value=text)
    cell.data_type = "s"
    cell.font = _BOLD
    cell.alignment = _LEFT
    ws.row_dimensions[row].height = 18


def _add_bar_rules(
    ws,
    *,
    colors: dict[int, tuple[str, str]],
    first_row: int,
    last_row: int,
    last_col: int,
    holiday_range: str | None,
) -> None:
    """Batang timeline sebagai aturan format bersyarat.

    Rumus membaca START/FINISH baris itu dan tanggal kolom di sheet ``DASAR``,
    jadi batang ikut bergeser saat START/FINISH diedit tanpa mengecat ulang sel.
    """
    first_col = len(_COLUMNS) + 1
    grid = (
        f"{get_column_letter(first_col)}{first_row}:"
        f"{get_column_letter(last_col)}{last_row}"
    )
    date = f"{_BASIS_SHEET}!{get_column_letter(first_col)}${_DAY_ROW}"
    team = f"{_BASIS_SHEET}!${_BASIS_TEAM_COL}{first_row}"
    inside = (
        f"{date}>={_abs_col('start')}{first_row},"
        f"{date}<={_abs_col('finish')}{first_row},{team}={{}}"
    )
    if holiday_range:
        working = f"WEEKDAY({date},2)<>7,COUNTIF({holiday_range},{date})=0"
        off = f"OR(WEEKDAY({date},2)=7,COUNTIF({holiday_range},{date})>0)"
    else:
        working = f"WEEKDAY({date},2)<>7"
        off = f"WEEKDAY({date},2)=7"
    for index, (base, light) in colors.items():
        for color, condition in ((base, working), (light, off)):
            ws.conditional_formatting.add(
                grid,
                FormulaRule(
                    formula=[f"AND({inside.format(index)},{condition})"],
                    # dxf memakai bgColor sebagai warna isian solid; fgColor saja
                    # akan tampil putih di Excel.
                    fill=PatternFill(fill_type="solid", bgColor=color),
                    font=Font(color="FFFFFF" if color == base else "1E293B"),
                ),
            )


def export_workbook(s: Session, *, area_id: int | None = None) -> tuple[str, bytes]:
    project_row = s.get(ProjectSettings, 1)
    project = project_row.name if project_row else "Proyek"
    rows, plan, exceptions, notes, area_name = _collect(s, area_id)
    planned_days = sorted({day for per_item in plan.values() for day in per_item})
    days = (
        [
            planned_days[0] + timedelta(days=offset)
            for offset in range((planned_days[-1] - planned_days[0]).days + 1)
        ]
        if planned_days
        else []
    )
    area_label = area_name or "Semua Area"

    wb = Workbook()
    ws = wb.active
    ws.title = "Rencana Kerja"
    last_col = max(len(_COLUMNS) + len(days), len(_COLUMNS))
    _write_title(ws)
    _write_header(ws, days, exceptions)

    bar_colors: dict[str, tuple[str, str]] = {}
    for row in rows:
        if row.team and row.team not in bar_colors:
            bar_colors[row.team] = _BAR_COLORS[len(bar_colors) % len(_BAR_COLORS)]
    # Indeks tim 1..n untuk aturan warna batang; 0 = item tanpa tim.
    team_index = {name: index for index, name in enumerate(bar_colors, start=1)}

    # Daftar libur nasional + Sabtu nonaktif untuk argumen holidays WORKDAY.INTL.
    holidays = sorted(exceptions)
    holiday_col = get_column_letter(_HOLIDAY_COL)
    holiday_range = (
        f"'Kalender Kerja'!${holiday_col}$5:${holiday_col}${4 + len(holidays)}"
        if holidays else None
    )
    holiday_ref = f",{holiday_range}" if holiday_range else ""
    first_data = _FIRST_DATA_ROW
    excel_row = first_data
    scope_no = 0
    first_item_row = 0
    last_item_row = 0
    item_rows: list[int] = []
    efforts: list[tuple[int, float]] = []
    bar_rows: list[tuple[int, int]] = []
    current: tuple[str, str] | None = None
    for row in rows:
        group = (row.area, row.scope)
        if current is None or group[0] != current[0]:
            _write_band(ws, excel_row, row.area, _GROUP_FILL, last_col)
            excel_row += 1
            scope_no = 0
        if group != current:
            # Hanya Cakupan yang dinomori, diulang dari 1 di tiap Area.
            scope_no += 1
            _write_band(ws, excel_row, f"{scope_no}. {row.scope}", _SCOPE_FILL, last_col)
            excel_row += 1
        current = group

        first_item_row = first_item_row or excel_row
        last_item_row = excel_row
        item_rows.append(excel_row)
        efforts.append((excel_row, row.effort))
        # Nilai acuan format kolom kuantitas (sebagian selnya berisi rumus).
        numbers = {
            "qty": row.qty,
            "installed": row.installed,
            "remaining": max(0, row.qty - row.installed),
            "capacity": row.capacity,
        }
        values: dict[str, object] = {
            "item": row.item,
            "qty": row.qty,
            "uom": row.uom,
            "installed": row.installed,
            # Kolom turunan memakai rumus agar tetap konsisten saat sel diedit.
            "remaining": (
                f"=MAX(0,{_ref('qty', excel_row)}-{_ref('installed', excel_row)})"
            ),
            "duration": (
                f"=IFERROR(ROUNDUP({_ref('remaining', excel_row)}"
                f"/{_ref('capacity', excel_row)},0),0)"
            ),
            "team": row.teams,
            "capacity": row.capacity,
            "start": row.start,
            # FINISH = hari kerja ke-DURASI dari START, memakai Kalender Kerja.
            # _xlfn. wajib untuk fungsi Excel 2010+ agar tidak terbaca #NAME?.
            "finish": (
                f"=IF({_ref('duration', excel_row)}=0,{_ref('start', excel_row)},"
                f"_xlfn.WORKDAY.INTL({_ref('start', excel_row)}-1"
                f",{_ref('duration', excel_row)},11{holiday_ref}))"
                if row.start is not None
                else None
            ),
            # Diisi setelah seluruh baris item diketahui (rentang SUM).
            "weight": None,
            "progress": None,
        }
        for key, _name, _width, kind in _COLUMNS:
            cell = ws.cell(row=excel_row, column=_COL[key], value=values[key])
            if kind == "text":
                cell.data_type = "s"
            cell.border = _BORDER
            cell.alignment = _LEFT if kind == "text" else _RIGHT
            if kind == "qty":
                cell.number_format = _qty_format(numbers[key])
            elif kind in _NUMBER_FORMATS:
                cell.number_format = _NUMBER_FORMATS[kind]
        ws.row_dimensions[excel_row].height = 26
        # shortcut: angka grid snapshot baseline; hitung ulang di aplikasi setelah edit jadwal.
        for column, day in enumerate(days, start=len(_COLUMNS) + 1):
            qty = plan.get(row.id, {}).get(day)
            cell = ws.cell(row=excel_row, column=column, value=qty)
            cell.border = _BORDER
            cell.alignment = _CENTER
            if qty is not None:
                cell.number_format = _qty_format(qty)
        bar_rows.append((excel_row, team_index.get(row.team, 0)))
        excel_row += 1

    # Batang timeline = aturan format bersyarat, bukan sel dicat statis.
    palette = {team_index[name]: colors for name, colors in bar_colors.items()}
    palette[0] = _NO_TEAM_BAR
    used = sorted({index for _row, index in bar_rows})
    if used and days:
        _add_bar_rules(
            ws,
            colors={index: palette[index] for index in used},
            first_row=first_item_row,
            last_row=last_item_row,
            last_col=last_col,
            holiday_range=holiday_range,
        )

    # BOBOT = porsi effort item terhadap total; PROGRES = BOBOT x porsi durasi terpasang.
    for row_index in item_rows:
        ws.cell(row=row_index, column=_COL["weight"]).value = (
            f"=IFERROR({_BASIS_SHEET}!{_BASIS_COL}{row_index}"
            f"/SUM({_BASIS_SHEET}!{_BASIS_COL}{first_item_row}"
            f":{_BASIS_COL}{last_item_row})*100,0)"
        )
        ws.cell(row=row_index, column=_COL["progress"]).value = (
            f"=IFERROR({_ref('weight', row_index)}"
            f"*(1-{_ref('duration', row_index)}"
            f"/ROUNDUP({_ref('qty', row_index)}/{_ref('capacity', row_index)},0)),0)"
        )

    total_row = excel_row
    ws.merge_cells(start_row=total_row, start_column=1, end_row=total_row, end_column=2)
    for column in range(1, last_col + 1):
        cell = ws.cell(row=total_row, column=column)
        cell.fill = _TOTAL_FILL
        cell.border = _BORDER
        cell.font = _BOLD
        cell.alignment = _CENTER
    label = ws.cell(row=total_row, column=1, value="TOTAL")
    label.alignment = _LEFT
    if rows:
        for key in ("weight", "progress"):
            cell = ws.cell(
                row=total_row,
                column=_COL[key],
                value=f"=SUM({_ref(key, first_item_row)}:{_ref(key, last_item_row)})",
            )
            cell.number_format = _NUMBER_FORMATS["pct"]

    ws.freeze_panes = f"{get_column_letter(len(_COLUMNS) + 1)}{first_data}"
    # Cetak: lanskap, ulang baris header tiap halaman, tanpa dipaksa satu halaman.
    ws.page_setup.orientation = "landscape"
    ws.print_title_rows = f"{_HEADER_ROW}:{_DAY_ROW}"
    ws.print_options.horizontalCentered = True

    # Sheet bantu tersembunyi: effort per item (dasar BOBOT), indeks tim per baris,
    # dan tanggal tiap kolom grid (dasar aturan warna batang). Baris/kolomnya sama
    # dengan sheet laporan sehingga rumus cukup menunjuk sel sebaris/sekolom.
    basis = wb.create_sheet(_BASIS_SHEET)
    for column, name in (
        ("A", "URAIAN PEKERJAAN"),
        (_BASIS_COL, "EFFORT (MH)"),
        (_BASIS_TEAM_COL, "TIM KE-"),
    ):
        cell = basis[f"{column}{_DAY_ROW}"]
        cell.value = name
        cell.font = _WHITE_BOLD
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER
    for column, width in (("A", 34), (_BASIS_COL, 11), (_BASIS_TEAM_COL, 8)):
        basis.column_dimensions[column].width = width
    for row_index, effort in efforts:
        item_cell = basis.cell(
            row=row_index, column=1, value=ws.cell(row=row_index, column=1).value
        )
        item_cell.data_type = "s"
        cell = basis.cell(row=row_index, column=2, value=effort)
        cell.number_format = _NUMBER_FORMATS["mh"]
    for row_index, index in bar_rows:
        basis.cell(row=row_index, column=3, value=index)
    for column, day in enumerate(days, start=len(_COLUMNS) + 1):
        cell = basis.cell(row=_DAY_ROW, column=column, value=day)
        cell.number_format = _NUMBER_FORMATS["date"]
    basis.sheet_state = "hidden"

    cal = wb.create_sheet("Kalender Kerja")
    cal.merge_cells(start_row=2, start_column=1, end_row=2, end_column=5)
    cal.cell(row=2, column=1, value=f"KALENDER KERJA — {project}").font = Font(bold=True, size=14)
    for column, name in enumerate(
        ("TANGGAL", "HARI", "STATUS", "KETERANGAN", "NON-KERJA (RUJUKAN RUMUS)"), start=1
    ):
        cell = cal.cell(row=4, column=column, value=name)
        cell.font = _WHITE_BOLD
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER
        cell.border = _HEADER_BORDER
    for offset, day in enumerate(days):
        day_type = exceptions.get(day)
        if day_type == "NATIONAL_HOLIDAY":
            status = "Libur nasional"
        elif day_type == "INACTIVE_SATURDAY":
            status = "Sabtu nonaktif"
        elif day.weekday() == 6:
            status = "Minggu"
        else:
            status = "Hari kerja"
        for column, value in enumerate(
            (day, _DAY_NAMES[day.weekday()], status, notes.get(day, "")), start=1
        ):
            cell = cal.cell(row=5 + offset, column=column, value=value)
            if isinstance(value, str):
                cell.data_type = "s"
            cell.border = _BORDER
            cell.alignment = _LEFT if column == 4 else _CENTER
            if column == 1:
                cell.number_format = _NUMBER_FORMATS["date"]
            if status != "Hari kerja":
                cell.fill = _OFF_FILL
    for offset, day in enumerate(holidays):
        cell = cal.cell(row=5 + offset, column=5, value=day)
        cell.border = _BORDER
        cell.alignment = _CENTER
        cell.number_format = _NUMBER_FORMATS["date"]
    for column, width in enumerate((18, 8, 16, 34, 22), start=1):
        cal.column_dimensions[get_column_letter(column)].width = width
    cal.freeze_panes = "A5"

    buffer = io.BytesIO()
    # Rumus ditulis tanpa nilai cache; minta Excel menghitung ulang saat berkas dibuka.
    wb.calculation.fullCalcOnLoad = True
    wb.save(buffer)
    name = f"Laporan-Rencana-Kerja-{_slug(area_label)}-{date.today():%Y%m%d}.xlsx"
    return name, buffer.getvalue()