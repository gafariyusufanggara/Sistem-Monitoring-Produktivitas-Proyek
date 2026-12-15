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

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    FacilityArea,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import compute_metrics, estimate_end_date, recalculate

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
    uom: str
    qty_target: int
    installed: int
    remaining: int
    daily_plan: int
    team_ids: list[int]
    team_names: list[str]
    capacity: int
    duration: int
    weight_pct: float
    start: date | None
    end: date | None
    origin: str  # 'chain' | 'manual' | 'start'
    has_error: bool


@dataclass(frozen=True)
class ScopeRow:
    id: int
    code: str
    name: str
    sequence: int
    items: list[ItemRow]
    weight_pct: float
    start: date | None
    end: date | None
    item_count: int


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


def _assignments(s: Session) -> dict[int, list[int]]:
    result: dict[int, list[int]] = {}
    for row in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        result.setdefault(row.scope_work_item_id, []).append(row.team_id)
    return result


def planning_view(
    s: Session, selected_area_id: int | None
) -> PlanningView:
    types = {t.id: t for t in s.scalars(select(WorkItemType))}
    teams = {t.id: t for t in s.scalars(select(Team))}
    bucket_dates = _bucket_dates(s)
    assigned = _assignments(s)

    areas = list(s.scalars(select(FacilityArea).order_by(FacilityArea.id)))
    scopes_by_area: dict[int, list[Scope]] = {}
    for scope in s.scalars(select(Scope).order_by(Scope.sequence_order, Scope.id)):
        scopes_by_area.setdefault(scope.facility_area_id, []).append(scope)

    items_by_scope: dict[int, list[ScopeWorkItem]] = {}
    for item in s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)):
        items_by_scope.setdefault(item.scope_id, []).append(item)

    def build_item(item: ScopeWorkItem) -> ItemRow:
        wtype = types.get(item.work_item_type_id)
        team_ids = assigned.get(item.id, [])
        active_ids = [tid for tid in team_ids if tid in teams and teams[tid].status == "ACTIVE"]
        names = [
            teams[tid].name for tid in team_ids if tid in teams
        ]
        has_error = item.remaining_qty > 0 and not active_ids
        start, end = bucket_dates.get(item.id, (None, None))
        if item.remaining_qty == 0:
            start = item.planned_start_date
            end = item.estimated_end_date or item.planned_start_date
        if item.is_start_date_overridden:
            origin = "manual"
        elif start is not None and start > item.planned_start_date:
            origin = "chain"
        else:
            origin = "start"
        capacity = len(active_ids) * item.daily_plan_per_team
        return ItemRow(
            id=item.id,
            type_id=item.work_item_type_id,
            type_name=wtype.name if wtype else "?",
            uom=wtype.default_uom if wtype else "",
            qty_target=item.qty_target,
            installed=item.installed_to_date,
            remaining=item.remaining_qty,
            daily_plan=item.daily_plan_per_team,
            team_ids=active_ids,
            team_names=names,
            capacity=capacity,
            duration=item.duration_workdays,
            weight_pct=round(item.weight_percentage / 1_000_000, 2),
            start=start,
            end=end,
            origin=origin,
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
                    sequence=scope.sequence_order,
                    items=item_rows,
                    weight_pct=round(scope_weight, 2),
                    start=scope_start,
                    end=scope_end,
                    item_count=len(item_rows),
                )
            )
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
    return PlanningView(
        areas=area_rows,
        selected_area=selected,
        scopes=scope_rows_by_area.get(selected.id, []) if selected else [],
        types=sorted(types.values(), key=lambda t: t.name.lower()),
        active_teams=sorted(active_teams, key=lambda t: t.name.lower()),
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
def _renumber(s: Session, area_id: int, ordered_ids: list[int]) -> None:
    rows = {
        row.id: row
        for row in s.scalars(select(Scope).where(Scope.facility_area_id == area_id))
    }
    # Geser dulu ke offset besar agar tidak bentrok dengan unique
    # (facility_area_id, sequence_order) saat penomoran ulang.
    for row in rows.values():
        row.sequence_order += 100000
    s.flush()
    for index, scope_id in enumerate(ordered_ids, start=1):
        rows[scope_id].sequence_order = index
    s.flush()


def _ordered_scope_ids(s: Session, area_id: int, exclude: int | None = None) -> list[int]:
    return [
        row.id
        for row in s.scalars(
            select(Scope)
            .where(Scope.facility_area_id == area_id)
            .order_by(Scope.sequence_order, Scope.id)
        )
        if row.id != exclude
    ]


def save_scope(
    s: Session,
    *,
    scope_id: int | None,
    area_id: int,
    name: str,
    sequence: int,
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

    ordered = _ordered_scope_ids(s, area_id, exclude=scope_id)
    target = max(1, min(sequence, len(ordered) + 1))
    scope = s.get(Scope, scope_id) if scope_id else None
    if scope is None:
        scope = Scope(
            facility_area_id=area_id,
            code=next_scope_code(s),
            name=name,
            # Nilai sementara agar tidak bentrok dengan unique; _renumber
            # menetapkan posisi final 1..n setelah flush.
            sequence_order=len(ordered) + 1,
        )
        s.add(scope)
        s.flush()
    else:
        scope.name = name
    ordered.insert(target - 1, scope.id)
    _renumber(s, area_id, ordered)
    recalculate(s)
    s.commit()
    return scope.id


def delete_scope(s: Session, scope_id: int) -> None:
    _require_unlocked(s)
    scope = s.get(Scope, scope_id)
    if scope is None:
        raise LookupError("cakupan tidak ditemukan")
    area_id = scope.facility_area_id
    s.delete(scope)
    s.flush()
    _renumber(s, area_id, _ordered_scope_ids(s, area_id))
    recalculate(s)
    s.commit()


def move_scope(s: Session, scope_id: int, direction: int) -> None:
    _require_unlocked(s)
    scope = s.get(Scope, scope_id)
    if scope is None:
        raise LookupError("cakupan tidak ditemukan")
    area_id = scope.facility_area_id
    ordered = _ordered_scope_ids(s, area_id)
    if scope_id not in ordered:
        return
    index = ordered.index(scope_id)
    new_index = index + direction
    if new_index < 0 or new_index >= len(ordered):
        return
    ordered[index], ordered[new_index] = ordered[new_index], ordered[index]
    _renumber(s, area_id, ordered)
    recalculate(s)
    s.commit()


# ---------------------------------------------------------------------------
# Item
# ---------------------------------------------------------------------------
def _is_first_of_type(
    s: Session, *, area_id: int, scope_id: int, type_id: int, item_id: int | None
) -> bool:
    """True bila tidak ada item sejenis pada cakupan berurutan lebih awal."""
    current = s.get(Scope, scope_id)
    if current is None:
        return True
    rows = s.execute(
        select(ScopeWorkItem.id)
        .join(Scope, Scope.id == ScopeWorkItem.scope_id)
        .where(
            Scope.facility_area_id == area_id,
            Scope.sequence_order < current.sequence_order,
            ScopeWorkItem.work_item_type_id == type_id,
            ScopeWorkItem.id != (item_id or 0),
        )
    ).all()
    return len(rows) == 0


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
    is_overridden: bool,
    planned_start_date: str,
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
    if qty is None or qty <= 0:
        errors["qty"] = "Target volume harus lebih dari 0."
    if installed < 0 or (qty is not None and installed > qty):
        errors["installed"] = "Volume terpasang harus antara 0 dan target volume."
    if daily is None or daily <= 0:
        errors["daily"] = "Produksi per tim per hari harus lebih dari 0."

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
        for tid in team_ids
        if (t := s.get(Team, tid)) is not None and t.status == "ACTIVE"
    ]
    remaining = max(0, (qty or 0) - installed)
    if remaining > 0 and not active_team_ids:
        errors["teams"] = "Pilih minimal satu tim aktif untuk sisa volume."

    first_of_type = _is_first_of_type(
        s, area_id=scope.facility_area_id, scope_id=scope_id, type_id=type_id, item_id=item_id
    )
    manual_start: date | None = None
    if planned_start_date:
        try:
            manual_start = date.fromisoformat(planned_start_date)
        except ValueError:
            errors["start"] = "Tanggal mulai tidak valid."
    if (first_of_type or is_overridden) and manual_start is None and "start" not in errors:
        errors["start"] = "Tentukan tanggal mulai (aktifkan Kunci tanggal mulai)."

    if errors:
        raise PlanningValidationError(errors)

    settings = s.get(ProjectSettings, 1)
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

    if manual_start is None:
        stored_start = item.planned_start_date if item.planned_start_date else (
            settings.default_start_date if settings else None
        )
    else:
        stored_start = manual_start
    if stored_start is None:
        raise PlanningValidationError(
            {"start": "Tentukan tanggal mulai item pertama lebih dulu."}
        )

    item.work_item_type_id = type_id
    item.qty_target = qty or 0
    item.installed_to_date = installed
    item.daily_plan_per_team = daily or 0
    item.planned_start_date = stored_start
    item.is_start_date_overridden = 1 if is_overridden else 0
    s.flush()

    # Ganti alokasi tim.
    for assignment in list(
        s.scalars(
            select(WorkItemTeamAssignment).where(
                WorkItemTeamAssignment.scope_work_item_id == item.id
            )
        )
    ):
        s.delete(assignment)
    s.flush()
    for tid in active_team_ids:
        s.add(WorkItemTeamAssignment(scope_work_item_id=item.id, team_id=tid))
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
    is_overridden: bool = False,
    planned_start_date: str = "",
) -> dict[str, object]:
    wtype = s.get(WorkItemType, type_id)
    qty = to_scaled(qty_target) or 0
    installed = to_scaled(installed_to_date) or 0
    daily = to_scaled(daily_plan_per_team) or 0
    active_team_ids = [
        tid
        for tid in team_ids
        if (t := s.get(Team, tid)) is not None and t.status == "ACTIVE"
    ]
    metrics = compute_metrics(
        qty_target=qty,
        installed_to_date=installed,
        daily_plan=daily,
        n_teams=len(active_team_ids),
    )

    # Total effort proyek: semua item lain (memakai tim aktifnya) + item ini.
    total_other = 0
    for other in s.scalars(select(ScopeWorkItem)):
        if item_id and other.id == item_id:
            continue
        other_teams = s.scalar(
            select(func.count(WorkItemTeamAssignment.id))
            .join(Team, Team.id == WorkItemTeamAssignment.team_id)
            .where(
                WorkItemTeamAssignment.scope_work_item_id == other.id,
                Team.status == "ACTIVE",
            )
        ) or 0
        m = compute_metrics(
            qty_target=other.qty_target,
            installed_to_date=other.installed_to_date,
            daily_plan=other.daily_plan_per_team,
            n_teams=int(other_teams),
        )
        total_other += m.effort
    total = total_other + metrics.effort
    weight = round(metrics.effort / total * 100, 2) if total > 0 else 0.0

    # Estimasi selesai hanya bila item bisa dijadwalkan (bukan item bermasalah).
    estimate_end: date | None = None
    scope = s.get(Scope, scope_id)
    if scope is not None and qty > 0 and (metrics.remaining == 0 or metrics.dur_rem > 0):
        manual_start: date | None = None
        if planned_start_date:
            try:
                manual_start = date.fromisoformat(planned_start_date)
            except ValueError:
                manual_start = None
        estimate_end = estimate_end_date(
            s,
            item_id=item_id,
            area_id=scope.facility_area_id,
            sequence_order=scope.sequence_order,
            type_id=type_id,
            dur_rem=metrics.dur_rem,
            plan_overridden=is_overridden,
            manual_start=manual_start,
        )

    return {
        "qty": qty,
        "installed": installed,
        "remaining": metrics.remaining,
        "capacity": metrics.capacity,
        "duration": metrics.dur_rem,
        "end": estimate_end.isoformat() if estimate_end else None,
        "weight": weight,
        "uom": wtype.default_uom if wtype else "",
        "team_count": len(active_team_ids),
        "remaining_text": format_scaled(metrics.remaining),
    }


__all__ = [
    "AreaRow",
    "ItemRow",
    "PlanningLockedError",
    "PlanningValidationError",
    "ScopeRow",
    "delete_area",
    "delete_item",
    "delete_scope",
    "format_scaled",
    "is_locked",
    "move_scope",
    "next_area_code",
    "next_scope_code",
    "pct",
    "planning_view",
    "preview_item",
    "save_area",
    "save_item",
    "save_scope",
    "to_scaled",
]
