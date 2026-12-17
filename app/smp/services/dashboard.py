"""Model baca Dashboard (F07): ringkasan baseline dari tabel hasil.

Hanya membaca kolom hasil ``scope_work_items`` dan ``daily_plan_buckets``;
tidak menghitung ulang (TRD FR12). Semua bobot disimpan sebagai persen x 10^6,
sehingga tampilan membagi dengan :data:`PERCENT_SCALE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    FacilityArea,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemType,
)
from smp.services.engine import PERCENT_SCALE


@dataclass(frozen=True)
class ScopeSummary:
    id: int
    code: str
    name: str


@dataclass(frozen=True)
class AreaSummary:
    id: int
    name: str
    scope_count: int
    item_count: int
    weight_pct: float
    installed_pct: float
    progress_pct: float
    end: date | None
    scopes: list[ScopeSummary]


@dataclass(frozen=True)
class TeamSummary:
    name: str
    headcount: int
    primary_type_name: str
    status: str


@dataclass(frozen=True)
class DashboardView:
    locked: bool
    total_weight_pct: float
    installed_pct: float
    remaining_pct: float
    item_count: int
    area_count: int
    scope_count: int
    start: date | None
    end: date | None
    duration_days: int
    workdays: int
    weeks: int
    months: int
    active_team_count: int
    active_people: int
    areas: list[AreaSummary]
    teams: list[TeamSummary]


def _period(start: date | None, end: date | None) -> tuple[int, int, int]:
    """(hari kalender, minggu, bulan) rentang rencana, inklusif."""
    if start is None or end is None:
        return 0, 0, 0
    start_week = start - timedelta(days=start.weekday())
    end_week = end - timedelta(days=end.weekday())
    weeks = (end_week - start_week).days // 7 + 1
    months = (end.year - start.year) * 12 + end.month - start.month + 1
    return (end - start).days + 1, weeks, months


def dashboard_view(s: Session) -> DashboardView:
    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    scopes = list(s.scalars(select(Scope).order_by(Scope.sequence_order, Scope.id)))
    items = list(s.scalars(select(ScopeWorkItem)))
    types = {t.id: t.name for t in s.scalars(select(WorkItemType))}
    teams = sorted(s.scalars(select(Team)), key=lambda t: t.name.lower())
    locked = bool(
        s.scalar(
            select(ProjectSettings.is_baseline_locked).where(
                ProjectSettings.id == 1
            )
        )
    )
    first_days = dict(
        s.execute(
            select(
                DailyPlanBucket.scope_work_item_id,
                func.min(DailyPlanBucket.plan_date),
            ).group_by(DailyPlanBucket.scope_work_item_id)
        ).all()
    )

    scope_area: dict[int, int] = {}
    scope_start: dict[int, date] = {}
    for item in items:
        item_start = item.estimated_start_date or item.planned_start_date
        if item_start is None:
            continue
        current = scope_start.get(item.scope_id)
        if current is None or item_start < current:
            scope_start[item.scope_id] = item_start
    scopes_by_area: dict[int, list[ScopeSummary]] = {}
    for scope in scopes:
        scope_area[scope.id] = scope.facility_area_id
        scopes_by_area.setdefault(scope.facility_area_id, []).append(
            ScopeSummary(id=scope.id, code=scope.code, name=scope.name)
        )
    for rows in scopes_by_area.values():
        # Urutan cakupan mengikuti tanggal mulai hasil jadwal.
        rows.sort(key=lambda row: (scope_start.get(row.id, date.max), row.code))

    totals: dict[int, dict[str, float]] = {
        area.id: {"weight": 0.0, "installed": 0.0, "items": 0.0} for area in areas
    }
    area_end: dict[int, date] = {}
    project_end: date | None = None
    starts: list[date] = []
    total_weight = installed = planned = 0.0
    for item in items:
        area_id = scope_area.get(item.scope_id)
        weight = item.weight_percentage / PERCENT_SCALE
        installed_weight = item.installed_weight_percentage / PERCENT_SCALE
        total_weight += weight
        installed += installed_weight
        planned += item.planned_weight_percentage / PERCENT_SCALE
        if area_id in totals:
            totals[area_id]["weight"] += weight
            totals[area_id]["installed"] += installed_weight
            totals[area_id]["items"] += 1
        if item.remaining_qty > 0:
            first = first_days.get(item.id)
            if first is not None:
                starts.append(first)
            if item.estimated_end_date is not None:
                project_end = (
                    item.estimated_end_date
                    if project_end is None
                    else max(project_end, item.estimated_end_date)
                )
                if area_id in totals:
                    current = area_end.get(area_id)
                    area_end[area_id] = (
                        item.estimated_end_date
                        if current is None
                        else max(current, item.estimated_end_date)
                    )

    active_teams = [team for team in teams if team.status == "ACTIVE"]
    start = min(starts) if starts else None
    duration_days, weeks, months = _period(start, project_end)
    # Hari kerja = tanggal yang benar-benar punya bucket, sama dengan Rencana Progress.
    workdays = int(
        s.scalar(select(func.count(func.distinct(DailyPlanBucket.plan_date)))) or 0
    )
    return DashboardView(
        locked=locked,
        total_weight_pct=round(total_weight, 2),
        installed_pct=round(installed, 2),
        remaining_pct=round(planned, 2),
        item_count=len(items),
        area_count=len(areas),
        scope_count=len(scopes),
        start=start,
        end=project_end,
        duration_days=duration_days,
        workdays=workdays,
        weeks=weeks,
        months=months,
        active_team_count=len(active_teams),
        active_people=sum(team.headcount for team in active_teams),
        areas=[
            AreaSummary(
                id=area.id,
                name=area.name,
                scope_count=len(scopes_by_area.get(area.id, [])),
                item_count=int(totals[area.id]["items"]),
                weight_pct=round(totals[area.id]["weight"], 2),
                installed_pct=round(totals[area.id]["installed"], 2),
                progress_pct=round(
                    totals[area.id]["installed"] / totals[area.id]["weight"] * 100, 2
                )
                if totals[area.id]["weight"]
                else 0.0,
                end=area_end.get(area.id),
                scopes=scopes_by_area.get(area.id, []),
            )
            for area in areas
        ],
        teams=[
            TeamSummary(
                name=team.name,
                headcount=team.headcount,
                primary_type_name=types.get(team.primary_work_item_type_id or 0, ""),
                status=team.status,
            )
            for team in teams
        ],
    )
