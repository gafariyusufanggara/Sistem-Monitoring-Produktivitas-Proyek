"""Layanan Area, Cakupan, dan Item Pekerjaan (F06).

Menyediakan CRUD Area -> Cakupan (nomor urut rapat 1..n) -> Item (alokasi tim
aktif, tanggal mulai + override), pratinjau item memakai mesin F05, dan lock
global. Setiap mutasi memanggil :func:`smp.services.engine.recalculate` lalu
commit dalam satu transaksi (FR9).

Kuantitas disimpan sebagai bilangan bulat berskala 10^-3. Batas masukan
menggunakan ``Decimal`` agar "12.5" menjadi 12_500 tanpa galat float.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from itertools import combinations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    DailyProgress,
    FacilityArea,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import (
    EngineError,
    compute_metrics,
    preview_schedule,
    recalculate,
)

SCALE = 1000
AREA_CODE_PATTERN = re.compile(r"^AREA-(\d+)$")
SCOPE_CODE_PATTERN = re.compile(r"^SC-(\d+)$")


class PlanningLockedError(Exception):
    pass


class PlanningValidationError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("validasi perencanaan gagal")
        self.errors = errors


# ---------------------------------------------------------------------------
# Baris tampilan (dibaca dari tabel hasil, tanpa hitung ulang; FR12)
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class ItemRow:
    id: int
    type_id: int
    type_name: str
    type_code: str
    uom: str
    qty_target: int
    installed: int
    actual: int
    remaining: int
    daily_plan: int
    team_ids: list[int]
    team_names: list[str]
    team_overrides: dict[int, int]
    team_windows: dict[int, tuple[date | None, date | None]]
    rate_note: str
    capacity: int
    duration: int
    weight_pct: float
    start: date | None
    end: date | None
    planned_start: date | None
    has_error: bool


@dataclass(frozen=True)
class ScopeRow:
    id: int
    code: str
    name: str
    items: list[ItemRow]
    weight_pct: float
    start: date | None
    end: date | None
    item_count: int


@dataclass(frozen=True)
class TeamConflict:
    """Satu tim terjadwal di dua item pada hari yang sama (tumpang tindih)."""

    team_id: int
    team_name: str
    item_a: str
    item_b: str
    item_a_id: int
    item_b_id: int
    start: date
    end: date
    days: int
    dates: tuple[date, ...]


@dataclass(frozen=True)
class AreaRow:
    id: int
    code: str
    name: str
    description: str
    scope_count: int
    item_count: int
    weight_pct: float
    start: date | None
    end: date | None


@dataclass(frozen=True)
class PlanningView:
    areas: list[AreaRow]
    selected_area: AreaRow | None
    scopes: list[ScopeRow]
    types: list[WorkItemType]
    active_teams: list[Team]
    conflicts: list[TeamConflict]
    default_start: date | None


# ---------------------------------------------------------------------------
# Utilitas
# ---------------------------------------------------------------------------
def is_locked(s: Session) -> bool:
    value = s.scalar(
        select(ProjectSettings.is_baseline_locked).where(ProjectSettings.id == 1)
    )
    return bool(value)


def _require_unlocked(s: Session) -> None:
    if is_locked(s):
        raise PlanningLockedError


def _clean(value: str) -> str:
    return " ".join((value or "").split())


def to_scaled(value: str) -> int | None:
    """Ubah string desimal menjadi bilangan bulat skala 10^-3."""
    text = (value or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        dec = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -3:
        # lebih dari 3 angka desimal -> bulatkan ke 3 desimal
        dec = dec.quantize(Decimal("0.001"))
    return int((dec * SCALE).to_integral_value())


def format_scaled(value: int) -> str:
    """Tampilkan bilangan skala 10^-3 sebagai desimal ringkas (id-ID)."""
    whole, frac = divmod(abs(value), SCALE)
    sign = "-" if value < 0 else ""
    if frac == 0:
        return f"{sign}{whole:,}".replace(",", ".")
    frac_text = f"{frac:03d}".rstrip("0")
    return f"{sign}{whole:,}".replace(",", ".") + "," + frac_text


def pct(value_x1e6: int) -> str:
    return f"{value_x1e6 / 1_000_000:.2f}".replace(".", ",")


def next_area_code(s: Session) -> str:
    highest = 0
    for code in s.scalars(select(FacilityArea.code)):
        match = AREA_CODE_PATTERN.match(code or "")
        if match:
            highest = max(highest, int(match.group(1)))
    return f"AREA-{highest + 1:02d}"


def next_scope_code(s: Session) -> str:
    highest = 0
    for code in s.scalars(select(Scope.code)):
        match = SCOPE_CODE_PATTERN.match(code or "")
        if match:
            highest = max(highest, int(match.group(1)))
    return f"SC-{highest + 1:02d}"


# ---------------------------------------------------------------------------
# Baca tampilan
# ---------------------------------------------------------------------------
def _bucket_dates(s: Session) -> dict[int, tuple[date, date]]:
    rows = s.execute(
        select(
            DailyPlanBucket.scope_work_item_id,
            func.min(DailyPlanBucket.plan_date),
            func.max(DailyPlanBucket.plan_date),
        ).group_by(DailyPlanBucket.scope_work_item_id)
    ).all()
    return {item_id: (start, end) for item_id, start, end in rows}


def _assignments(s: Session) -> dict[int, list[tuple[int, int | None]]]:
    result: dict[int, list[tuple[int, int | None]]] = {}
    for row in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        result.setdefault(row.scope_work_item_id, []).append(
            (row.team_id, row.daily_plan)
        )
    return result


def _actual_sums(s: Session) -> dict[int, int]:
    """Total realisasi harian per item (di luar cut-off ``installed_to_date``)."""
    rows = s.execute(
        select(
            DailyProgress.scope_work_item_id, func.sum(DailyProgress.qty)
        ).group_by(DailyProgress.scope_work_item_id)
    ).all()
    return {item_id: int(total or 0) for item_id, total in rows}


def team_conflicts(s: Session, area_id: int | None = None) -> list[TeamConflict]:
    """Tim yang terjadwal di dua item berbeda pada hari yang sama.

    Bersifat peringatan (tidak memblokir simpan): tanggal di lapangan masih bisa
    berubah, jadi konflik ditampilkan agar Admin bisa menyesuaikan alokasi.
    """
    stmt = (
        select(
            DailyPlanBucket.team_id,
            DailyPlanBucket.plan_date,
            DailyPlanBucket.scope_work_item_id,
            Team.name,
            Scope.name,
            WorkItemType.name,
        )
        .join(Team, Team.id == DailyPlanBucket.team_id)
        .join(ScopeWorkItem, ScopeWorkItem.id == DailyPlanBucket.scope_work_item_id)
        .join(Scope, Scope.id == ScopeWorkItem.scope_id)
        .join(WorkItemType, WorkItemType.id == ScopeWorkItem.work_item_type_id)
        .where(DailyPlanBucket.planned_qty > 0)
    )
    if area_id is not None:
        stmt = stmt.where(Scope.facility_area_id == area_id)

    team_names: dict[int, str] = {}
    by_day: dict[tuple[int, date], dict[int, str]] = {}
    for team_id, day, item_id, team_name, scope_name, type_name in s.execute(stmt):
        team_names[team_id] = team_name
        by_day.setdefault((team_id, day), {}).setdefault(
            item_id, f"{scope_name} ({type_name})"
        )
    return _group_team_conflicts(team_names, by_day)


def _group_team_conflicts(
    team_names: dict[int, str],
    by_day: dict[tuple[int, date], dict[int, str]],
    draft_id: int | None = None,
) -> list[TeamConflict]:
    found: dict[tuple[int, int, int], tuple[set[date], str, str, str]] = {}
    for (team_id, day), items in by_day.items():
        if len(items) < 2:
            continue
        ids = sorted(items)
        if draft_id is None:
            pairs = combinations(ids, 2)
        else:
            pairs = ((min(draft_id, other), max(draft_id, other)) for other in ids if other != draft_id)
        for item_a, item_b in pairs:
            key = (team_id, item_a, item_b)
            if key not in found:
                found[key] = (set(), team_names.get(team_id, "?"), items[item_a], items[item_b])
            found[key][0].add(day)

    rows = [
        TeamConflict(
            team_id=team_id,
            team_name=team_name,
            item_a=label_a,
            item_b=label_b,
            item_a_id=item_a,
            item_b_id=item_b,
            start=min(days),
            end=max(days),
            days=len(days),
            dates=tuple(sorted(days)),
        )
        for (team_id, item_a, item_b), (days, team_name, label_a, label_b) in found.items()
    ]
    rows.sort(key=lambda row: (row.start, row.team_name, row.item_a))
    return rows


def planning_view(
    s: Session, selected_area_id: int | None
) -> PlanningView:
    types = {t.id: t for t in s.scalars(select(WorkItemType))}
    teams = {t.id: t for t in s.scalars(select(Team))}
    bucket_dates = _bucket_dates(s)
    assigned = _assignments(s)
    windows: dict[int, dict[int, tuple[date | None, date | None]]] = {}
    for assignment in s.scalars(select(WorkItemTeamAssignment)):
        if assignment.planned_start_date or assignment.planned_end_date:
            windows.setdefault(assignment.scope_work_item_id, {})[assignment.team_id] = (
                assignment.planned_start_date, assignment.planned_end_date,
            )
    actual_sums = _actual_sums(s)

    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    scopes_by_area: dict[int, list[Scope]] = {}
    for scope in s.scalars(select(Scope).order_by(Scope.sequence_order, Scope.id)):
        scopes_by_area.setdefault(scope.facility_area_id, []).append(scope)

    items_by_scope: dict[int, list[ScopeWorkItem]] = {}
    for item in s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)):
        items_by_scope.setdefault(item.scope_id, []).append(item)

    def build_item(item: ScopeWorkItem) -> ItemRow:
        wtype = types.get(item.work_item_type_id)
        pairs = assigned.get(item.id, [])
        team_ids = [tid for tid, _ in pairs]
        active_pairs = [
            (tid, rate)
            for tid, rate in pairs
            if tid in teams and teams[tid].status == "ACTIVE"
        ]
        active_ids = [tid for tid, _ in active_pairs]
        rates = [
            rate if rate is not None else item.daily_plan_per_team
            for _, rate in active_pairs
        ]
        names = [
            teams[tid].name for tid in team_ids if tid in teams
        ]
        has_error = item.remaining_qty > 0 and item.estimated_end_date is None
        start, _ = bucket_dates.get(item.id, (None, None))
        end = item.estimated_end_date
        if item.remaining_qty == 0:
            # Completed items have no buckets; the engine stores their effective day as the end.
            start = end = item.estimated_end_date
        uom = wtype.default_uom if wtype else ""
        unit = f" {uom}" if uom else ""
        if not rates:
            rate_note = "-"
        elif min(rates) != max(rates):
            rate_note = (
                f"{format_scaled(min(rates))}–{format_scaled(max(rates))}{unit}/tim"
            )
        else:
            rate_note = f"{format_scaled(rates[0])}{unit}/tim"
        return ItemRow(
            id=item.id,
            type_id=item.work_item_type_id,
            type_name=wtype.name if wtype else "Jenis item tidak tersedia",
            type_code=wtype.code if wtype else "",
            uom=uom,
            qty_target=item.qty_target,
            installed=item.installed_to_date,
            actual=actual_sums.get(item.id, 0),
            remaining=item.remaining_qty,
            daily_plan=item.daily_plan_per_team,
            team_ids=active_ids,
            team_names=names,
            team_overrides={
                tid: rate for tid, rate in active_pairs if rate is not None
            },
            team_windows=windows.get(item.id, {}),
            rate_note=rate_note,
            capacity=sum(rates),
            duration=item.duration_workdays,
            weight_pct=round(item.weight_percentage / 1_000_000, 2),
            start=start,
            end=end,
            planned_start=item.planned_start_date,
            has_error=has_error,
        )

    area_rows: list[AreaRow] = []
    scope_rows_by_area: dict[int, list[ScopeRow]] = {}
    for area in areas:
        area_scopes: list[ScopeRow] = []
        area_start: date | None = None
        area_end: date | None = None
        area_item_count = 0
        area_weight = 0.0
        for scope in scopes_by_area.get(area.id, []):
            item_rows = [build_item(it) for it in items_by_scope.get(scope.id, [])]
            scope_weight = 0.0
            scope_start: date | None = None
            scope_end: date | None = None
            for item_row in item_rows:
                scope_weight += round(item_row.weight_pct, 2)
                if item_row.start is not None:
                    scope_start = item_row.start if scope_start is None else min(scope_start, item_row.start)
                if item_row.end is not None:
                    scope_end = item_row.end if scope_end is None else max(scope_end, item_row.end)
            area_item_count += len(item_rows)
            area_weight += scope_weight
            if scope_start is not None:
                area_start = scope_start if area_start is None else min(area_start, scope_start)
            if scope_end is not None:
                area_end = scope_end if area_end is None else max(area_end, scope_end)
            area_scopes.append(
                ScopeRow(
                    id=scope.id,
                    code=scope.code,
                    name=scope.name,
                    items=item_rows,
                    weight_pct=round(scope_weight, 2),
                    start=scope_start,
                    end=scope_end,
                    item_count=len(item_rows),
                )
            )
        # Cakupan diurutkan menurut tanggal mulai hasil jadwal, bukan nomor urut
        # manual. Cakupan tanpa item/tanggal diletakkan paling akhir.
        area_scopes.sort(key=lambda row: (row.start or date.max, row.code))
        scope_rows_by_area[area.id] = area_scopes
        area_rows.append(
            AreaRow(
                id=area.id,
                code=area.code,
                name=area.name,
                description=area.description or "",
                scope_count=len(area_scopes),
                item_count=area_item_count,
                weight_pct=round(area_weight, 2),
                start=area_start,
                end=area_end,
            )
        )

    selected: AreaRow | None = None
    for area_row in area_rows:
        if area_row.id == selected_area_id:
            selected = area_row
    if selected is None and area_rows:
        selected = area_rows[0]

    active_teams = [t for t in teams.values() if t.status == "ACTIVE"]
    settings = s.get(ProjectSettings, 1)
    return PlanningView(
        areas=area_rows,
        selected_area=selected,
        scopes=scope_rows_by_area.get(selected.id, []) if selected else [],
        types=sorted(types.values(), key=lambda t: t.name.lower()),
        active_teams=sorted(active_teams, key=lambda t: t.name.lower()),
        conflicts=team_conflicts(s, selected.id if selected else None),
        default_start=settings.default_start_date if settings else None,
    )


# ---------------------------------------------------------------------------
# Area
# ---------------------------------------------------------------------------
def save_area(
    s: Session, *, area_id: int | None, name: str, description: str
) -> int:
    _require_unlocked(s)
    name = _clean(name)
    description = _clean(description)
    errors: dict[str, str] = {}
    if not name:
        errors["name"] = "Nama area wajib diisi."
    elif len(name) > 120:
        errors["name"] = "Nama area maksimal 120 karakter."
    if errors:
        raise PlanningValidationError(errors)
    area = s.get(FacilityArea, area_id) if area_id else None
    if area is None:
        area = FacilityArea(code=next_area_code(s))
        s.add(area)
    area.name = name
    area.description = description or None
    s.commit()
    return area.id


def delete_area(s: Session, area_id: int) -> None:
    _require_unlocked(s)
    area = s.get(FacilityArea, area_id)
    if area is None:
        raise LookupError("area tidak ditemukan")
    s.delete(area)
    s.flush()
    recalculate(s)
    s.commit()


# ---------------------------------------------------------------------------
# Cakupan
# ---------------------------------------------------------------------------
def _next_scope_order(s: Session, area_id: int) -> int:
    """Nomor internal untuk memenuhi unique (area, sequence); bukan urutan UI."""
    current = s.scalar(
        select(func.max(Scope.sequence_order)).where(
            Scope.facility_area_id == area_id
        )
    )
    return int(current or 0) + 1


def save_scope(
    s: Session,
    *,
    scope_id: int | None,
    area_id: int,
    name: str,
) -> int:
    _require_unlocked(s)
    area = s.get(FacilityArea, area_id)
    if area is None:
        raise LookupError("area tidak ditemukan")
    name = _clean(name)
    errors: dict[str, str] = {}
    if not name:
        errors["name"] = "Nama cakupan wajib diisi."
    elif len(name) > 120:
        errors["name"] = "Nama cakupan maksimal 120 karakter."
    if errors:
        raise PlanningValidationError(errors)

    scope = s.get(Scope, scope_id) if scope_id else None
    if scope is None:
        scope = Scope(
            facility_area_id=area_id,
            code=next_scope_code(s),
            name=name,
            sequence_order=_next_scope_order(s, area_id),
        )
        s.add(scope)
    else:
        scope.name = name
    recalculate(s)
    s.commit()
    return scope.id


def delete_scope(s: Session, scope_id: int) -> None:
    _require_unlocked(s)
    scope = s.get(Scope, scope_id)
    if scope is None:
        raise LookupError("cakupan tidak ditemukan")
    s.delete(scope)
    s.flush()
    recalculate(s)
    s.commit()


# ---------------------------------------------------------------------------
# Item
# ---------------------------------------------------------------------------
def _parse_team_windows(
    team_ids: list[int], raw_windows: dict[int, tuple[str | None, str | None]] | None,
    item_start: date | None,
    saved_windows: dict[int, tuple[str, str]],
) -> tuple[dict[int, tuple[date | None, date | None]], dict[str, str]]:
    windows: dict[int, tuple[date | None, date | None]] = {}
    errors: dict[str, str] = {}
    for tid in team_ids:
        raw_start, raw_end = (raw_windows or {}).get(tid, (None, None))
        saved_start, saved_end = saved_windows.get(tid, ("", ""))
        raw_start = saved_start if raw_start is None else raw_start
        raw_end = saved_end if raw_end is None else raw_end
        start = end = None
        if raw_start:
            try:
                start = date.fromisoformat(raw_start)
            except ValueError:
                errors[f"team_start_{tid}"] = "Tanggal mulai penugasan tidak valid."
        if raw_end:
            try:
                end = date.fromisoformat(raw_end)
            except ValueError:
                errors[f"team_end_{tid}"] = "Tanggal akhir penugasan tidak valid."
        if end and any(floor and floor > end for floor in (start, item_start)):
            errors[f"team_end_{tid}"] = "Akhir penugasan tidak boleh sebelum tanggal mulai."
        if start or end:
            windows[tid] = (start, end)
    return windows, errors


def _team_schedule_start(
    team_ids: list[int],
    windows: dict[int, tuple[date | None, date | None]],
    errors: dict[str, str],
    fallback: date | None,
) -> date | None:
    starts = []
    for tid in team_ids:
        start, _ = windows.get(tid, (None, None))
        if start is None:
            errors.setdefault(f"team_start_{tid}", "Isi tanggal mulai tim.")
        else:
            starts.append(start)
    return min(starts, default=fallback)


def _saved_team_windows(s: Session, item_id: int | None) -> dict[int, tuple[str, str]]:
    if item_id is None:
        return {}
    return {
        row.team_id: (
            row.planned_start_date.isoformat() if row.planned_start_date else "",
            row.planned_end_date.isoformat() if row.planned_end_date else "",
        )
        for row in s.scalars(select(WorkItemTeamAssignment).where(
            WorkItemTeamAssignment.scope_work_item_id == item_id
        ))
    }


def save_item(
    s: Session,
    *,
    item_id: int | None,
    scope_id: int,
    type_id: int,
    qty_target: str,
    installed_to_date: str,
    daily_plan_per_team: str,
    team_ids: list[int],
    planned_start_date: str,
    team_daily_plans: dict[int, str] | None = None,
    team_windows: dict[int, tuple[str | None, str | None]] | None = None,
    schedule_by_team: bool = False,
) -> int:
    _require_unlocked(s)
    scope = s.get(Scope, scope_id)
    if scope is None:
        raise LookupError("cakupan tidak ditemukan")
    wtype = s.get(WorkItemType, type_id)
    errors: dict[str, str] = {}
    if wtype is None:
        errors["type"] = "Pilih jenis pekerjaan."

    qty = to_scaled(qty_target)
    installed = to_scaled(installed_to_date) or 0
    daily = to_scaled(daily_plan_per_team)
    fallback = daily if daily is not None and daily > 0 else None
    existing_item = s.get(ScopeWorkItem, item_id) if item_id else None
    if item_id is not None and (existing_item is None or existing_item.scope_id != scope_id):
        raise LookupError("item tidak ditemukan")
    actual = 0
    if existing_item is not None:
        actual = int(
            s.scalar(
                select(func.sum(DailyProgress.qty)).where(
                    DailyProgress.scope_work_item_id == existing_item.id
                )
            )
            or 0
        )
    if qty is None or qty <= 0:
        errors["qty"] = "Target volume harus lebih dari 0."
    if installed < 0 or (qty is not None and installed + actual > qty):
        errors["installed"] = (
            "Volume terpasang (cut-off + progres harian) harus antara 0 dan target volume."
        )

    existing = s.scalar(
        select(ScopeWorkItem).where(
            ScopeWorkItem.scope_id == scope_id,
            ScopeWorkItem.work_item_type_id == type_id,
            ScopeWorkItem.id != (item_id or 0),
        )
    )
    if existing is not None:
        errors["type"] = "Jenis pekerjaan ini sudah ada di cakupan ini."

    active_team_ids = [
        tid
        for tid in dict.fromkeys(team_ids)
        if (t := s.get(Team, tid)) is not None and t.status == "ACTIVE"
    ]
    team_rates: dict[int, int] = {}
    for tid in active_team_ids:
        raw = (team_daily_plans or {}).get(tid, "").strip()
        rate = to_scaled(raw) if raw else fallback
        if rate is None or rate <= 0:
            errors["teams"] = "Isi produksi harian untuk setiap tim terpilih."
            break
        team_rates[tid] = rate
    remaining = max(0, (qty or 0) - installed - actual)
    if remaining > 0 and not active_team_ids:
        errors["teams"] = "Pilih minimal satu tim aktif untuk sisa volume."

    manual_start: date | None = None
    if planned_start_date:
        try:
            manual_start = date.fromisoformat(planned_start_date)
        except ValueError:
            errors["start"] = "Tanggal mulai tidak valid."

    settings = s.get(ProjectSettings, 1)
    stored_start: date | None = manual_start or (
        settings.default_start_date if settings else None
    )
    if manual_start is None and existing_item is not None:
        stored_start = existing_item.planned_start_date or stored_start
    windows, window_errors = _parse_team_windows(
        active_team_ids, team_windows, None if schedule_by_team else stored_start,
        _saved_team_windows(s, item_id)
    )
    if schedule_by_team:
        stored_start = _team_schedule_start(active_team_ids, windows, window_errors, stored_start)
    if stored_start is None and not window_errors and "start" not in errors:
        errors["start"] = (
            ("Isi tanggal mulai untuk pekerjaan yang sudah selesai." if remaining == 0
             else "Pilih tim dan isi tanggal mulainya untuk menetapkan jadwal pertama proyek.")
            if schedule_by_team else "Tentukan tanggal mulai item ini."
        )
    errors.update(window_errors)

    if errors:
        raise PlanningValidationError(errors)
    assert stored_start is not None

    item = s.get(ScopeWorkItem, item_id) if item_id else None
    if item is None:
        item = ScopeWorkItem(
            scope_id=scope_id,
            remaining_qty=0,
            duration_full_workdays=0,
            duration_workdays=0,
            effort_mh=0,
            installed_effort_mh=0,
            weight_percentage=0,
            installed_weight_percentage=0,
            planned_weight_percentage=0,
            estimated_end_date=None,
        )
        s.add(item)

    item.work_item_type_id = type_id
    item.qty_target = qty or 0
    item.installed_to_date = installed
    # Kolom lama NOT NULL; UI mengisi rate per tim, nilai ini hanya fallback.
    item.daily_plan_per_team = fallback or next(iter(team_rates.values()), SCALE)
    item.planned_start_date = stored_start
    item.is_start_date_overridden = 0
    s.flush()

    # Ganti alokasi tim.
    for assignment in list(
        s.scalars(
            select(WorkItemTeamAssignment).where(
                WorkItemTeamAssignment.scope_work_item_id == item.id
            )
        )
    ):
        team = s.get(Team, assignment.team_id)
        if team is not None and team.status == "ACTIVE":
            s.delete(assignment)
    s.flush()
    for tid in active_team_ids:
        s.add(
            WorkItemTeamAssignment(
                scope_work_item_id=item.id,
                team_id=tid,
                daily_plan=team_rates.get(tid),
                planned_start_date=windows.get(tid, (None, None))[0],
                planned_end_date=windows.get(tid, (None, None))[1],
            )
        )
    s.flush()

    # Item pertama proyek menetapkan default_start_date.
    if settings is not None and settings.default_start_date is None:
        settings.default_start_date = stored_start

    recalculate(s)
    s.commit()
    return item.id


def delete_item(s: Session, item_id: int) -> None:
    _require_unlocked(s)
    item = s.get(ScopeWorkItem, item_id)
    if item is None:
        raise LookupError("item tidak ditemukan")
    s.delete(item)
    s.flush()
    recalculate(s)
    s.commit()


# ---------------------------------------------------------------------------
# Pratinjau (FR11) — rumus sama dengan mesin
# ---------------------------------------------------------------------------
def preview_item(
    s: Session,
    *,
    item_id: int | None,
    scope_id: int,
    type_id: int,
    qty_target: str,
    installed_to_date: str,
    daily_plan_per_team: str,
    team_ids: list[int],
    planned_start_date: str = "",
    team_daily_plans: dict[int, str] | None = None,
    team_windows: dict[int, tuple[str | None, str | None]] | None = None,
    schedule_by_team: bool = False,
) -> dict[str, object]:
    wtype = s.get(WorkItemType, type_id)
    qty = to_scaled(qty_target) or 0
    installed = to_scaled(installed_to_date) or 0
    daily = to_scaled(daily_plan_per_team) or 0
    active_teams = [
        team
        for tid in sorted(set(team_ids))
        if (team := s.get(Team, tid)) is not None and team.status == "ACTIVE"
    ]
    active_team_ids = [team.id for team in active_teams]
    team_count = len(active_team_ids)
    rates: list[int] = []
    for team in active_teams:
        raw = (team_daily_plans or {}).get(team.id, "").strip()
        rate = to_scaled(raw) if raw else daily
        rates.append(rate or 0)
    masks = [team.work_days or "1111110" for team in active_teams]
    actual = 0
    if item_id:
        actual = int(
            s.scalar(
                select(func.sum(DailyProgress.qty)).where(
                    DailyProgress.scope_work_item_id == item_id
                )
            )
            or 0
        )
    installed_total = installed + actual
    if qty > 0:
        installed_total = min(qty, installed_total)
    estimate_start: date | None = None
    estimate_end: date | None = None
    conflicts: list[dict[str, object]] = []
    conflict_check = "pending"
    scope = s.get(Scope, scope_id)
    edited = s.get(ScopeWorkItem, item_id) if item_id else None
    settings = s.get(ProjectSettings, 1)
    try:
        manual_start = date.fromisoformat(planned_start_date) if planned_start_date else None
    except ValueError:
        manual_start = None
    item_floor = manual_start or (edited.planned_start_date if edited else None) or (
        settings.default_start_date if settings else None
    )
    windows, window_errors = _parse_team_windows(
        active_team_ids, team_windows, None if schedule_by_team else item_floor,
        _saved_team_windows(s, item_id)
    )
    incomplete = False
    if schedule_by_team:
        _team_schedule_start(active_team_ids, windows, window_errors, item_floor)
        # Preview valid assignments without inventing production for unfinished cards.
        ready = [
            (tid, rate, mask)
            for tid, rate, mask in zip(active_team_ids, rates, masks, strict=True)
            if rate > 0 and f"team_start_{tid}" not in window_errors
            and f"team_end_{tid}" not in window_errors
        ]
        incomplete = len(ready) != len(active_team_ids)
        active_team_ids = [tid for tid, _, _ in ready]
        rates = [rate for _, rate, _ in ready]
        masks = [mask for _, _, mask in ready]
        windows = {tid: windows[tid] for tid in active_team_ids}
        if windows:
            item_floor = _team_schedule_start(active_team_ids, windows, {}, item_floor)

    metrics = compute_metrics(
        qty_target=qty,
        installed_to_date=installed_total,
        daily_plans=rates,
        work_days=masks,
    )

    # Effort item lain sudah dihitung ulang pada setiap mutasi jadwal.
    total_other = s.scalar(
        select(func.sum(ScopeWorkItem.effort_mh)).where(ScopeWorkItem.id != (item_id or 0))
    ) or 0
    total = total_other + metrics.effort
    weight = round(metrics.effort / total * 100, 2) if total > 0 else 0.0

    unallocated = 0
    duration = metrics.dur_rem
    holidays: int | None = None
    holiday_dates: list[date] = []
    team_durations: list[dict[str, object]] = []
    if (
        scope is not None and wtype is not None and qty > 0
        and 0 <= installed and installed + actual <= qty
        and (item_id is None or (edited is not None and edited.scope_id == scope_id))
        and all(rate > 0 for rate in rates)
        and (metrics.remaining == 0 or metrics.dur_rem > 0)
        and item_floor is not None and (schedule_by_team or not window_errors)
        and (not planned_start_date or manual_start is not None)
    ):
        try:
            (
                draft_id, estimate_start, estimate_end, buckets, unallocated, holidays, holiday_dates,
            ) = preview_schedule(
                s,
                item_id=item_id,
                area_id=scope.facility_area_id,
                type_id=type_id,
                qty=qty,
                metrics=metrics,
                team_ids=active_team_ids,
                team_rates=rates,
                work_masks=masks,
                manual_start=item_floor,
                team_windows=windows,
            )
        except (ValueError, OverflowError, EngineError):
            conflict_check = "unavailable"
        else:
            if windows:
                duration = len({day for ident, _, day, qty in buckets if ident == draft_id and qty > 0})
            conflict_check = "checked" if estimate_end is not None or (windows and item_floor) else (
                "unavailable" if manual_start is not None else "pending"
            )
            if incomplete:
                conflict_check = "partial"
            labels = dict(s.execute(
                select(ScopeWorkItem.id, Scope.name + " (" + WorkItemType.name + ")")
                .join(Scope, Scope.id == ScopeWorkItem.scope_id)
                .join(WorkItemType, WorkItemType.id == ScopeWorkItem.work_item_type_id)
                .where(Scope.facility_area_id == scope.facility_area_id)
            ).all())
            labels[draft_id] = f"{scope.name} ({wtype.name})"
            by_day: dict[tuple[int, date], dict[int, str]] = {
                (team, day): {draft_id: labels[draft_id]}
                for ident, team, day, _qty in buckets if ident == draft_id
            }
            if not incomplete and len(active_teams) > 1:
                days_by_team: dict[int, set[date]] = {t.id: set() for t in active_teams}
                for ident, team_id, day, qty in buckets:
                    if ident == draft_id and qty > 0:
                        days_by_team[team_id].add(day)
                first_days = days_by_team[active_teams[0].id]
                if any(days != first_days for days in days_by_team.values()):
                    for team in active_teams:
                        window_start, window_end = windows.get(team.id, (None, None))
                        team_durations.append({
                            "team_id": team.id,
                            "team": team.name,
                            "days": len(days_by_team[team.id]),
                            "window_start": window_start.isoformat() if window_start else None,
                            "window_end": window_end.isoformat() if window_end else None,
                        })
            for ident, team, day, _qty in buckets:
                if ident != draft_id and (team, day) in by_day:
                    by_day[(team, day)][ident] = labels[ident]
            conflicts = [
                {
                    "team_id": row.team_id,
                    "team": row.team_name,
                    "item": row.item_b if row.item_a_id == draft_id else row.item_a,
                    "start": row.start.isoformat(),
                    "end": row.end.isoformat(),
                    "days": row.days,
                }
                for row in _group_team_conflicts(
                    {team.id: team.name for team in active_teams}, by_day, draft_id
                )
            ]

    return {
        "qty": qty,
        "installed": installed,
        "remaining": metrics.remaining,
        "capacity": metrics.capacity,
        "duration": duration,
        "calendar_holidays": None if incomplete else holidays,
        "calendar_holiday_dates": [] if incomplete else [day.isoformat() for day in holiday_dates],
        "team_durations": team_durations,
        "unallocated": 0 if incomplete else unallocated,
        "team_window_errors": window_errors,
        "start": estimate_start.isoformat() if estimate_start and not incomplete else None,
        "end": estimate_end.isoformat() if estimate_end and not incomplete else None,
        "weight": weight,
        "uom": wtype.default_uom if wtype else "",
        "team_count": team_count,
        "remaining_text": format_scaled(metrics.remaining),
        "conflicts": conflicts,
        "conflict_check": conflict_check,
    }


__all__ = [
    "AreaRow",
    "ItemRow",
    "PlanningLockedError",
    "PlanningValidationError",
    "ScopeRow",
    "TeamConflict",
    "delete_area",
    "delete_item",
    "delete_scope",
    "format_scaled",
    "is_locked",
    "next_area_code",
    "next_scope_code",
    "pct",
    "planning_view",
    "preview_item",
    "save_area",
    "save_item",
    "save_scope",
    "team_conflicts",
    "to_scaled",
]
