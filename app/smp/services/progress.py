"""Model baca Rencana Progress (F07): Kurva-S dan matriks periode.

Hanya membaca tabel hasil ``daily_plan_buckets`` dan kolom hasil
``scope_work_items``; tidak menghitung ulang (TRD FR12). Bobot dan kuantitas
disimpan sebagai bilangan bulat berskala; lihat :data:`PERCENT_SCALE` dan
:data:`QTY_SCALE`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    FacilityArea,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemType,
)
from smp.services.engine import PERCENT_SCALE

QTY_SCALE = 1_000
GRANULARITIES = ("DAILY", "WEEKLY", "MONTHLY")
_MONTHS = (
    "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
)
_MONTHS_SHORT = (
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
)

# Kanvas Kurva-S dalam satuan viewBox; skala ke lebar kartu lewat SVG.
_CHART_W, _CHART_H = 760, 280
_PAD_L, _PAD_R, _PAD_T, _PAD_B = 52, 24, 24, 44


@dataclass
class _Agg:
    weight: int = 0
    qty: dict[int, int] = field(default_factory=dict)
    dates: set[date] = field(default_factory=set)
    team_qty: dict[int, dict[int, int]] = field(default_factory=dict)


@dataclass(frozen=True)
class AreaOption:
    id: int
    name: str


@dataclass(frozen=True)
class TypeColumn:
    id: int
    name: str
    uom: str


@dataclass(frozen=True)
class TeamPlan:
    name: str
    code: str
    planned_qty: int


@dataclass(frozen=True)
class ItemPlan:
    name: str
    code: str
    uom: str
    target_qty: int
    teams: list[TeamPlan]


@dataclass(frozen=True)
class ScopePlan:
    name: str
    items: list[ItemPlan]


@dataclass(frozen=True)
class AreaPlan:
    name: str
    scopes: list[ScopePlan]


@dataclass(frozen=True)
class PeriodRow:
    key: str
    label: str
    short: str
    qty_by_type: dict[int, int]
    active_days: int
    added_pct: float
    cumulative_pct: float
    planned_areas: list[AreaPlan]


@dataclass(frozen=True)
class CurvePoint:
    x: float
    y: float
    label_y: float
    value: float
    label: str
    short: str
    show_x: bool
    show_value: bool
    initial: bool
    radius: float
    label_x: float
    anchor: str
    key: str | None
    added_pct: float
    active_days: int
    band_x0: float
    band_x1: float
    is_peak: bool = False


@dataclass(frozen=True)
class GridLine:
    pct: int
    y: float


@dataclass(frozen=True)
class Chart:
    width: int
    height: int
    pad_l: int
    pad_t: int
    plot_w: int
    plot_h: int
    grid: list[GridLine]
    points: list[CurvePoint]
    polyline: str
    area_path: str


@dataclass(frozen=True)
class ProgressView:
    granularity: str
    area_id: int | None
    area_name: str | None
    areas: list[AreaOption]
    types: list[TypeColumn]
    periods: list[PeriodRow]
    initial_pct: float
    target_pct: float
    period_count: int
    active_days: int
    peak_label: str | None
    peak_added_pct: float
    chart: Chart
    has_data: bool


def _period_key(day: date, granularity: str) -> str:
    if granularity == "WEEKLY":
        return (day - timedelta(days=day.weekday())).isoformat()
    if granularity == "MONTHLY":
        return f"{day.year:04d}-{day.month:02d}"
    return day.isoformat()


def _period_label(key: str, granularity: str) -> tuple[str, str]:
    if granularity == "MONTHLY":
        year, month = int(key[:4]), int(key[5:7])
        return f"{_MONTHS[month - 1]} {year}", f"{_MONTHS_SHORT[month - 1]} {year}"
    start = date.fromisoformat(key)
    day_short = f"{start.day} {_MONTHS_SHORT[start.month - 1]}"
    if granularity == "WEEKLY":
        end = start + timedelta(days=6)
        if (start.month, start.year) == (end.month, end.year):
            span = f"{start.day}-{end.day} {_MONTHS_SHORT[start.month - 1]} {start.year}"
        else:
            span = (
                f"{start.day} {_MONTHS_SHORT[start.month - 1]} - "
                f"{end.day} {_MONTHS_SHORT[end.month - 1]} {end.year}"
            )
        return f"Minggu {span}", day_short
    return f"{start.day} {_MONTHS_SHORT[start.month - 1]} {start.year}", day_short


def _build_chart(
    values: list[float],
    labels: list[tuple[str, str]],
    initial_label: str,
    keys: list[str | None],
    added: list[float],
    days: list[int],
    peak_key: str | None = None,
) -> Chart:
    plot_w = _CHART_W - _PAD_L - _PAD_R
    plot_h = _CHART_H - _PAD_T - _PAD_B
    count = len(values)
    show_all_values = count <= 13
    # Label tiap ~8 periode; titik awal dan titik akhir selalu diberi label.
    label_every = max(1, math.ceil((count - 1) / 8)) if count > 1 else 1
    radius = 4.5 if count <= 20 else (2.6 if count <= 60 else 1.8)
    # Jarak minimum antar label sumbu agar tidak saling menimpa.
    min_label_gap = 46.0

    coords: list[tuple[float, float]] = []
    for index, value in enumerate(values):
        x = _PAD_L + plot_w / 2 if count == 1 else _PAD_L + index / (count - 1) * plot_w
        clamped = min(100.0, max(0.0, value))
        y = _PAD_T + plot_h - clamped / 100 * plot_h
        coords.append((x, y))

    points: list[CurvePoint] = []
    last_label_x: float | None = None
    for index, value in enumerate(values):
        x, y = coords[index]
        is_last = index == count - 1
        is_peak = peak_key is not None and keys[index] == peak_key
        label = "Bobot terpasang awal" if index == 0 else labels[index - 1][0]
        short = initial_label if index == 0 else labels[index - 1][1]
        if index == 0:
            anchor, label_x = "start", x + 4
        elif is_last:
            anchor, label_x = "end", x - 2
        else:
            anchor, label_x = "middle", x
        if index == 0 or is_last:
            # Ujung kurva: label di bawah titik agar tidak menabrak garis.
            label_y = y + 17
        else:
            label_y = max(_PAD_T + 10, y - 9)
        # Area klik selebar setengah jarak ke titik tetangga (seperti prototipe).
        band_x0 = _PAD_L if index == 0 else (coords[index - 1][0] + x) / 2
        band_x1 = _PAD_L + plot_w if is_last else (x + coords[index + 1][0]) / 2
        candidate = (
            (index == 0)
            or is_last
            or count <= 13
            or (index >= 3 and (index - 3) % label_every == 0)
        )
        # Label sumbu hanya tampil bila jaraknya cukup jauh dari label sebelumnya.
        show_x = is_last or (
            candidate and (last_label_x is None or x - last_label_x >= min_label_gap)
        )
        if show_x:
            last_label_x = x
        points.append(
            CurvePoint(
                x=x,
                y=y,
                label_y=label_y,
                value=value,
                label=label,
                short=short,
                show_x=show_x,
                show_value=show_all_values or index == 0 or is_last,
                initial=index == 0,
                radius=4.5 if index == 0 else radius,
                label_x=label_x,
                anchor=anchor,
                key=keys[index],
                added_pct=added[index],
                active_days=days[index],
                band_x0=band_x0,
                band_x1=band_x1,
                is_peak=is_peak,
            )
        )

    grid = [
        GridLine(pct=pct, y=_PAD_T + plot_h - pct / 100 * plot_h)
        for pct in (0, 25, 50, 75, 100)
    ]
    polyline = " ".join(f"{x:.1f},{y:.1f}" for x, y in coords)
    bottom = _PAD_T + plot_h
    area_path = ""
    if coords:
        path = f"M {coords[0][0]:.1f} {bottom:.1f}"
        for x, y in coords:
            path += f" L {x:.1f} {y:.1f}"
        path += f" L {coords[-1][0]:.1f} {bottom:.1f} Z"
        area_path = path
    return Chart(
        width=_CHART_W,
        height=_CHART_H,
        pad_l=_PAD_L,
        pad_t=_PAD_T,
        plot_w=plot_w,
        plot_h=plot_h,
        grid=grid,
        points=points,
        polyline=polyline,
        area_path=area_path,
    )


def _planned_areas(
    team_qty: dict[int, dict[int, int]],
    items: dict[int, ScopeWorkItem],
    scopes: dict[int, Scope],
    areas: dict[int, str],
    types: dict[int, WorkItemType],
    teams: dict[int, Team],
) -> list[AreaPlan]:
    grouped: dict[int, dict[int, list[ItemPlan]]] = {}
    for item_id in sorted(team_qty, key=lambda i: (
        scopes[items[i].scope_id].facility_area_id,
        scopes[items[i].scope_id].sequence_order,
        types[items[i].work_item_type_id].name.casefold(),
        i,
    )):
        item = items[item_id]
        scope = scopes[item.scope_id]
        kind = types[item.work_item_type_id]
        allocations = team_qty[item_id]
        item_plans = grouped.setdefault(scope.facility_area_id, {}).setdefault(scope.id, [])
        item_plans.append(ItemPlan(
            name=kind.name,
            code=kind.code,
            uom=kind.default_uom,
            target_qty=item.qty_target,
            teams=[
                TeamPlan(teams[t].name, teams[t].code, allocations[t])
                for t in sorted(allocations, key=lambda t: (teams[t].name.casefold(), teams[t].code))
            ],
        ))
    return [
        AreaPlan(areas[area_id], [ScopePlan(scopes[i].name, plans) for i, plans in group.items()])
        for area_id, group in grouped.items()
    ]


def progress_view(
    s: Session, *, area_id: int | None = None, granularity: str = "WEEKLY"
) -> ProgressView:
    granularity = granularity if granularity in GRANULARITIES else "WEEKLY"
    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    area_name = next((a.name for a in areas if a.id == area_id), None)
    if area_name is None:
        area_id = None

    scopes = {scope.id: scope for scope in s.scalars(select(Scope))}
    items = [
        item for item in s.scalars(select(ScopeWorkItem))
        if area_id is None or scopes[item.scope_id].facility_area_id == area_id
    ]
    items_by_id = {item.id: item for item in items}
    area_names = {area.id: area.name for area in areas}
    teams_by_id = {team.id: team for team in s.scalars(select(Team))}
    initial = sum(item.installed_weight_percentage for item in items)
    target = sum(item.weight_percentage for item in items)

    types_by_id = {kind.id: kind for kind in s.scalars(select(WorkItemType))}
    types = sorted(
        (TypeColumn(id=t.id, name=t.name, uom=t.default_uom) for t in types_by_id.values()),
        key=lambda t: t.name.lower(),
    )

    agg: dict[str, _Agg] = {}
    for bucket in s.scalars(select(DailyPlanBucket).order_by(DailyPlanBucket.plan_date)):
        item = items_by_id.get(bucket.scope_work_item_id)
        if item is None:
            continue
        row = agg.setdefault(_period_key(bucket.plan_date, granularity), _Agg())
        row.weight += bucket.planned_weight_percentage
        type_id = item.work_item_type_id
        row.qty[type_id] = row.qty.get(type_id, 0) + bucket.planned_qty
        row.dates.add(bucket.plan_date)
        # Bucket lama berkuantitas nol tetap masuk ringkasan, tetapi bukan alokasi tim.
        if bucket.planned_qty > 0:
            team_qty = row.team_qty.setdefault(item.id, {})
            team_qty[bucket.team_id] = team_qty.get(bucket.team_id, 0) + bucket.planned_qty

    cap = max(target, initial)
    cumulative = initial
    periods: list[PeriodRow] = []
    chart_values: list[float] = [initial / PERCENT_SCALE]
    chart_labels: list[tuple[str, str]] = []
    chart_keys: list[str | None] = [None]
    chart_added: list[float] = [0.0]
    chart_days: list[int] = [0]
    total_days = 0
    peak_key: str | None = None
    peak_weight = 0
    for key in sorted(agg):
        row = agg[key]
        cumulative = min(cap, cumulative + row.weight)
        label, short = _period_label(key, granularity)
        periods.append(
            PeriodRow(
                key=key,
                label=label,
                short=short,
                qty_by_type=dict(row.qty),
                active_days=len(row.dates),
                added_pct=round(row.weight / PERCENT_SCALE, 2),
                cumulative_pct=round(cumulative / PERCENT_SCALE, 2),
                planned_areas=_planned_areas(
                    row.team_qty, items_by_id, scopes, area_names, types_by_id, teams_by_id
                ),
            )
        )
        chart_values.append(cumulative / PERCENT_SCALE)
        chart_labels.append((label, short))
        chart_keys.append(key)
        chart_added.append(row.weight / PERCENT_SCALE)
        chart_days.append(len(row.dates))
        total_days += len(row.dates)
        if row.weight > peak_weight:
            peak_weight = row.weight
            peak_key = key

    peak_label = _period_label(peak_key, granularity)[0] if peak_key else None
    chart = _build_chart(
        chart_values,
        chart_labels,
        "Awal",
        chart_keys,
        chart_added,
        chart_days,
        peak_key=peak_key,
    )
    return ProgressView(
        granularity=granularity,
        area_id=area_id,
        area_name=area_name,
        areas=[AreaOption(id=a.id, name=a.name) for a in areas],
        types=types,
        periods=periods,
        initial_pct=round(initial / PERCENT_SCALE, 2),
        target_pct=round(target / PERCENT_SCALE, 2),
        period_count=len(periods),
        active_days=total_days,
        peak_label=peak_label,
        peak_added_pct=round(peak_weight / PERCENT_SCALE, 2),
        chart=chart,
        has_data=bool(periods),
    )
