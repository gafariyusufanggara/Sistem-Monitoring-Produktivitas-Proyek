"""Model baca Rencana Area (F07): hierarki Area, cakupan, dan estafetnya.

Hanya membaca tabel hasil ``scope_work_items`` dan ``daily_plan_buckets``;
tidak menghitung ulang jadwal (TRD FR12). Effort/MH tidak pernah ditampilkan
(FR16).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date

from sqlalchemy import func, select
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
from smp.services.planning import _assignments, _bucket_dates, format_scaled, pct

_MONTHS_SHORT = (
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
)
# Warna tetap per urutan area agar tidak berubah saat filter diganti.
_PALETTE = (
    ("#4F46E5", "#EEF2FF"),
    ("#0F766E", "#ECFDF5"),
    ("#B45309", "#FFFBEB"),
    ("#BE123C", "#FFF1F2"),
    ("#7C3AED", "#F5F3FF"),
    ("#0E7490", "#ECFEFF"),
)


@dataclass(frozen=True)
class AreaOption:
    id: int
    name: str


@dataclass(frozen=True)
class Stat:
    label: str
    value: str
    unit: str
    sub: str


@dataclass(frozen=True)
class ScopePlan:
    id: int
    code: str
    name: str
    sequence: int
    item_count: int
    weight_pct: float
    start: date | None
    end: date | None
    team_count: int
    workdays: int


@dataclass(frozen=True)
class AreaPlan:
    id: int
    code: str
    name: str
    scope_count: int
    item_count: int
    weight_x1e6: int
    weight_pct: float
    share_pct: float
    start: date | None
    end: date | None
    team_count: int
    color: str
    tint: str
    scopes: list[ScopePlan]


@dataclass(frozen=True)
class AreaPlanView:
    options: list[AreaOption]
    areas: list[AreaPlan]
    area_id: int | None
    area_name: str | None
    stats: list[Stat]
    scope_total: int
    item_total: int
    team_total: int
    has_areas: bool
    has_scopes: bool
    scope_data: list[dict[str, object]] = field(default_factory=list)


def _fmt_day(day: date) -> str:
    return f"{day.day} {_MONTHS_SHORT[day.month - 1]} {day.year}"


def area_plan_view(s: Session, *, area_id: int | None = None) -> AreaPlanView:
    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    if area_id not in {area.id for area in areas}:
        area_id = None

    scopes_by_area: dict[int, list[Scope]] = {}
    for scope in s.scalars(select(Scope).order_by(Scope.sequence_order, Scope.id)):
        scopes_by_area.setdefault(scope.facility_area_id, []).append(scope)

    items_by_scope: dict[int, list[ScopeWorkItem]] = {}
    for item in s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)):
        items_by_scope.setdefault(item.scope_id, []).append(item)

    bucket_dates = _bucket_dates(s)
    bucket = DailyPlanBucket
    workdays_by_scope = dict(
        s.execute(
            select(ScopeWorkItem.scope_id, func.count(func.distinct(bucket.plan_date)))
            .join(bucket, bucket.scope_work_item_id == ScopeWorkItem.id)
            .where(bucket.planned_qty > 0)
            .group_by(ScopeWorkItem.scope_id)
        ).all()
    )
    assigned = _assignments(s)
    teams = {team.id: team for team in s.scalars(select(Team))}
    types = {work_type.id: work_type for work_type in s.scalars(select(WorkItemType))}

    def item_span(item: ScopeWorkItem) -> tuple[date | None, date | None]:
        if item.remaining_qty == 0:
            return (
                item.planned_start_date,
                item.estimated_end_date or item.planned_start_date,
            )
        return bucket_dates.get(item.id, (None, None))

    drafts: list[tuple[AreaPlan, set[int]]] = []
    scope_data: list[dict[str, object]] = []
    for area_index, area in enumerate(areas):
        color, tint = _PALETTE[area_index % len(_PALETTE)]
        scope_plans: list[ScopePlan] = []
        area_weight = 0
        area_items = 0
        area_teams: set[int] = set()
        starts: list[date] = []
        ends: list[date] = []
        data_start = len(scope_data)
        for scope in scopes_by_area.get(area.id, []):
            items = items_by_scope.get(scope.id, [])
            weight = sum(item.weight_percentage for item in items)
            scope_team_ids = {
                tid
                for item in items
                for tid, _rate in assigned.get(item.id, [])
                if tid in teams
            }
            spans = [item_span(item) for item in items]
            scope_starts = [start for start, _ in spans if start is not None]
            scope_ends = [end for _, end in spans if end is not None]
            start = min(scope_starts) if scope_starts else None
            end = max(scope_ends) if scope_ends else None
            workdays = workdays_by_scope.get(scope.id, 0)
            scope_plans.append(
                ScopePlan(
                    id=scope.id,
                    code=scope.code,
                    name=scope.name,
                    sequence=scope.sequence_order,
                    item_count=len(items),
                    weight_pct=round(weight / PERCENT_SCALE, 2),
                    start=start,
                    end=end,
                    team_count=len(scope_team_ids),
                    workdays=workdays,
                )
            )
            scope_data.append(
                {
                    "id": scope.id,
                    "areaId": area.id,
                    "area": area.name,
                    "code": scope.code,
                    "name": scope.name,
                    "workdays": workdays,
                    "weight": pct(weight),
                    "period": f"{_fmt_day(start)} – {_fmt_day(end)}" if start and end else "-",
                    "items": [
                        {
                            "type": (
                                types[item.work_item_type_id].name
                                if item.work_item_type_id in types
                                else "-"
                            ),
                            "uom": (
                                types[item.work_item_type_id].default_uom
                                if item.work_item_type_id in types
                                else ""
                            ),
                            "target": format_scaled(item.qty_target),
                            "installed": format_scaled(item.installed_to_date),
                            "remaining": format_scaled(item.remaining_qty),
                            "teams": [
                                teams[tid].name
                                for tid, _rate in assigned.get(item.id, [])
                                if tid in teams
                            ],
                        }
                        for item in items
                    ],
                }
            )
            area_weight += weight
            area_items += len(items)
            area_teams |= scope_team_ids
            starts.extend(scope_starts)
            ends.extend(scope_ends)
        # Urutan cakupan mengikuti tanggal mulai hasil jadwal.
        paired = sorted(
            zip(scope_plans, scope_data[data_start:]),
            key=lambda pair: (pair[0].start or date.max, pair[0].code),
        )
        scope_plans = [plan for plan, _ in paired]
        scope_data[data_start:] = [row for _, row in paired]
        drafts.append(
            (
                AreaPlan(
                    id=area.id,
                    code=area.code,
                    name=area.name,
                    scope_count=len(scope_plans),
                    item_count=area_items,
                    weight_x1e6=area_weight,
                    weight_pct=round(area_weight / PERCENT_SCALE, 2),
                    share_pct=0.0,
                    start=min(starts) if starts else None,
                    end=max(ends) if ends else None,
                    team_count=len(area_teams),
                    color=color,
                    tint=tint,
                    scopes=scope_plans,
                ),
                area_teams,
            )
        )

    kept = [draft for draft in drafts if area_id is None or draft[0].id == area_id]
    total_weight = sum(plan.weight_x1e6 for plan, _ in kept)
    plans = [
        replace(
            plan,
            share_pct=(
                max(2.0, round(plan.weight_x1e6 / total_weight * 100, 1))
                if total_weight
                else 0.0
            ),
        )
        for plan, _ in kept
    ]
    team_total = len(set().union(*(teams for _, teams in kept))) if kept else 0
    scope_total = sum(plan.scope_count for plan in plans)
    item_total = sum(plan.item_count for plan in plans)
    end = max((plan.end for plan in plans if plan.end), default=None)

    stats = [
        Stat(
            label="Area fasilitas",
            value=str(len(plans)),
            unit="area",
            sub=(
                "seluruh area dalam cakupan"
                if area_id is None
                else "area sesuai filter"
            ),
        ),
        Stat(
            label="Cakupan kerja",
            value=str(scope_total),
            unit="cakupan",
            sub=f"{item_total} item pekerjaan",
        ),
        Stat(
            label="Bobot",
            value=pct(total_weight),
            unit="%",
            sub="akumulasi bobot item pada filter ini",
        ),
        Stat(
            label="Tim terlibat",
            value=str(team_total),
            unit="tim",
            sub=f"target selesai {_fmt_day(end)}" if end else "belum ada jadwal",
        ),
    ]

    return AreaPlanView(
        options=[AreaOption(id=area.id, name=area.name) for area in areas],
        areas=plans,
        area_id=area_id,
        area_name=next((area.name for area in areas if area.id == area_id), None),
        stats=stats,
        scope_total=scope_total,
        item_total=item_total,
        team_total=team_total,
        has_areas=bool(areas),
        has_scopes=bool(scope_total),
        scope_data=[
            entry
            for entry in scope_data
            if area_id is None or entry["areaId"] == area_id
        ],
    )