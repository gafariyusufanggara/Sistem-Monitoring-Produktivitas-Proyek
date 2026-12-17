"""Ekspor laporan Rencana Kerja ke Excel (TRD FR15, AC9).

Membaca ``daily_plan_buckets`` dan kolom hasil ``scope_work_items``; tidak
menghitung ulang (FR12) dan tidak mengubah data tersimpan (FR15). Tanggal grid
diambil dari rentang rencana, tetapi sel hariannya sengaja dikosongkan untuk
input aktual manual; PROGRES dihitung dari INSTALL S/D + input harian itu.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, replace
from datetime import date, timedelta

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, Reference
from openpyxl.formatting.rule import FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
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
# Sheet bantu tersembunyi: effort per item (dasar rumus BOBOT), ditulis pada
# baris/kolom yang sama dengan sheet laporan.
_BASIS_SHEET = "Bobot Dasar"
_BASIS_COL = "B"
_REPORT_SHEET = "Rencana Kerja"

# Baris tetap sheet laporan: judul, jarak kosong, header (bulan/minggu/tanggal), data.
_TITLE_ROW = 2
_HEADER_ROW = 4
_WEEK_ROW = 5
_DAY_ROW = 6
_FIRST_DATA_ROW = 7


def _qty_format(value: float) -> str:
    """Format kuantitas per nilai: Excel selalu menampilkan pemisah desimal untuk
    format ber-".", sehingga bilangan bulat dan nol diberi format tanpa desimal."""
    if not value:
        return "0"
    return "#,##0" if float(value).is_integer() else "#,##0.###"


_DAY_WIDTH = 8
# Sel grid harian = input aktual manual; "General" agar angka bulat tidak
# menampilkan pemisah desimal menggantung (mis. "12,").
_GRID_FORMAT = "General"
# Kolom bantu Kalender Kerja: daftar tanggal non-kerja untuk argumen holidays.
_HOLIDAY_COL = 5
_DAY_NAMES = ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")
_MONTHS = (
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)

_HEADER_FILL = PatternFill("solid", fgColor="1E293B")
_MONTH_FILL = PatternFill("solid", fgColor="E2E8F0")
_WEEK_FILL = PatternFill("solid", fgColor="F1F5F9")
_OFF_FILL = PatternFill("solid", fgColor="CBD5E1")
_HOLIDAY_FILL = PatternFill("solid", fgColor="FDE68A")
_TOTAL_FILL = PatternFill("solid", fgColor="F1F5F9")
_GROUP_FILL = PatternFill("solid", fgColor="FFF2CC")
_SCOPE_FILL = PatternFill("solid", fgColor="F1F5F9")
# Batang rencana satu corak untuk semua tim: garis diagonal biru di hari kerja,
# kotak-kotak di hari tidak bekerja. Corak (bukan solid) agar angka input tetap
# jelas dan tidak tertukar dengan highlight merah/hijau.
_PLAN_BAR_PATTERN = "lightUp"
_PLAN_BAR_FG = "60A5FA"
_PLAN_BAR_BG = "EFF6FF"
_PLAN_OFF_PATTERN = "darkGrid"
_PLAN_OFF_FG = "94A3B8"
_PLAN_OFF_BG = "F8FAFC"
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
    assigned: dict[int, list[tuple[int, int | None]]] = {}
    for row in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        assigned.setdefault(row.scope_work_item_id, []).append(
            (row.team_id, row.daily_plan)
        )

    ordered: list[tuple[int, int, int, _Row]] = []
    for item in s.scalars(select(ScopeWorkItem)):
        scope = scopes.get(item.scope_id)
        if scope is None:
            continue
        if area_id is not None and scope.facility_area_id != area_id:
            continue
        area = areas.get(scope.facility_area_id)
        wtype = types.get(item.work_item_type_id)
        team_pairs = [
            (tid, rate)
            for tid, rate in assigned.get(item.id, [])
            if tid in teams and teams[tid].status == "ACTIVE"
        ]
        team_ids = sorted(tid for tid, _ in team_pairs)
        capacity = sum(
            rate if rate is not None else item.daily_plan_per_team
            for _, rate in team_pairs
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
                    teams=", ".join(teams[tid].name for tid in team_ids),
                    uom=wtype.default_uom if wtype else "",
                    qty=_qty(item.qty_target),
                    installed=_qty(item.installed_to_date),
                    capacity=_qty(capacity),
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
    ws.merge_cells(
        start_row=_TITLE_ROW, start_column=1, end_row=_TITLE_ROW, end_column=len(_COLUMNS)
    )
    cell = ws.cell(
        row=_TITLE_ROW,
        column=1,
        value="LAPORAN RENCANA KERJA",
    )
    cell.font = Font(bold=True, size=14)
    cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[_TITLE_ROW].height = 22


def _write_header(ws, days: list[date], exceptions: dict[date, str]) -> None:
    """Tiga baris header: nama kolom tetap, bulan, minggu, lalu tanggal."""
    for index, (_key, name, width, _kind) in enumerate(_COLUMNS, start=1):
        # Border/fill harus dipasang di tiap sel rentang merge agar sisi luar
        # header tetap putih, bukan abu bawaan sel kosong.
        for row in range(_HEADER_ROW, _DAY_ROW + 1):
            cell = ws.cell(row=row, column=index)
            cell.fill = _HEADER_FILL
            cell.border = _HEADER_BORDER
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
        last_col = len(_COLUMNS) + end + 1
        # Border di tiap sel rentang merge agar garis header tetap utuh.
        for column in range(first_col, last_col + 1):
            cell = ws.cell(row=_HEADER_ROW, column=column)
            cell.fill = _MONTH_FILL
            cell.border = _BORDER
        ws.merge_cells(
            start_row=_HEADER_ROW,
            start_column=first_col,
            end_row=_HEADER_ROW,
            end_column=last_col,
        )
        cell = ws.cell(
            row=_HEADER_ROW, column=first_col, value=f"{_MONTHS[month[1] - 1]} {month[0]}"
        )
        cell.font = _BOLD
        cell.fill = _MONTH_FILL
        cell.alignment = _CENTER
        cell.border = _BORDER
        start = end + 1

    # Minggu ke- dalam bulan: W1 = tanggal 1-7, W2 = 8-14, dst.
    start = 0
    while start < len(days):
        week = (days[start].year, days[start].month, (days[start].day - 1) // 7 + 1)
        end = start
        while end + 1 < len(days) and (
            days[end + 1].year,
            days[end + 1].month,
            (days[end + 1].day - 1) // 7 + 1,
        ) == week:
            end += 1
        first_col = len(_COLUMNS) + start + 1
        last_col = len(_COLUMNS) + end + 1
        for column in range(first_col, last_col + 1):
            cell = ws.cell(row=_WEEK_ROW, column=column)
            cell.fill = _WEEK_FILL
            cell.border = _BORDER
        ws.merge_cells(
            start_row=_WEEK_ROW,
            start_column=first_col,
            end_row=_WEEK_ROW,
            end_column=last_col,
        )
        cell = ws.cell(row=_WEEK_ROW, column=first_col, value=f"W{week[2]}")
        cell.font = _BOLD
        cell.fill = _WEEK_FILL
        cell.alignment = _CENTER
        cell.border = _BORDER
        start = end + 1

    for column, day in enumerate(days, start=len(_COLUMNS) + 1):
        ws.column_dimensions[get_column_letter(column)].width = _DAY_WIDTH
        # Simpan tanggal asli (bukan teks) agar aturan warna batang bisa merujuk
        # header ini langsung; tampilan "Sen 5" dari format angka.
        cell = ws.cell(row=_DAY_ROW, column=column, value=day)
        cell.number_format = "ddd d"
        cell.alignment = _CENTER
        cell.border = _BORDER
        working = is_working_day(day, exceptions)
        if working:
            cell.fill = _MONTH_FILL
        elif exceptions.get(day) == "NATIONAL_HOLIDAY":
            cell.fill = _HOLIDAY_FILL
        else:
            cell.fill = _OFF_FILL
        cell.font = Font(size=8, bold=not working)
    ws.row_dimensions[_HEADER_ROW].height = 22
    ws.row_dimensions[_WEEK_ROW].height = 16
    ws.row_dimensions[_DAY_ROW].height = 30


def _write_band(ws, row: int, text: str, fill, last_col: int) -> None:
    """Baris grup (Area Fasilitas / Cakupan) diberi warna penuh, tetapi label
    hanya di-merge sampai kolom tetap L; grid harian tetap sel terpisah."""
    for column in range(1, last_col + 1):
        cell = ws.cell(row=row, column=column)
        cell.fill = fill
        cell.border = _BORDER
    ws.merge_cells(
        start_row=row, start_column=1, end_row=row, end_column=len(_COLUMNS)
    )
    cell = ws.cell(row=row, column=1, value=text)
    cell.data_type = "s"
    cell.font = _BOLD
    cell.alignment = _LEFT
    ws.row_dimensions[row].height = 18


def _add_actual_rules(
    ws, *, first_row: int, last_row: int, last_col: int
) -> None:
    """Warna input aktual harian: merah di bawah PROD/HARI, hijau di atasnya.

    Ditambahkan sebelum aturan batang agar warna teks/isi input menang.
    """
    first_col = len(_COLUMNS) + 1
    cell = f"{get_column_letter(first_col)}{first_row}"
    grid = (
        f"{get_column_letter(first_col)}{first_row}:"
        f"{get_column_letter(last_col)}{last_row}"
    )
    target = f"{_abs_col('capacity')}{first_row}"
    for color, fill, condition in (
        ("B91C1C", "FEE2E2", "<"),
        ("15803D", "DCFCE7", ">"),
    ):
        ws.conditional_formatting.add(
            grid,
            FormulaRule(
                formula=[f'AND({cell}<>"",{cell}{condition}{target})'],
                fill=PatternFill(fill_type="solid", bgColor=fill),
                font=Font(bold=True, color=color),
            ),
        )


def _add_bar_rules(
    ws,
    *,
    first_row: int,
    last_row: int,
    last_col: int,
    holiday_range: str | None,
) -> None:
    """Batang timeline sebagai aturan format bersyarat.

    Rumus membaca START/FINISH baris itu dan tanggal di header kolom grid, jadi
    batang ikut bergeser saat START/FINISH diedit tanpa mengecat ulang sel.
    Semua tim memakai warna rencana yang sama agar input aktual (merah/hijau)
    tetap paling menonjol.
    """
    first_col = len(_COLUMNS) + 1
    grid = (
        f"{get_column_letter(first_col)}{first_row}:"
        f"{get_column_letter(last_col)}{last_row}"
    )
    date = f"{get_column_letter(first_col)}${_DAY_ROW}"
    inside = (
        f"{date}>={_abs_col('start')}{first_row},"
        f"{date}<={_abs_col('finish')}{first_row}"
    )
    if holiday_range:
        working = f"WEEKDAY({date},2)<>7,COUNTIF({holiday_range},{date})=0"
        off = f"OR(WEEKDAY({date},2)=7,COUNTIF({holiday_range},{date})>0)"
    else:
        working = f"WEEKDAY({date},2)<>7"
        off = f"WEEKDAY({date},2)=7"
    for pattern, fg, bg, condition in (
        (_PLAN_BAR_PATTERN, _PLAN_BAR_FG, _PLAN_BAR_BG, working),
        (_PLAN_OFF_PATTERN, _PLAN_OFF_FG, _PLAN_OFF_BG, off),
    ):
        ws.conditional_formatting.add(
            grid,
            FormulaRule(
                formula=[f"AND({inside},{condition})"],
                fill=PatternFill(patternType=pattern, fgColor=fg, bgColor=bg),
                font=Font(color="1E293B"),
            ),
        )


def _write_dash_title(ws, title: str, last_col: int) -> None:
    ws.merge_cells(
        start_row=_TITLE_ROW, start_column=1, end_row=_TITLE_ROW, end_column=last_col
    )
    cell = ws.cell(row=_TITLE_ROW, column=1, value=title)
    cell.font = Font(bold=True, size=14)
    cell.alignment = _CENTER


def _write_dark_row(ws, row: int, labels: tuple[str, ...]) -> None:
    """Satu baris header gelap (judul KPI atau header tabel)."""
    for column, name in enumerate(labels, start=1):
        cell = ws.cell(row=row, column=column, value=name)
        cell.font = _WHITE_BOLD
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER
        cell.border = _HEADER_BORDER
    ws.row_dimensions[row].height = 28


def _write_kpi(ws, row: int, values: tuple[tuple[object, str], ...]) -> None:
    for column, (value, number_format) in enumerate(values, start=1):
        cell = ws.cell(row=row, column=column, value=value)
        cell.font = _BOLD
        cell.fill = _TOTAL_FILL
        cell.border = _BORDER
        cell.alignment = _CENTER
        cell.number_format = number_format


def _write_dashboard_rows(ws, first: int, rows: list[tuple[object, str]]) -> None:
    """Baris tabel dashboard: nilai + format per kolom."""
    for offset, values in enumerate(rows):
        for column, (value, number_format) in enumerate(values, start=1):
            cell = ws.cell(row=first + offset, column=column, value=value)
            cell.border = _BORDER
            cell.alignment = _LEFT if column == 1 else _RIGHT
            cell.number_format = number_format


def _write_total_row(ws, row: int, last_col: int) -> None:
    for column in range(1, last_col + 1):
        cell = ws.cell(row=row, column=column)
        cell.fill = _TOTAL_FILL
        cell.border = _BORDER
        cell.font = _BOLD
    ws.cell(row=row, column=1, value="TOTAL").alignment = _LEFT


def _period_buckets(
    days: list[date],
) -> tuple[
    list[tuple[int, int, date]],
    list[tuple[int, int, str]],
    list[tuple[int, int, str]],
]:
    """Pecah grid harian jadi bucket harian/mingguan/bulanan.

    Hasil: (kolom awal 1-based di grid, panjang kolom, label). Minggu memakai
    aturan W1 = tanggal 1-7 seperti header sheet laporan, agar filter dan
    header tidak saling bertentangan.
    """
    daily = [(index + 1, 1, day) for index, day in enumerate(days)]
    weekly: list[tuple[int, int, str]] = []
    monthly: list[tuple[int, int, str]] = []
    for index, day in enumerate(days, start=1):
        month_short = f"{_MONTHS[day.month - 1][:3]} {day.year % 100:02d}"
        week = f"{month_short} W{(day.day - 1) // 7 + 1}"
        if weekly and weekly[-1][2] == week:
            weekly[-1] = (weekly[-1][0], weekly[-1][1] + 1, week)
        else:
            weekly.append((index, 1, week))
        month = f"{_MONTHS[day.month - 1]} {day.year}"
        if monthly and monthly[-1][2] == month:
            monthly[-1] = (monthly[-1][0], monthly[-1][1] + 1, month)
        else:
            monthly.append((index, 1, month))
    return daily, weekly, monthly


def _bucket_plan(
    rows: list[_Row],
    plan: dict[int, dict[date, int | float]],
    buckets: list[tuple[int, int, object]],
    days: list[date],
) -> list[float]:
    """Rencana per bucket dihitung di sini; rencana tidak berubah setelah ekspor."""
    totals = []
    for col_start, col_len, _label in buckets:
        window = days[col_start - 1 : col_start - 1 + col_len]
        totals.append(sum(plan.get(row.id, {}).get(day, 0) for row in rows for day in window))
    return totals


def _write_period_lists(
    ws, daily: list[tuple], weekly: list[tuple], monthly: list[tuple]
) -> dict[str, tuple[str, str]]:
    """Daftar (kolom awal, panjang) per jenis periode di kolom tersembunyi.

    Rujukan INDEX supaya filter bisa menerjemahkan periode ke-N jadi rentang
    kolom tanpa tabel pembantu baru.
    """
    refs: dict[str, tuple[str, str]] = {}
    for key, column, buckets in (
        ("daily", 21, daily),
        ("weekly", 23, weekly),
        ("monthly", 25, monthly),
    ):
        first = get_column_letter(column)
        second = get_column_letter(column + 1)
        for offset, (col_start, col_len, _label) in enumerate(buckets):
            ws.cell(row=_HEADER_ROW + offset, column=column, value=col_start)
            ws.cell(row=_HEADER_ROW + offset, column=column + 1, value=col_len)
        end = _HEADER_ROW + len(buckets) - 1
        refs[key] = (
            f"${first}${_HEADER_ROW}:${first}${end}",
            f"${second}${_HEADER_ROW}:${second}${end}",
        )
        for letter in (first, second):
            ws.column_dimensions[letter].hidden = True
    return refs


def _write_filter(
    ws,
    *,
    dates: str,
    refs: dict[str, tuple[str, str]],
    count: int,
    last_col: int,
) -> None:
    """Bar filter: TAMPILAN (Harian/Mingguan/Bulanan) + PERIODE KE-N.

    Pilihan diterjemahkan ke sel bantu tersembunyi: $N$1 kolom awal grid,
    $N$2 panjang, $N$3/$N$4 tanggal awal/akhir periode terpilih.
    """
    row = _HEADER_ROW
    for column, text in ((1, "TAMPILAN"), (3, "PERIODE KE-"), (5, "PERIODE")):
        cell = ws.cell(row=row, column=column, value=text)
        cell.font = Font(bold=True, size=9, color="334155")
        cell.alignment = _LEFT
    for column, value in ((2, "Harian"), (4, 1)):
        cell = ws.cell(row=row, column=column, value=value)
        cell.font = _BOLD
        cell.alignment = _CENTER
        cell.fill = PatternFill("solid", fgColor="E0F2FE")
        cell.border = _BORDER
    ws.merge_cells(start_row=row, start_column=5, end_row=row, end_column=last_col)
    cell = ws.cell(row=row, column=5)
    cell.value = (
        f'=IFERROR(IF($B${row}="Harian",'
        f'TEXT(INDEX({dates},$N$1),"ddd, d mmm yyyy"),'
        f'IF($B${row}="Mingguan",'
        f'TEXT(INDEX({dates},$N$1),"d mmm")&" - "&'
        f'TEXT(INDEX({dates},$N$1+$N$2-1),"d mmm yyyy"),'
        f'TEXT(INDEX({dates},$N$1),"mmmm yyyy"))),"-")'
    )
    cell.font = _BOLD
    cell.alignment = _LEFT
    ws["N1"] = (
        f'=IFERROR(IF($B${row}="Harian",INDEX({refs["daily"][0]},$D${row}),'
        f'IF($B${row}="Mingguan",INDEX({refs["weekly"][0]},$D${row}),'
        f'INDEX({refs["monthly"][0]},$D${row}))),0)'
    )
    ws["N2"] = (
        f'=IFERROR(IF($B${row}="Harian",INDEX({refs["daily"][1]},$D${row}),'
        f'IF($B${row}="Mingguan",INDEX({refs["weekly"][1]},$D${row}),'
        f'INDEX({refs["monthly"][1]},$D${row}))),0)'
    )
    ws["N3"] = f"=IFERROR(INDEX({dates},$N$1),0)"
    ws["N4"] = f"=IFERROR(INDEX({dates},$N$1+$N$2-1),0)"
    for number in range(1, count + 1):
        ws.cell(row=row + number, column=14, value=number)
    look = DataValidation(
        type="list", formula1='"Harian,Mingguan,Bulanan"', allow_blank=False
    )
    span = DataValidation(
        type="list", formula1=f"$N${row + 1}:$N${row + count}", allow_blank=False
    )
    ws.add_data_validation(look)
    ws.add_data_validation(span)
    look.add(f"B{row}")
    span.add(f"D{row}")
    ws.column_dimensions["N"].hidden = True


def _team_sum(ref: str, criteria: str, column: str, first: int, last: int) -> str:
    """SUMIF kolom bantu tim (O/P/AA) atas baris item yang cocok wildcard TIM."""
    return (
        f"=SUMIF({ref}$G${first}:$G${last},{criteria},"
        f"'Dashboard Tim'!${column}${first}:${column}${last})"
    )


def _write_item_helpers(
    ws,
    name: str,
    item_rows: list[int],
    *,
    day_first: str,
    day_last: str,
    holiday_ref: str,
    with_period_days: bool,
) -> None:
    """Kolom bantu tersembunyi O-S (plus AA bila perlu) per baris item.

    O rencana periode, P aktual periode, Q aktual total, R/S hari di bawah/di
    atas target. Rencana periode = PROD/HARI x hari kerja efektif dalam rentang
    START-FINISH yang beririsan dengan periode terpilih.
    """
    report = f"'{_REPORT_SHEET}'!"
    period = f"'{name}'!"
    for row_index in item_rows:
        grid = f"{report}${day_first}{row_index}:${day_last}{row_index}"
        sliced = f"INDEX({grid},1,{period}$N$1):INDEX({grid},1,{period}$N$1+{period}$N$2-1)"
        target = f"{report}H{row_index}"
        plan = (
            f"=IFERROR({report}H{row_index}*MAX(0,"
            f"_xlfn.NETWORKDAYS.INTL(MAX({period}$N$3,{report}I{row_index}),"
            f"MIN({period}$N$4,{report}J{row_index}),11{holiday_ref})),0)"
        )
        values = (
            (plan, "#,##0.###"),
            (f"=IFERROR(SUM({sliced}),0)", "#,##0.###"),
            (f"=SUM({grid})", "#,##0.###"),
            (f'=COUNTIFS({grid},"<>",{grid},"<"&{target})', "0"),
            (f'=COUNTIFS({grid},"<>",{grid},">"&{target})', "0"),
        )
        for column, (value, number_format) in enumerate(values, start=15):
            cell = ws.cell(row=row_index, column=column, value=value)
            cell.number_format = number_format
        if with_period_days:
            cell = ws.cell(
                row=row_index,
                column=27,
                value=f'=IFERROR(COUNTIFS({sliced},"<>",{sliced},"<"&{target}),0)',
            )
            cell.number_format = "0"
            ws.column_dimensions[get_column_letter(27)].hidden = True
    for column in range(15, 20):
        ws.column_dimensions[get_column_letter(column)].hidden = True


def _bar_chart(
    ws,
    title: str,
    anchor: str,
    *,
    head: int,
    first: int,
    last: int,
    cats: int = 1,
    series: tuple[int, int] = (2, 3),
    colors: tuple[str, ...] = ("93C5FD", "2563EB"),
) -> None:
    chart = BarChart()
    chart.type = "col"
    chart.title = title
    chart.height = 8
    chart.width = 15
    chart.legend.position = "b"
    chart.gapWidth = 60
    chart.add_data(
        Reference(ws, min_col=series[0], max_col=series[1], min_row=head, max_row=last),
        titles_from_data=True,
    )
    chart.set_categories(Reference(ws, min_col=cats, min_row=first, max_row=last))
    for line, color in zip(chart.series, colors):
        line.graphicalProperties.solidFill = color
        line.graphicalProperties.line.solidFill = color
    ws.add_chart(chart, anchor)


def _line_chart(
    ws,
    title: str,
    anchor: str,
    *,
    head: int,
    first: int,
    last: int,
    cats: int = 1,
    series: tuple[int, int] = (5, 6),
    colors: tuple[str, ...] = ("94A3B8", "2563EB"),
) -> None:
    chart = LineChart()
    chart.title = title
    chart.height = 8
    chart.width = 15
    chart.legend.position = "b"
    chart.add_data(
        Reference(ws, min_col=series[0], max_col=series[1], min_row=head, max_row=last),
        titles_from_data=True,
    )
    chart.set_categories(Reference(ws, min_col=cats, min_row=first, max_row=last))
    for line, color in zip(chart.series, colors):
        line.graphicalProperties.line.solidFill = color
        line.graphicalProperties.line.width = 22000
    ws.add_chart(chart, anchor)


def _write_dashboards(
    wb,
    rows: list[_Row],
    plan: dict[int, dict[date, int | float]],
    item_rows: list[int],
    days: list[date],
    holiday_ref: str,
) -> None:
    """Dua dashboard baca-saja: KPI, filter periode, chart, dan rincian.

    Aktual dibaca langsung dari sel input user; rencana periode memakai
    PROD/HARI x hari kerja efektif. Filter Harian/Mingguan/Bulanan hanya
    menggeser rentang kolom grid, jadi satu pilihan mengubah seluruh dashboard.
    """
    prog = wb.create_sheet("Dashboard Progress", 1)
    tim = wb.create_sheet("Dashboard Tim", 2)
    _write_dash_title(prog, "DASHBOARD PROGRESS", 6)
    _write_dash_title(tim, "DASHBOARD TIM", 7)
    for column, width in enumerate((28, 12, 12, 12, 12, 12), start=1):
        prog.column_dimensions[get_column_letter(column)].width = width
    for column, width in enumerate((28, 8, 12, 12, 12, 11, 13), start=1):
        tim.column_dimensions[get_column_letter(column)].width = width

    pct, qty = '0.00"%"', "General"
    ref = f"'{_REPORT_SHEET}'!"
    kpi_row = _HEADER_ROW + 2
    kpi_value = _HEADER_ROW + 3
    period_row = _HEADER_ROW + 5
    period_value = _HEADER_ROW + 6
    detail_row = _HEADER_ROW + 8
    detail_head = _HEADER_ROW + 9
    detail_first = _HEADER_ROW + 10

    if not rows or not days:
        _write_dark_row(
            prog,
            kpi_row,
            (
                "TOTAL ITEM",
                "TOTAL VOLUME",
                "AKTUAL",
                "PROGRES AKTUAL (%)",
                "HARI < TARGET",
                "HARI > TARGET",
            ),
        )
        _write_kpi(
            prog,
            kpi_value,
            ((len(rows), "0"), (0, qty), (0, qty), (0, pct), (0, "0"), (0, "0")),
        )
        _write_dark_row(
            tim,
            kpi_row,
            ("TOTAL TIM", "TOTAL ITEM", "AKTUAL", "PROGRES AKTUAL (%)", "HARI < TARGET"),
        )
        _write_kpi(
            tim, kpi_value, ((0, "0"), (len(rows), "0"), (0, qty), (0, pct), (0, "0"))
        )
        return

    day_first = get_column_letter(len(_COLUMNS) + 1)
    day_last = get_column_letter(len(_COLUMNS) + len(days))
    first, last = item_rows[0], item_rows[-1]
    height = last - first + 1
    grid_anchor = f"{ref}${day_first}${first}:${day_first}${last}"
    dates = f"{ref}$M$6:${day_last}$6"
    daily, weekly, monthly = _period_buckets(days)
    weekly_plan = _bucket_plan(rows, plan, weekly, days)
    monthly_plan = _bucket_plan(rows, plan, monthly, days)

    for ws, name, last_col in ((prog, "Dashboard Progress", 6), (tim, "Dashboard Tim", 7)):
        refs = _write_period_lists(ws, daily, weekly, monthly)
        _write_filter(
            ws, dates=dates, refs=refs, count=len(daily), last_col=last_col
        )
        _write_item_helpers(
            ws,
            name,
            item_rows,
            day_first=day_first,
            day_last=day_last,
            holiday_ref=holiday_ref,
            with_period_days=name == "Dashboard Tim",
        )

    volume = f"=SUM({ref}B{first}:B{last})"

    def spread(sheet: str, column: str) -> str:
        return f"=SUM('{sheet}'!${column}${first}:${column}${last})"

    # ---- Dashboard Progress ------------------------------------------------
    _write_dark_row(
        prog,
        kpi_row,
        (
            "TOTAL ITEM",
            "TOTAL VOLUME",
            "AKTUAL",
            "PROGRES AKTUAL (%)",
            "HARI < TARGET",
            "HARI > TARGET",
        ),
    )
    _write_kpi(
        prog,
        kpi_value,
        (
            (len(rows), "0"),
            (volume, qty),
            (spread("Dashboard Progress", "Q"), qty),
            (f"=IFERROR(C{kpi_value}/B{kpi_value}*100,0)", pct),
            (spread("Dashboard Progress", "R"), "0"),
            (spread("Dashboard Progress", "S"), "0"),
        ),
    )
    _write_dark_row(
        prog,
        period_row,
        ("RENCANA PERIODE", "AKTUAL PERIODE", "DEVIASI", "PROGRES PERIODE (%)"),
    )
    _write_kpi(
        prog,
        period_value,
        (
            (spread("Dashboard Progress", "O"), qty),
            (spread("Dashboard Progress", "P"), qty),
            (f"=B{period_value}-A{period_value}", qty),
            (f"=IFERROR(B{period_value}/A{period_value}*100,0)", pct),
        ),
    )

    # Area selalu berurutan di sheet laporan, jadi baris itemnya satu rentang.
    area_ranges: list[tuple[str, int, int, int]] = []
    for row, row_index in zip(rows, item_rows):
        if area_ranges and area_ranges[-1][0] == row.area:
            area, area_first, _area_last, count = area_ranges[-1]
            area_ranges[-1] = (area, area_first, row_index, count + 1)
        else:
            area_ranges.append((row.area, row_index, row_index, 1))

    prog.cell(
        row=detail_row,
        column=1,
        value="RINCIAN RENCANA vs AKTUAL PER AREA (PERIODE TERPILIH)",
    ).font = Font(bold=True, size=11, color="1E293B")
    _write_dark_row(
        prog, detail_head, ("AREA", "ITEM", "RENCANA", "AKTUAL", "DEVIASI", "PROGRES (%)")
    )
    table: list[tuple[object, str]] = []
    for offset, (area, area_first, area_last, count) in enumerate(area_ranges):
        r = detail_first + offset
        table.append(
            (
                (area, "General"),
                (count, "0"),
                (
                    f"=SUM('Dashboard Progress'!$O${area_first}:$O${area_last})",
                    qty,
                ),
                (
                    f"=SUM('Dashboard Progress'!$P${area_first}:$P${area_last})",
                    qty,
                ),
                (f"=D{r}-C{r}", qty),
                (f"=IFERROR(D{r}/C{r}*100,0)", pct),
            )
        )
    _write_dashboard_rows(prog, detail_first, table)
    detail_total = detail_first + len(area_ranges)
    _write_total_row(prog, detail_total, 6)
    for column, number_format in ((2, "0"), (3, qty), (4, qty), (5, qty)):
        letter = get_column_letter(column)
        cell = prog.cell(
            row=detail_total,
            column=column,
            value=f"=SUM({letter}{detail_first}:{letter}{detail_total - 1})",
        )
        cell.number_format = number_format
        cell.alignment = _RIGHT
    cell = prog.cell(
        row=detail_total,
        column=6,
        value=f"=IFERROR(D{detail_total}/C{detail_total}*100,0)",
    )
    cell.number_format = pct
    cell.alignment = _RIGHT

    # Rekap mingguan/bulanan: satu baris per bucket, sumber chart.
    week_title = detail_total + 2
    prog.cell(row=week_title, column=1, value="REKAP MINGGUAN").font = Font(
        bold=True, size=11, color="1E293B"
    )
    _write_dark_row(
        prog,
        week_title + 1,
        ("MINGGU", "RENCANA", "AKTUAL", "DEVIASI", "KUM. RENCANA", "KUM. AKTUAL"),
    )
    week_first = week_title + 2
    table = []
    for offset, (col_start, col_len, label) in enumerate(weekly):
        r = week_first + offset
        table.append(
            (
                (label, "General"),
                (weekly_plan[offset], qty),
                (f"=SUM(OFFSET({grid_anchor},0,{col_start - 1},{height},{col_len}))", qty),
                (f"=C{r}-B{r}", qty),
                (f"=SUM($B${week_first}:B{r})", qty),
                (f"=SUM($C${week_first}:C{r})", qty),
            )
        )
    _write_dashboard_rows(prog, week_first, table)
    week_total = week_first + len(weekly)
    _write_total_row(prog, week_total, 6)
    for column, number_format in ((2, qty), (3, qty), (4, qty), (5, qty), (6, qty)):
        letter = get_column_letter(column)
        cell = prog.cell(
            row=week_total,
            column=column,
            value=f"=SUM({letter}{week_first}:{letter}{week_total - 1})",
        )
        cell.number_format = number_format
        cell.alignment = _RIGHT

    month_title = week_total + 2
    prog.cell(row=month_title, column=1, value="REKAP BULANAN").font = Font(
        bold=True, size=11, color="1E293B"
    )
    _write_dark_row(prog, month_title + 1, ("BULAN", "RENCANA", "AKTUAL", "DEVIASI"))
    month_first = month_title + 2
    table = []
    for offset, (col_start, col_len, label) in enumerate(monthly):
        r = month_first + offset
        table.append(
            (
                (label, "General"),
                (monthly_plan[offset], qty),
                (f"=SUM(OFFSET({grid_anchor},0,{col_start - 1},{height},{col_len}))", qty),
                (f"=C{r}-B{r}", qty),
            )
        )
    _write_dashboard_rows(prog, month_first, table)
    month_total = month_first + len(monthly)
    _write_total_row(prog, month_total, 4)
    for column, number_format in ((2, qty), (3, qty), (4, qty)):
        letter = get_column_letter(column)
        cell = prog.cell(
            row=month_total,
            column=column,
            value=f"=SUM({letter}{month_first}:{letter}{month_total - 1})",
        )
        cell.number_format = number_format
        cell.alignment = _RIGHT

    _bar_chart(
        prog,
        "Rencana vs Aktual per Minggu",
        f"H{kpi_row}",
        head=week_title + 1,
        first=week_first,
        last=week_total - 1,
    )
    _bar_chart(
        prog,
        "Rencana vs Aktual per Bulan",
        f"H{kpi_row + 18}",
        head=month_title + 1,
        first=month_first,
        last=month_total - 1,
    )
    _line_chart(
        prog,
        "Kumulatif Volume (Rencana vs Aktual)",
        f"H{kpi_row + 36}",
        head=week_title + 1,
        first=week_first,
        last=week_total - 1,
    )

    # ---- Dashboard Tim -----------------------------------------------------
    counts: dict[str, int] = {}
    for row in rows:
        for name in row.teams.split(", ") if row.teams else ():
            counts[name] = counts.get(name, 0) + 1
    team_names = sorted(counts)

    _write_dark_row(
        tim,
        kpi_row,
        ("TOTAL TIM", "TOTAL ITEM", "AKTUAL", "PROGRES AKTUAL (%)", "HARI < TARGET"),
    )
    _write_kpi(
        tim,
        kpi_value,
        (
            (len(team_names), "0"),
            (len(rows), "0"),
            (spread("Dashboard Tim", "Q"), qty),
            (f"=IFERROR(C{kpi_value}/SUM({ref}B{first}:B{last})*100,0)", pct),
            (spread("Dashboard Tim", "R"), "0"),
        ),
    )
    _write_dark_row(
        tim,
        period_row,
        ("RENCANA PERIODE", "AKTUAL PERIODE", "DEVIASI", "PROGRES PERIODE (%)"),
    )
    _write_kpi(
        tim,
        period_value,
        (
            (spread("Dashboard Tim", "O"), qty),
            (spread("Dashboard Tim", "P"), qty),
            (f"=B{period_value}-A{period_value}", qty),
            (f"=IFERROR(B{period_value}/A{period_value}*100,0)", pct),
        ),
    )

    tim.cell(
        row=detail_row,
        column=1,
        value="RINCIAN RENCANA vs AKTUAL PER TIM (PERIODE TERPILIH)",
    ).font = Font(bold=True, size=11, color="1E293B")
    _write_dark_row(
        tim,
        detail_head,
        ("TIM", "ITEM", "RENCANA", "AKTUAL", "DEVIASI", "PROGRES (%)", "HARI < TARGET"),
    )
    # shortcut: tim dibaca dari teks "A, B" di kolom TIM dan dicocokkan dengan
    # wildcard; nama tim yang memuat "*", "?" atau ", " bisa salah hitung.
    table = []
    for offset, name in enumerate(team_names):
        r = detail_first + offset
        criteria = f'"*"&$A{r}&"*"'
        table.append(
            (
                (name, "General"),
                (counts[name], "0"),
                (_team_sum(ref, criteria, "O", first, last), qty),
                (_team_sum(ref, criteria, "P", first, last), qty),
                (f"=D{r}-C{r}", qty),
                (f"=IFERROR(D{r}/C{r}*100,0)", pct),
                (_team_sum(ref, criteria, "AA", first, last), "0"),
            )
        )
    _write_dashboard_rows(tim, detail_first, table)
    detail_total = detail_first + len(team_names)
    _write_total_row(tim, detail_total, 7)
    for column, number_format in ((2, "0"), (3, qty), (4, qty), (5, qty), (7, "0")):
        letter = get_column_letter(column)
        cell = tim.cell(
            row=detail_total,
            column=column,
            value=f"=SUM({letter}{detail_first}:{letter}{detail_total - 1})",
        )
        cell.number_format = number_format
        cell.alignment = _RIGHT
    cell = tim.cell(
        row=detail_total,
        column=6,
        value=f"=IFERROR(D{detail_total}/C{detail_total}*100,0)",
    )
    cell.number_format = pct
    cell.alignment = _RIGHT

    if team_names:
        _bar_chart(
            tim,
            "Rencana vs Aktual per Tim",
            f"I{kpi_row}",
            head=detail_head,
            first=detail_first,
            last=detail_total - 1,
            series=(3, 4),
        )
        _bar_chart(
            tim,
            "Progres per Tim (%)",
            f"I{kpi_row + 18}",
            head=detail_head,
            first=detail_first,
            last=detail_total - 1,
            series=(6, 6),
            colors=("2563EB",),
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
    ws.title = _REPORT_SHEET
    last_col = max(len(_COLUMNS) + len(days), len(_COLUMNS))
    _write_title(ws)
    _write_header(ws, days, exceptions)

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
    efforts: list[tuple[int, str, str, float]] = []
    bands: list[tuple[int, str, object]] = []
    current: tuple[str, str] | None = None
    for row in rows:
        group = (row.area, row.scope)
        if current is None or group[0] != current[0]:
            _write_band(ws, excel_row, row.area, _GROUP_FILL, last_col)
            bands.append((excel_row, row.area, _GROUP_FILL))
            excel_row += 1
            scope_no = 0
        if group != current:
            # Hanya Cakupan yang dinomori, diulang dari 1 di tiap Area.
            scope_no += 1
            label = f"{scope_no}. {row.scope}"
            _write_band(ws, excel_row, label, _SCOPE_FILL, last_col)
            bands.append((excel_row, label, _SCOPE_FILL))
            excel_row += 1
        current = group

        first_item_row = first_item_row or excel_row
        last_item_row = excel_row
        item_rows.append(excel_row)
        efforts.append((excel_row, row.area, row.item, row.effort))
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
        # Grid harian dikosongkan untuk input aktual user; rencana tidak ditulis
        # ke sini supaya angka manual tidak tertimpa.
        for column, _day in enumerate(days, start=len(_COLUMNS) + 1):
            cell = ws.cell(row=excel_row, column=column)
            cell.border = _BORDER
            cell.alignment = _CENTER
            cell.number_format = _GRID_FORMAT
        excel_row += 1

    # Batang timeline = aturan format bersyarat, bukan sel dicat statis.
    # Warna input aktual: hijau/merah terhadap PROD/HARI, didahulukan dari batang.
    if rows and days:
        _add_actual_rules(
            ws,
            first_row=first_item_row,
            last_row=last_item_row,
            last_col=last_col,
        )
        _add_bar_rules(
            ws,
            first_row=first_item_row,
            last_row=last_item_row,
            last_col=last_col,
            holiday_range=holiday_range,
        )

    # BOBOT = porsi effort item terhadap total; PROGRES = BOBOT x porsi volume
    # terpasang (INSTALL S/D + aktual yang diketik user di grid harian).
    day_first = get_column_letter(len(_COLUMNS) + 1)
    day_last = get_column_letter(last_col)
    for row_index in item_rows:
        basis = f"'{_BASIS_SHEET}'!{_BASIS_COL}"
        ws.cell(row=row_index, column=_COL["weight"]).value = (
            f"=IFERROR({basis}{row_index}"
            f"/SUM({basis}{first_item_row}:{_BASIS_COL}{last_item_row})*100,0)"
        )
        installed = _ref("installed", row_index)
        actual = (
            f"{installed}+SUM({day_first}{row_index}:{day_last}{row_index})"
            if days
            else installed
        )
        ws.cell(row=row_index, column=_COL["progress"]).value = (
            f"=IFERROR({_ref('weight', row_index)}*({actual})"
            f"/{_ref('qty', row_index)},0)"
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

    # Sheet bantu tersembunyi: susunan barisnya meniru sheet laporan (band Area,
    # band Cakupan, lalu item) agar effort tiap item tidak ambigu.
    basis = wb.create_sheet(_BASIS_SHEET)
    basis.merge_cells(
        start_row=_TITLE_ROW, start_column=1, end_row=_TITLE_ROW, end_column=2
    )
    title = basis.cell(row=_TITLE_ROW, column=1, value="BOBOT DASAR")
    title.font = Font(bold=True, size=14)
    title.alignment = _CENTER
    for column, name in (("A", "URAIAN PEKERJAAN"), (_BASIS_COL, "EFFORT (MH)")):
        cell = basis[f"{column}{_HEADER_ROW}"]
        cell.value = name
        cell.font = _WHITE_BOLD
        cell.fill = _HEADER_FILL
        cell.alignment = _CENTER
        cell.border = _HEADER_BORDER
    for column, width in (("A", 34), (_BASIS_COL, 11)):
        basis.column_dimensions[column].width = width
    for row_index, label, fill in bands:
        for column in (1, 2):
            cell = basis.cell(row=row_index, column=column)
            cell.fill = fill
            cell.border = _BORDER
        basis.merge_cells(
            start_row=row_index, start_column=1, end_row=row_index, end_column=2
        )
        cell = basis.cell(row=row_index, column=1, value=label)
        cell.data_type = "s"
        cell.font = _BOLD
        cell.alignment = _LEFT
        basis.row_dimensions[row_index].height = 18
    for row_index, _area, item, effort in efforts:
        cell = basis.cell(row=row_index, column=1, value=item)
        cell.data_type = "s"
        cell.border = _BORDER
        cell.alignment = _LEFT
        cell = basis.cell(row=row_index, column=2, value=effort)
        cell.number_format = _NUMBER_FORMATS["mh"]
        cell.border = _BORDER
        cell.alignment = _RIGHT
    basis.sheet_state = "hidden"

    _write_dashboards(wb, rows, plan, item_rows, days, holiday_ref)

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
            if status == "Libur nasional":
                cell.fill = _HOLIDAY_FILL
            elif status != "Hari kerja":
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