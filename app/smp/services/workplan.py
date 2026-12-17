"""Model baca Rencana Kerja (F07): alur tim, Gantt estafet, idle, overlap.

Hanya membaca tabel hasil ``daily_plan_buckets``, ``scope_work_items``, dan
``work_item_team_assignments``; tidak menghitung ulang jadwal (TRD FR12).
Effort/MH tidak pernah ditampilkan (FR16).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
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
from smp.services.planning import TeamConflict, format_scaled, team_conflicts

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
class Allocation:
    start: date
    end: date
    days: int
    qty: int


@dataclass(frozen=True)
class Shortfall:
    area: str
    scope: str
    item: str
    volume: str
    last_day: date | None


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
    cross: bool
    allocations: dict[int, Allocation]
    unallocated: int
    finish: date | None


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
    team_id: int
    team_name: str
    headcount: int
    cross: bool
    scope_name: str
    type_name: str
    uom: str
    period: str
    duration: int
    volume: str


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
    shortfalls: list[Shortfall]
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
) -> tuple[list[Task], list[AreaOption], dict[int, Team], int | None, list[Shortfall]]:
    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    if area_id is not None and not any(a.id == area_id for a in areas):
        area_id = None
    scopes = {scope.id: scope for scope in s.scalars(select(Scope))}
    types = {t.id: t for t in s.scalars(select(WorkItemType))}
    teams = {t.id: t for t in s.scalars(select(Team))}
    assigned: dict[int, list[tuple[int, int | None]]] = {}
    for row in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        assigned.setdefault(row.scope_work_item_id, []).append(
            (row.team_id, row.daily_plan)
        )
    bucket, item_model = DailyPlanBucket, ScopeWorkItem
    stats = (
        select(
            bucket.scope_work_item_id, bucket.team_id,
            func.min(bucket.plan_date), func.max(bucket.plan_date),
            func.count(bucket.plan_date), func.sum(bucket.planned_qty),
        )
        .join(item_model, item_model.id == bucket.scope_work_item_id)
        .where(bucket.planned_qty > 0, item_model.remaining_qty > 0)
        .group_by(bucket.scope_work_item_id, bucket.team_id)
    )
    items = select(item_model).where(item_model.remaining_qty > 0)
    if area_id is not None:
        in_area = select(Scope.id).where(Scope.facility_area_id == area_id)
        stats = stats.where(item_model.scope_id.in_(in_area))
        items = items.where(item_model.scope_id.in_(in_area))
    by_item: dict[int, dict[int, Allocation]] = {}
    for item_id, tid, start, end, days, qty in s.execute(stats):
        by_item.setdefault(item_id, {})[tid] = Allocation(start, end, days, qty)

    tasks: list[Task] = []
    shortfalls: list[Shortfall] = []
    area_names = {a.id: a.name for a in areas}
    for item in s.scalars(items.order_by(item_model.id)):
        scope = scopes.get(item.scope_id)
        if scope is None:
            continue
        wtype = types.get(item.work_item_type_id)
        type_name = wtype.name if wtype else "?"
        uom = wtype.default_uom if wtype else ""
        name = area_names.get(scope.facility_area_id, "?")
        allocations = by_item.get(item.id, {})
        unallocated = max(0, item.remaining_qty - sum(a.qty for a in allocations.values()))
        if unallocated:
            shortfalls.append(Shortfall(
                name, scope.name, type_name, f"{format_scaled(unallocated)} {uom}".strip(),
                max((a.end for a in allocations.values()), default=None),
            ))
        if not allocations:
            continue
        pairs = [
            (tid, rate)
            for tid, rate in assigned.get(item.id, [])
            if tid in teams and tid in allocations
        ]
        team_ids = tuple(tid for tid, _ in pairs)
        if not team_ids:
            continue
        start = min(a.start for a in allocations.values())
        end = max(a.end for a in allocations.values())
        capacity = sum(
            rate if rate is not None else item.daily_plan_per_team
            for _, rate in pairs
        )
        teams_here = [teams[tid] for tid in team_ids]
        tasks.append(
            Task(
                id=item.id,
                scope_name=scope.name,
                scope_code=scope.code,
                type_id=item.work_item_type_id,
                type_name=type_name,
                area_id=scope.facility_area_id,
                area_name=name,
                uom=uom,
                start=start,
                end=end,
                duration=item.duration_workdays,
                remaining=item.remaining_qty,
                capacity=capacity,
                team_ids=team_ids,
                team_names="+".join(t.name for t in teams_here),
                allocations=allocations,
                unallocated=unallocated,
                finish=item.estimated_end_date if not unallocated else None,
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
        shortfalls,
    )


def _for_team(task: Task, team: Team) -> Task:
    allocation = task.allocations[team.id]
    return replace(
        task, start=allocation.start, end=allocation.end, duration=allocation.days,
        team_names=team.name, cross=team.primary_work_item_type_id != task.type_id,
    )


def _idle_gaps(
    tasks: list[Task], teams: dict[int, Team], exceptions: dict[date, str]
) -> list[tuple[IdleRow, int, int, int, int]]:
    """Celah hari kerja per tim; juga membawa id tugas sebelum/sesudahnya."""
    by_team: dict[int, list[Task]] = {}
    for task in tasks:
        for team_id in task.team_ids:
            by_team.setdefault(team_id, []).append(_for_team(task, teams[team_id]))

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


def _overlaps(conflicts: list[TeamConflict]) -> list[OverlapRow]:
    rows: list[OverlapRow] = []
    for conflict in conflicts:
        period = _range(conflict.start, conflict.end)
        if conflict.days > 1:
            period = f"{conflict.days} hari dalam {period}"
        rows.append(
            OverlapRow(
                team_name=conflict.team_name,
                a_text=conflict.item_a,
                b_text=f"{conflict.item_b} — {period}",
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
            by_team.setdefault(team_id, []).append(_for_team(task, teams[team_id]))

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
    *,
    gantt: bool,
    team_id: int | None,
    conflicts: list[TeamConflict],
) -> dict[str, object]:
    chart_rows = [(task, None) for task in tasks]
    conflict_dates: dict[tuple[int, int], list[str]] = {}
    if gantt:
        by_assignment: dict[tuple[int, int], set[date]] = {}
        for conflict in conflicts:
            for item_id in (conflict.item_a_id, conflict.item_b_id):
                by_assignment.setdefault((item_id, conflict.team_id), set()).update(conflict.dates)
        conflict_dates = {
            key: [day.isoformat() for day in sorted(days)] for key, days in by_assignment.items()
        }
        chart_rows = sorted(
            ((_for_team(task, teams[tid]), tid) for task in tasks for tid in task.team_ids
             if team_id is None or tid == team_id),
            key=lambda row: (row[1], row[0].start, row[0].end, row[0].id),
        )
    if not chart_rows:
        return {}
    first = min(task.start for task, _ in chart_rows) - timedelta(days=7)
    last = max(task.end for task, _ in chart_rows) + timedelta(days=7)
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
                "teamId": tid,
                "period": _range(task.allocations[tid].start, task.allocations[tid].end),
                "days": task.allocations[tid].days,
                "qty": format_scaled(task.allocations[tid].qty),
                "cross": teams[tid].primary_work_item_type_id != task.type_id,
            }
            for tid in task.team_ids
            if tid in teams
        ]

    return {
        "items": [
            {
                "id": task.id,
                **({
                    "teamId": tid,
                    "rowKey": f"{task.id}:{tid}",
                    "allocated": format_scaled(task.allocations[tid].qty),
                    "conflictDates": conflict_dates.get((task.id, tid), []),
                } if tid is not None else {}),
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
                "unallocated": format_scaled(task.unallocated),
                "finishLabel": _fmt_day(task.finish) if task.finish else None,
                "capacity": format_scaled(task.capacity),
                "uom": task.uom,
                "teamNames": task.team_names,
                "teams": per_team(task),
                "cross": task.cross,
            }
            for task, tid in chart_rows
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
    tasks, areas, teams, area_id, shortfalls = _tasks(s, area_id)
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
    conflicts = team_conflicts(s, area_id)
    overlaps = _overlaps(conflicts)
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
                    team_id=tid,
                    team_name=team.name,
                    headcount=team.headcount,
                    cross=team.primary_work_item_type_id != task.type_id,
                    scope_name=task.scope_name,
                    type_name=task.type_name,
                    uom=task.uom,
                    period=_range(task.allocations[tid].start, task.allocations[tid].end),
                    duration=task.allocations[tid].days,
                    volume=format_scaled(task.allocations[tid].qty),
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

    chart_data = _chart_data(
        tasks, teams, exceptions, gantt=view == "GANTT", team_id=team_id, conflicts=conflicts,
    )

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
        shortfalls=shortfalls,
        has_data=bool(tasks),
        chart_data=chart_data,
    )