"""Timeline (Gantt per item), baseline jadwal, dan ketergantungan item.

P1: tampilan garis waktu per item dari hasil mesin (``estimated_start_date`` /
``estimated_end_date``), snapshot baseline, dan deviasi hari kerja.
P3: CRUD ketergantungan eksplisit (FS/SS/FF/SF + lag) yang dipakai mesin.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from smp.models import (
    FacilityArea,
    ItemDependency,
    ProjectCalendarException,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import EngineError, recalculate, working_days_between
from smp.services.planning import (
    PlanningLockedError,
    PlanningValidationError,
    is_locked,
)

DEP_TYPES = ("FS", "SS", "FF", "SF")
DEP_LABELS = {
    "FS": "Finish → Start",
    "SS": "Start → Start",
    "FF": "Finish → Finish",
    "SF": "Start → Finish",
}


@dataclass(frozen=True)
class AreaOption:
    id: int
    name: str


@dataclass(frozen=True)
class TimelineRow:
    id: int
    title: str
    team_names: list[str]
    start: date | None
    end: date | None
    baseline_start: date | None
    baseline_end: date | None
    variance: int | None
    duration: int
    weight_pct: float
    remaining: int
    uom: str
    critical: bool
    float_days: int | None
    status: str


@dataclass(frozen=True)
class TimelineGroup:
    scope_id: int
    title: str
    code: str
    rows: list[TimelineRow]
    start: date | None
    end: date | None
    weight_pct: float


@dataclass(frozen=True)
class Stat:
    label: str
    value: str
    sub: str = ""
    compact: bool = False


@dataclass(frozen=True)
class DependencyRow:
    id: int
    predecessor: str
    successor: str
    dep_type: str
    dep_label: str
    lag_days: int


@dataclass(frozen=True)
class ItemOption:
    id: int
    label: str


@dataclass
class TimelineView:
    areas: list[AreaOption]
    area_id: int | None
    groups: list[TimelineGroup]
    chart: dict[str, object]
    stats: list[Stat]
    baseline_saved_at: datetime | None
    dependencies: list[DependencyRow] = field(default_factory=list)
    item_options: list[ItemOption] = field(default_factory=list)
    area_options_for_deps: list[AreaOption] = field(default_factory=list)


def _area_options(s: Session) -> list[AreaOption]:
    return [
        AreaOption(id=area.id, name=area.name)
        for area in s.scalars(select(FacilityArea).order_by(FacilityArea.id))
    ]


def _date_bounds(
    groups: list[TimelineGroup], today: date
) -> tuple[date, date]:
    dates: list[date] = [today]
    for group in groups:
        for row in group.rows:
            for value in (
                row.start,
                row.end,
                row.baseline_start,
                row.baseline_end,
            ):
                if value is not None:
                    dates.append(value)
    first = min(dates)
    last = max(dates)
    first = first.replace(day=1)
    if last.month == 12:
        last = date(last.year + 1, 1, 1)
    else:
        last = date(last.year, last.month + 1, 1)
    return first, last


def _status(row_item: ScopeWorkItem) -> str:
    if row_item.remaining_qty <= 0:
        return "done"
    if row_item.estimated_end_date is None:
        return "blocked"
    return "planned"


def timeline_view(
    s: Session, *, area_id: int | None, today: date | None = None
) -> TimelineView:
    today = today or date.today()
    areas = _area_options(s)
    selected = area_id if area_id and any(a.id == area_id for a in areas) else None

    types = {row.id: row for row in s.scalars(select(WorkItemType))}
    teams = {row.id: row for row in s.scalars(select(Team))}
    scopes = {
        row.id: row
        for row in s.scalars(select(Scope).order_by(Scope.sequence_order, Scope.id))
    }
    assignments: dict[int, list[int]] = {}
    for assignment in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        assignments.setdefault(assignment.scope_work_item_id, []).append(
            assignment.team_id
        )

    exceptions = {
        row.calendar_date: row.day_type
        for row in s.scalars(select(ProjectCalendarException))
    }

    settings = s.get(ProjectSettings, 1)
    baseline_saved_at = settings.baseline_saved_at if settings else None

    items_by_scope: dict[int, list[ScopeWorkItem]] = {}
    for item in s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)):
        scope = scopes.get(item.scope_id)
        if scope is None:
            continue
        if selected is not None and scope.facility_area_id != selected:
            continue
        items_by_scope.setdefault(scope.id, []).append(item)

    groups: list[TimelineGroup] = []
    total_items = 0
    critical_count = 0
    for scope in sorted(
        (scopes[sid] for sid in items_by_scope),
        key=lambda row: (row.facility_area_id, row.id),
    ):
        rows: list[TimelineRow] = []
        weight = 0.0
        start_min: date | None = None
        end_max: date | None = None
        for item in items_by_scope[scope.id]:
            wtype = types.get(item.work_item_type_id)
            team_names = [
                teams[tid].name for tid in assignments.get(item.id, []) if tid in teams
            ]
            variance: int | None = None
            if item.baseline_end_date and item.estimated_end_date:
                variance = working_days_between(
                    item.baseline_end_date, item.estimated_end_date, exceptions
                )
            row = TimelineRow(
                id=item.id,
                title=wtype.name if wtype else "?",
                team_names=team_names,
                start=item.estimated_start_date,
                end=item.estimated_end_date,
                baseline_start=item.baseline_start_date,
                baseline_end=item.baseline_end_date,
                variance=variance,
                duration=item.duration_workdays,
                weight_pct=round(item.weight_percentage / 1_000_000, 2),
                remaining=item.remaining_qty,
                uom=wtype.default_uom if wtype else "",
                critical=bool(item.is_critical),
                float_days=item.total_float_days,
                status=_status(item),
            )
            rows.append(row)
            weight += row.weight_pct
            total_items += 1
            critical_count += 1 if row.critical else 0
            if row.start is not None:
                start_min = row.start if start_min is None else min(start_min, row.start)
            if row.end is not None:
                end_max = row.end if end_max is None else max(end_max, row.end)
        groups.append(
            TimelineGroup(
                scope_id=scope.id,
                title=scope.name,
                code=scope.code,
                rows=rows,
                start=start_min,
                end=end_max,
                weight_pct=round(weight, 2),
            )
        )

    # Grup timeline mengikuti tanggal mulai hasil jadwal (bukan nomor urut).
    groups.sort(key=lambda group: (group.start or date.max, group.code))
    chart_start, chart_end = _date_bounds(groups, today)
    chart: dict[str, object] = {
        "start": chart_start.isoformat(),
        "end": chart_end.isoformat(),
        "today": today.isoformat(),
        "groups": [
            {
                "id": group.scope_id,
                "title": group.title,
                "code": group.code,
                "weight": group.weight_pct,
                "start": group.start.isoformat() if group.start else None,
                "end": group.end.isoformat() if group.end else None,
                "rows": [
                    {
                        "id": row.id,
                        "title": row.title,
                        "teams": row.team_names,
                        "start": row.start.isoformat() if row.start else None,
                        "end": row.end.isoformat() if row.end else None,
                        "baselineStart": (
                            row.baseline_start.isoformat() if row.baseline_start else None
                        ),
                        "baselineEnd": (
                            row.baseline_end.isoformat() if row.baseline_end else None
                        ),
                        "variance": row.variance,
                        "duration": row.duration,
                        "weight": row.weight_pct,
                        "uom": row.uom,
                        "remaining": round(row.remaining / 1000, 3),
                        "critical": row.critical,
                        "float": row.float_days,
                        "status": row.status,
                    }
                    for row in group.rows
                ],
            }
            for group in groups
        ],
    }

    stats = [
        Stat("Item terjadwal", str(total_items), f"{len(groups)} cakupan"),
        Stat("Jalur kritis", str(critical_count), "item float 0 (manual)"),
        Stat(
            "Baseline",
            baseline_saved_at.strftime("%d-%m-%Y") if baseline_saved_at else "Belum",
            "snapshot jadwal",
        ),
        Stat(
            "Rentang",
            (
                f"{chart_start.strftime('%d %b %y')} – {chart_end.strftime('%d %b %y')}"
            ),
            "per bulan",
            compact=True,
        ),
    ]

    dependencies, options, dep_areas = _dependency_rows(s, selected)

    return TimelineView(
        areas=areas,
        area_id=selected,
        groups=groups,
        chart=chart,
        stats=stats,
        baseline_saved_at=baseline_saved_at,
        dependencies=dependencies,
        item_options=options,
        area_options_for_deps=dep_areas,
    )


def _item_label(item: ScopeWorkItem, scope: Scope, wtype: WorkItemType | None) -> str:
    return f"{scope.name} · {wtype.name if wtype else '?'}"


def _dependency_rows(
    s: Session, area_id: int | None
) -> tuple[list[DependencyRow], list[ItemOption], list[AreaOption]]:
    scopes = {row.id: row for row in s.scalars(select(Scope))}
    types = {row.id: row for row in s.scalars(select(WorkItemType))}
    items = {
        row.id: row for row in s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id))
    }
    options: list[ItemOption] = []
    for item in items.values():
        scope = scopes.get(item.scope_id)
        if scope is None:
            continue
        if area_id is not None and scope.facility_area_id != area_id:
            continue
        options.append(
            ItemOption(
                id=item.id,
                label=_item_label(item, scope, types.get(item.work_item_type_id)),
            )
        )
    rows: list[DependencyRow] = []
    for dep in s.scalars(select(ItemDependency).order_by(ItemDependency.id)):
        pred = items.get(dep.predecessor_id)
        succ = items.get(dep.successor_id)
        if pred is None or succ is None:
            continue
        pred_scope = scopes.get(pred.scope_id)
        succ_scope = scopes.get(succ.scope_id)
        if pred_scope is None or succ_scope is None:
            continue
        if area_id is not None and pred_scope.facility_area_id != area_id:
            continue
        rows.append(
            DependencyRow(
                id=dep.id,
                predecessor=_item_label(pred, pred_scope, types.get(pred.work_item_type_id)),
                successor=_item_label(succ, succ_scope, types.get(succ.work_item_type_id)),
                dep_type=dep.dep_type,
                dep_label=DEP_LABELS.get(dep.dep_type, dep.dep_type),
                lag_days=dep.lag_days,
            )
        )
    return rows, options, _area_options(s)


def save_baseline(s: Session) -> int:
    """Snapshot tanggal mulai/selesai saat ini sebagai baseline (P1)."""
    if is_locked(s):
        raise PlanningLockedError
    saved = 0
    for item in s.scalars(select(ScopeWorkItem)):
        if item.estimated_start_date is None and item.estimated_end_date is None:
            continue
        item.baseline_start_date = item.estimated_start_date or item.estimated_end_date
        # A partial plan can have buckets and a start without a forecast finish.
        item.baseline_end_date = item.estimated_end_date
        saved += 1
    settings = s.get(ProjectSettings, 1)
    if settings is not None:
        settings.baseline_saved_at = datetime.now(UTC)
    s.commit()
    return saved


def clear_baseline(s: Session) -> None:
    if is_locked(s):
        raise PlanningLockedError
    for item in s.scalars(select(ScopeWorkItem)):
        item.baseline_start_date = None
        item.baseline_end_date = None
    settings = s.get(ProjectSettings, 1)
    if settings is not None:
        settings.baseline_saved_at = None
    s.commit()


def save_dependency(
    s: Session,
    *,
    predecessor_id: int,
    successor_id: int,
    dep_type: str,
    lag_days: int,
) -> None:
    """Tambah ketergantungan lalu hitung ulang jadwal; tolak siklus."""
    if is_locked(s):
        raise PlanningLockedError
    pred = s.get(ScopeWorkItem, predecessor_id)
    succ = s.get(ScopeWorkItem, successor_id)
    errors: dict[str, str] = {}
    if pred is None or succ is None:
        errors["predecessor"] = "Pilih item pendahulu dan penerus yang valid."
    if predecessor_id == successor_id:
        errors["predecessor"] = "Item tidak dapat bergantung pada dirinya sendiri."
    dep_type = dep_type.upper()
    if dep_type not in DEP_TYPES:
        errors["type"] = "Tipe ketergantungan tidak dikenal."
    if lag_days < 0 or lag_days > 3650:
        errors["lag"] = "Lag harus antara 0 dan 3650 hari."
    if pred is not None and succ is not None:
        pred_scope = s.get(Scope, pred.scope_id)
        succ_scope = s.get(Scope, succ.scope_id)
        if (
            pred_scope is not None
            and succ_scope is not None
            and pred_scope.facility_area_id != succ_scope.facility_area_id
        ):
            errors["successor"] = "Ketergantungan hanya dalam satu area fasilitas."
        duplicate = s.scalar(
            select(ItemDependency).where(
                ItemDependency.predecessor_id == predecessor_id,
                ItemDependency.successor_id == successor_id,
            )
        )
        if duplicate is not None:
            errors["successor"] = "Ketergantungan ini sudah ada."
    if errors:
        raise PlanningValidationError(errors)

    s.add(
        ItemDependency(
            predecessor_id=predecessor_id,
            successor_id=successor_id,
            dep_type=dep_type,
            lag_days=lag_days,
        )
    )
    s.flush()
    try:
        recalculate(s)
    except EngineError as exc:
        s.rollback()
        raise PlanningValidationError({"successor": str(exc)}) from exc
    s.commit()


def delete_dependency(s: Session, dep_id: int) -> None:
    if is_locked(s):
        raise PlanningLockedError
    dep = s.get(ItemDependency, dep_id)
    if dep is None:
        raise LookupError("ketergantungan tidak ditemukan")
    s.delete(dep)
    s.flush()
    recalculate(s)
    s.commit()


__all__ = [
    "DEP_LABELS",
    "DEP_TYPES",
    "AreaOption",
    "DependencyRow",
    "ItemOption",
    "Stat",
    "TimelineGroup",
    "TimelineRow",
    "TimelineView",
    "clear_baseline",
    "delete_dependency",
    "save_baseline",
    "save_dependency",
    "timeline_view",
]
