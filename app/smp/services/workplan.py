"""Model baca Rencana Kerja (F07): alur tim, Gantt estafet, idle, overlap.

Hanya membaca tabel hasil ``daily_plan_buckets``, ``scope_work_items``, dan
``work_item_team_assignments``; tidak menghitung ulang jadwal (TRD FR12).
Effort/MH tidak pernah ditampilkan (FR16).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    FacilityArea,
    ProjectCalendarException,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.calendar import is_working_day
from smp.services.planning import format_scaled

VIEWS = ("FLOW", "GANTT")
_MONTHS_SHORT = (
    "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
    "Jul", "Agu", "Sep", "Okt", "Nov", "Des",
)


@dataclass(frozen=True)
class AreaOption:
    id: int
    name: str


@dataclass(frozen=True)
class TeamOption:
    id: int
    name: str


@dataclass(frozen=True)
class Stat:
    label: str
    value: str
    unit: str
    sub: str


@dataclass(frozen=True)
class Task:
    id: int
    scope_name: str
    scope_code: str
    type_id: int
    type_name: str
    area_id: int
    area_name: str
    uom: str
    start: date
    end: date
    duration: int
    remaining: int
    capacity: int
    team_ids: tuple[int, ...]
    team_names: str
    chained: bool
    cross: bool


@dataclass(frozen=True)
class Gap:
    days: int
    range_label: str
    between: str


@dataclass(frozen=True)
class Step:
    gap: Gap | None
    tasks: list[Task]


@dataclass(frozen=True)
class Lane:
    team_id: int
    team_name: str
    headcount: int
    primary_type_id: int | None
    count: int
    steps: list[Step]


@dataclass(frozen=True)
class IdleRow:
    team_name: str
    between: str
    range_label: str
    days: int


@dataclass(frozen=True)
class OverlapRow:
    team_name: str
    a_text: str
    b_text: str


@dataclass(frozen=True)
class AssignmentRow:
    item_id: int
    team_name: str
    headcount: int
    cross: bool
    scope_name: str
    type_name: str
    uom: str
    period: str
    duration: int
    target: str


@dataclass(frozen=True)
class WorkPlanView:
    view: str
    areas: list[AreaOption]
    area_id: int | None
    area_name: str | None
    teams: list[TeamOption]
    team_id: int | None
    stats: list[Stat]
    lanes: list[Lane]
    idle: list[IdleRow]
    overlaps: list[OverlapRow]
    rows: list[AssignmentRow]
    has_data: bool
    chart_data: dict[str, object] = field(default_factory=dict)


def _fmt_day(day: date) -> str:
    return f"{day.day} {_MONTHS_SHORT[day.month - 1]} {day.year}"


def _fmt_short(day: date) -> str:
    return f"{day.day} {_MONTHS_SHORT[day.month - 1]}"


def _range(start: date, end: date) -> str:
    if start == end:
        return _fmt_day(start)
    if start.year == end.year:
        return f"{_fmt_short(start)} – {_fmt_day(end)}"
    return f"{_fmt_day(start)} – {_fmt_day(end)}"


def _months(start: date, end: date) -> int:
    return max(1, (end.year - start.year) * 12 + end.month - start.month + 1)


def _exceptions(s: Session) -> dict[date, str]:
    return {
        row.calendar_date: row.day_type
        for row in s.scalars(select(ProjectCalendarException))
    }


def _tasks(
    s: Session, area_id: int | None
) -> tuple[list[Task], list[AreaOption], dict[int, Team], int | None]:
    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    if area_id is not None and not any(a.id == area_id for a in areas):
        area_id = None
    scopes = {scope.id: scope for scope in s.scalars(select(Scope))}
    types = {t.id: t for t in s.scalars(select(WorkItemType))}
    teams = {t.id: t for t in s.scalars(select(Team))}
    assigned: dict[int, list[int]] = {}
    for row in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        assigned.setdefault(row.scope_work_item_id, []).append(row.team_id)
    dates = {
        item_id: (start, end)
        for item_id, start, end in s.execute(
            select(
                DailyPlanBucket.scope_work_item_id,
                func.min(DailyPlanBucket.plan_date),
                func.max(DailyPlanBucket.plan_date),
            ).group_by(DailyPlanBucket.scope_work_item_id)
        ).all()
    }

    tasks: list[Task] = []
    for item in s.scalars(select(ScopeWorkItem)):
        if item.remaining_qty <= 0:
            continue
        span = dates.get(item.id)
        if span is None:
            continue
        scope = scopes.get(item.scope_id)
        if scope is None:
            continue
        if area_id is not None and scope.facility_area_id != area_id:
            continue
        team_ids = tuple(tid for tid in assigned.get(item.id, []) if tid in teams)
        if not team_ids:
            continue
        wtype = types.get(item.work_item_type_id)
        start, end = span
        capacity = len(team_ids) * item.daily_plan_per_team
        chained = (
            not item.is_start_date_overridden and start > item.planned_start_date
        )
        teams_here = [teams[tid] for tid in team_ids]
        tasks.append(
            Task(
                id=item.id,
                scope_name=scope.name,
                scope_code=scope.code,
                type_id=item.work_item_type_id,
                type_name=wtype.name if wtype else "?",
                area_id=scope.facility_area_id,
                area_name=next(
                    (a.name for a in areas if a.id == scope.facility_area_id), "?"
                ),
                uom=wtype.default_uom if wtype else "",
                start=start,
                end=end,
                duration=item.duration_workdays,
                remaining=item.remaining_qty,
                capacity=capacity,
                team_ids=team_ids,
                team_names="+".join(t.name for t in teams_here),
                chained=chained,
                cross=any(
                    t.primary_work_item_type_id != item.work_item_type_id
                    for t in teams_here
                ),
            )
        )
    tasks.sort(key=lambda t: (t.start, t.end))
    return (
        tasks,
        [AreaOption(id=a.id, name=a.name) for a in areas],
        teams,
        area_id,
    )


def _idle_gaps(
    tasks: list[Task], teams: dict[int, Team], exceptions: dict[date, str]
) -> list[tuple[IdleRow, int, int, int, int]]:
    """Celah hari kerja per tim; juga membawa id tugas sebelum/sesudahnya."""
    by_team: dict[int, list[Task]] = {}
    for task in tasks:
        for team_id in task.team_ids:
            by_team.setdefault(team_id, []).append(task)

    rows: list[tuple[IdleRow, int, int, int, int]] = []
    for team_id, team in teams.items():
        if team.status != "ACTIVE" or team_id not in by_team:
            continue
        ordered = sorted(
            by_team[team_id], key=lambda t: (t.start, -t.end.toordinal())
        )
        if len(ordered) < 2:
            continue
        prior = ordered[0]
        latest_end = ordered[0].end
        for nxt in ordered[1:]:
            cursor = latest_end + timedelta(days=1)
            days = 0
            first: date | None = None
            last: date | None = None
            while cursor < nxt.start:
                if is_working_day(cursor, exceptions):
                    days += 1
                    first = first or cursor
                    last = cursor
                cursor += timedelta(days=1)
            if days and first and last:
                rows.append(
                    (
                        IdleRow(
                            team_name=f"{team.name} ({team.headcount} orang)",
                            between=(
                                f"{prior.scope_name} ({prior.type_name}) → "
                                f"{nxt.scope_name} ({nxt.type_name})"
                            ),
                            range_label=f"{_fmt_short(first)} – {_fmt_short(last)}",
                            days=days,
                        ),
                        team_id,
                        prior.id,
                        nxt.id,
                        days,
                    )
                )
            if nxt.end > latest_end:
                latest_end = nxt.end
                prior = nxt
    return rows


def _overlaps(tasks: list[Task], teams: dict[int, Team]) -> list[OverlapRow]:
    rows: list[OverlapRow] = []
    by_team: dict[int, list[Task]] = {}
    for task in tasks:
        for team_id in task.team_ids:
            by_team.setdefault(team_id, []).append(task)
    for team_id, team_tasks in by_team.items():
        team = teams.get(team_id)
        if team is None:
            continue
        ordered = sorted(team_tasks, key=lambda t: (t.start, t.end))
        for index, first in enumerate(ordered):
            for second in ordered[index + 1 :]:
                if first.start <= second.end and second.start <= first.end:
                    rows.append(
                        OverlapRow(
                            team_name=team.name,
                            a_text=(
                                f"{first.scope_name} ({first.type_name}, "
                                f"{_fmt_short(first.start)}–{_fmt_short(first.end)})"
                            ),
                            b_text=(
                                f"{second.scope_name} ({second.type_name}, "
                                f"{_fmt_short(second.start)}–{_fmt_short(second.end)})"
                            ),
                        )
                    )
    return rows


def _lanes(
    tasks: list[Task],
    teams: dict[int, Team],
    gaps: list[tuple[IdleRow, int, int, int, int]],
) -> list[Lane]:
    visible = {task.id for task in tasks}
    gap_by_task: dict[tuple[int, int], Gap] = {}
    for row, team_id, prior_id, next_id, days in gaps:
        if prior_id in visible and next_id in visible:
            gap_by_task[(team_id, next_id)] = Gap(
                days=days, range_label=row.range_label, between=row.between
            )

    by_team: dict[int, list[Task]] = {}
    for task in tasks:
        for team_id in task.team_ids:
            by_team.setdefault(team_id, []).append(task)

    lanes: list[Lane] = []
    for team_id, team in teams.items():
        team_tasks = by_team.get(team_id)
        if not team_tasks:
            continue
        ordered = sorted(team_tasks, key=lambda t: (t.start, -t.end.toordinal()))
        steps: list[Step] = []
        active_end: date | None = None
        for task in ordered:
            if active_end is None or task.start > active_end:
                steps.append(
                    Step(gap=gap_by_task.get((team_id, task.id)), tasks=[])
                )
                active_end = task.end
            elif task.end > active_end:
                active_end = task.end
            steps[-1].tasks.append(task)
        lanes.append(
            Lane(
                team_id=team_id,
                team_name=team.name,
                headcount=team.headcount,
                primary_type_id=team.primary_work_item_type_id,
                count=len(ordered),
                steps=steps,
            )
        )
    return lanes


def _chart_data(
    tasks: list[Task],
    teams: dict[int, Team],
    exceptions: dict[date, str],
) -> dict[str, object]:
    if not tasks:
        return {}
    first = min(task.start for task in tasks) - timedelta(days=7)
    last = max(task.end for task in tasks) + timedelta(days=7)
    off: list[str] = []
    cursor = first
    while cursor <= last:
        if not is_working_day(cursor, exceptions):
            off.append(cursor.isoformat())
        cursor += timedelta(days=1)

    def per_team(task: Task) -> list[dict[str, object]]:
        return [
            {
                "name": teams[tid].name,
                "headcount": teams[tid].headcount,
                "cross": teams[tid].primary_work_item_type_id != task.type_id,
            }
            for tid in task.team_ids
            if tid in teams
        ]

    return {
        "items": [
            {
                "id": task.id,
                "scope": task.scope_name,
                "scopeCode": task.scope_code,
                "type": task.type_name,
                "area": task.area_name,
                "start": task.start.isoformat(),
                "end": task.end.isoformat(),
                "startLabel": _fmt_day(task.start),
                "endLabel": _fmt_day(task.end),
                "duration": task.duration,
                "remaining": format_scaled(task.remaining),
                "capacity": format_scaled(task.capacity),
                "uom": task.uom,
                "teamNames": task.team_names,
                "teams": per_team(task),
                "chained": task.chained,
                "cross": task.cross,
            }
            for task in tasks
        ],
        "off": off,
        "today": date.today().isoformat(),
    }


def workplan_view(
    s: Session,
    *,
    area_id: int | None = None,
    team_id: int | None = None,
    view: str = "FLOW",
) -> WorkPlanView:
    view = view if view in VIEWS else "FLOW"
    tasks, areas, teams, area_id = _tasks(s, area_id)
    area_name = next((a.name for a in areas if a.id == area_id), None)

    exceptions = _exceptions(s)
    team_options = sorted(
        (
            TeamOption(id=tid, name=teams[tid].name)
            for tid in {tid for task in tasks for tid in task.team_ids}
            if tid in teams
        ),
        key=lambda t: t.id,
    )
    if team_id not in {t.id for t in team_options}:
        team_id = None

    gaps = _idle_gaps(tasks, teams, exceptions)
    idle = [row for row, *_ in gaps]
    overlaps = _overlaps(tasks, teams)
    lanes = _lanes(tasks, teams, gaps)
    if team_id is not None:
        lanes = [lane for lane in lanes if lane.team_id == team_id]

    rows: list[AssignmentRow] = []
    for task in tasks:
        for tid in task.team_ids:
            team = teams.get(tid)
            if team is None:
                continue
            rows.append(
                AssignmentRow(
                    item_id=task.id,
                    team_name=team.name,
                    headcount=team.headcount,
                    cross=team.primary_work_item_type_id != task.type_id,
                    scope_name=task.scope_name,
                    type_name=task.type_name,
                    uom=task.uom,
                    period=f"{_fmt_short(task.start)} – {_fmt_day(task.end)}",
                    duration=task.duration,
                    target=format_scaled(task.remaining // len(task.team_ids)),
                )
            )

    team_count = len({tid for task in tasks for tid in task.team_ids})
    active_teams = sum(1 for team in teams.values() if team.status == "ACTIVE")
    cross_count = sum(1 for task in tasks if task.cross)
    total_idle = sum(row.days for row in idle)
    if tasks:
        start = min(task.start for task in tasks)
        end = max(task.end for task in tasks)
        span = f"{_months(start, end)} bln"
        span_sub = f"Mulai {_fmt_day(start)}"
    else:
        span = "—"
        span_sub = "Belum ada penugasan"
    stats = [
        Stat(
            label="Tim Terlibat",
            value=str(team_count),
            unit="tim",
            sub=f"dari {active_teams} tim aktif terdaftar",
        ),
        Stat(
            label="Penugasan Aktif",
            value=str(len(tasks)),
            unit="item",
            sub=f"{cross_count} lintas spesialisasi",
        ),
        Stat(label="Rentang Rencana", value=span, unit="", sub=span_sub),
        Stat(
            label="Total Celah Idle",
            value=str(total_idle),
            unit="hari kerja",
            sub=f"{len(idle)} celah terdeteksi" if idle else "Jadwal tanpa celah",
        ),
    ]

    chart_tasks = tasks
    if view == "GANTT" and team_id is not None:
        chart_tasks = [t for t in tasks if team_id in t.team_ids]
    chart_data = _chart_data(chart_tasks, teams, exceptions)

    return WorkPlanView(
        view=view,
        areas=areas,
        area_id=area_id,
        area_name=area_name,
        teams=team_options,
        team_id=team_id,
        stats=stats,
        lanes=lanes,
        idle=idle,
        overlaps=overlaps,
        rows=rows,
        has_data=bool(tasks),
        chart_data=chart_data,
    )