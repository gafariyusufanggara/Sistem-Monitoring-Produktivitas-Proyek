"""Model baca Rencana Produktivitas (F07): histogram personel dan matriks periode.

Hanya membaca tabel hasil ``daily_plan_buckets`` dan kolom hasil
``scope_work_items``; tidak menghitung ulang jadwal (TRD FR12). Effort/MH tidak
pernah ditampilkan (FR16).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    FacilityArea,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import PERCENT_SCALE
from smp.services.planning import pct
from smp.services.progress import GRANULARITIES, _period_key, _period_label


@dataclass(frozen=True)
class AreaOption:
    id: int
    name: str


@dataclass(frozen=True)
class ScopeOption:
    id: int
    name: str
    sequence_order: int


@dataclass(frozen=True)
class AreaScopes:
    id: int
    name: str
    scopes: list[ScopeOption]


@dataclass(frozen=True)
class Stat:
    label: str
    value: str
    sub: str


@dataclass(frozen=True)
class TypeColumn:
    id: int
    name: str
    uom: str


@dataclass(frozen=True)
class TeamPeak:
    name: str
    headcount: int


@dataclass(frozen=True)
class TeamLoad:
    name: str
    headcount: int
    days: int
    share_pct: float


@dataclass(frozen=True)
class PeriodRow:
    key: str
    label: str
    short: str
    peak: int
    peak_date: date | None
    peak_days: int
    active_days: int
    team_count: int
    added_pct: float
    cumulative_pct: float
    areas: list[AreaScopes]
    peak_teams: list[TeamPeak]
    qty_by_type: dict[int, int]
    height_pct: float
    is_selected: bool = False
    is_peak: bool = False


@dataclass(frozen=True)
class ProductivityView:
    granularity: str
    area_id: int | None
    area_name: str | None
    areas: list[AreaOption]
    types: list[TypeColumn]
    periods: list[PeriodRow]
    selected: PeriodRow | None
    team_load: list[TeamLoad]
    horizon_days: int
    stats: list[Stat]
    axis: list[int]
    peak: int
    period_count: int
    has_areas: bool
    has_data: bool


@dataclass
class _Agg:
    weight: int = 0
    qty: dict[int, int] = field(default_factory=dict)
    dates: set[date] = field(default_factory=set)
    teams: set[int] = field(default_factory=set)
    day_teams: dict[date, set[int]] = field(default_factory=dict)
    scopes: set[int] = field(default_factory=set)


def productivity_view(
    s: Session,
    *,
    area_id: int | None = None,
    granularity: str = "WEEKLY",
    period: str | None = None,
) -> ProductivityView:
    granularity = granularity if granularity in GRANULARITIES else "WEEKLY"
    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    area_name = next((a.name for a in areas if a.id == area_id), None)
    if area_name is None:
        area_id = None

    scopes = list(
        s.scalars(select(Scope).order_by(Scope.facility_area_id, Scope.sequence_order))
    )
    area_by_scope = {scope.id: scope.facility_area_id for scope in scopes}
    scopes_by_area: dict[int, list[Scope]] = {}
    for scope in scopes:
        scopes_by_area.setdefault(scope.facility_area_id, []).append(scope)
    items = list(s.scalars(select(ScopeWorkItem)))
    if area_id is not None:
        items = [item for item in items if area_by_scope.get(item.scope_id) == area_id]
    item_ids = {item.id for item in items}
    item_type = {item.id: item.work_item_type_id for item in items}
    item_scope = {item.id: item.scope_id for item in items}
    initial = sum(item.installed_weight_percentage for item in items)
    target = sum(item.weight_percentage for item in items)
    cap = max(target, initial)

    teams = {team.id: team for team in s.scalars(select(Team))}
    types = sorted(
        (
            TypeColumn(id=t.id, name=t.name, uom=t.default_uom)
            for t in s.scalars(select(WorkItemType))
        ),
        key=lambda t: t.name.lower(),
    )

    agg: dict[str, _Agg] = {}
    team_days: dict[int, set[date]] = {}
    horizon: set[date] = set()
    for bucket in s.scalars(
        select(DailyPlanBucket).order_by(DailyPlanBucket.plan_date)
    ):
        if bucket.scope_work_item_id not in item_ids:
            continue
        horizon.add(bucket.plan_date)
        team_days.setdefault(bucket.team_id, set()).add(bucket.plan_date)
        row = agg.setdefault(_period_key(bucket.plan_date, granularity), _Agg())
        row.weight += bucket.planned_weight_percentage
        type_id = item_type.get(bucket.scope_work_item_id)
        if type_id is not None:
            row.qty[type_id] = row.qty.get(type_id, 0) + bucket.planned_qty
        row.dates.add(bucket.plan_date)
        row.teams.add(bucket.team_id)
        row.day_teams.setdefault(bucket.plan_date, set()).add(bucket.team_id)
        scope_id = item_scope.get(bucket.scope_work_item_id)
        if scope_id is not None:
            row.scopes.add(scope_id)

    cumulative = initial
    max_peak = 0
    drafts: list[PeriodRow] = []
    for key in sorted(agg):
        row = agg[key]
        cumulative = min(cap, cumulative + row.weight)
        daily = {
            day: sum(teams[tid].headcount for tid in team_ids if tid in teams)
            for day, team_ids in row.day_teams.items()
        }
        peak = max(daily.values(), default=0)
        peak_date = min(
            (day for day, value in daily.items() if value == peak), default=None
        )
        peak_days = sum(1 for value in daily.values() if value == peak and peak > 0)
        peak_teams: list[TeamPeak] = []
        if peak_date is not None:
            peak_teams = sorted(
                (
                    TeamPeak(name=teams[tid].name, headcount=teams[tid].headcount)
                    for tid in row.day_teams[peak_date]
                    if tid in teams
                ),
                key=lambda team: team.name.lower(),
            )
        max_peak = max(max_peak, peak)
        label, short = _period_label(key, granularity)
        drafts.append(
            PeriodRow(
                key=key,
                label=label,
                short=short,
                peak=peak,
                peak_date=peak_date,
                peak_days=peak_days,
                active_days=len(row.dates),
                team_count=len(row.teams),
                added_pct=round(row.weight / PERCENT_SCALE, 2),
                cumulative_pct=round(cumulative / PERCENT_SCALE, 2),
                areas=[
                    AreaScopes(
                        id=area.id,
                        name=area.name,
                        scopes=[
                            ScopeOption(
                                id=scope.id,
                                name=scope.name,
                                sequence_order=scope.sequence_order,
                            )
                            for scope in scopes_by_area.get(area.id, ())
                            if scope.id in row.scopes
                        ],
                    )
                    for area in areas
                    if any(
                        scope.id in row.scopes
                        for scope in scopes_by_area.get(area.id, ())
                    )
                ],
                peak_teams=peak_teams,
                qty_by_type=dict(row.qty),
                height_pct=0.0,
            )
        )

    step = max(1, math.ceil(max_peak / 4))
    axis_max = step * 4
    periods = [
        replace(
            row,
            height_pct=round(row.peak / axis_max * 100, 1) if axis_max else 0.0,
            is_peak=max_peak > 0 and row.peak == max_peak,
        )
        for row in drafts
    ]
    keys = {row.key for row in periods}
    selected_key = period if period in keys else None
    if selected_key is None and periods:
        selected_key = next(row.key for row in periods if row.peak == max_peak)
    periods = [replace(row, is_selected=row.key == selected_key) for row in periods]
    selected = next((row for row in periods if row.is_selected), None)

    peak_rows = [row for row in periods if row.peak == max_peak and max_peak > 0]
    peak_sub = "Belum ada tim terjadwal"
    if peak_rows:
        peak_sub = f"orang, {peak_rows[0].label}"
        if len(peak_rows) > 1:
            peak_sub += " dan periode lain"
    team_total = len(set().union(*(row.teams for row in agg.values()))) if agg else 0

    # Tim yang ditugaskan tetapi belum terjadwal tetap dihitung agar utilisasi jujur.
    assigned = (
        set(
            s.scalars(
                select(WorkItemTeamAssignment.team_id).where(
                    WorkItemTeamAssignment.scope_work_item_id.in_(item_ids)
                )
            )
        )
        if item_ids
        else set()
    )
    horizon_days = len(horizon)
    team_load = sorted(
        (
            TeamLoad(
                name=teams[tid].name,
                headcount=teams[tid].headcount,
                days=len(team_days.get(tid, ())),
                share_pct=round(len(team_days.get(tid, ())) / horizon_days * 100, 1)
                if horizon_days
                else 0.0,
            )
            for tid in assigned | set(team_days)
            if tid in teams
        ),
        key=lambda team: (-team.days, team.name.lower()),
    )
    capacity = len(team_load) * horizon_days
    used = sum(team.days for team in team_load)
    utilization = used / capacity * 100 if capacity else None

    stats = [
        Stat(
            label="Puncak personel",
            value=str(max_peak),
            sub=peak_sub,
        ),
        Stat(
            label="Utilisasi tim",
            value=f"{round(utilization)}%" if utilization is not None else "–",
            sub=(
                f"{used} dari {capacity} hari kerja tim"
                if capacity
                else "Belum ada tim terjadwal"
            ),
        ),
        Stat(
            label="Tim terjadwal",
            value=str(team_total),
            sub="tim unik pada filter ini",
        ),
        Stat(
            label="Bobot terlingkup",
            value=f"{pct(target)}%",
            sub=f"dari 100% proyek · {len(periods)} periode",
        ),
    ]

    return ProductivityView(
        granularity=granularity,
        area_id=area_id,
        area_name=area_name,
        areas=[AreaOption(id=area.id, name=area.name) for area in areas],
        types=types,
        periods=periods,
        selected=selected,
        team_load=team_load,
        horizon_days=horizon_days,
        stats=stats,
        axis=[axis_max, step * 3, step * 2, step, 0],
        peak=max_peak,
        period_count=len(periods),
        has_areas=bool(areas),
        has_data=bool(periods),
    )
