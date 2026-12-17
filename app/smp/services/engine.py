"""Mesin baseline — hitung ulang deterministik seluruh proyek (F05).

Tanpa Flask. Satu fungsi publik :func:`recalculate` yang menulis ulang tabel
hasil ``daily_plan_buckets`` dan kolom hasil ``scope_work_items`` dalam satu
transaksi. Aturan mengikuti PRD §8.1–§8.3, TRD FR8–FR10, dan
``docs/BACKEND_SCHEMA.md`` §4–§7.

Kontrak penting:

- Kuantitas disimpan sebagai bilangan bulat berskala 10^-3 (mis. 100 unit =
  ``100_000``). Semua pembagian memakai pembagian bulat; tidak ada ``float``
  dalam perhitungan.
- Effort internal ``E(item) = N(tim aktif) x Durasi Penuh x 8`` (tim-hari x 8).
  Effort tidak pernah ditampilkan (PRD §8.1, FR16); yang disimpan hanya cache
  bobot (persen x 10^6) untuk tampilan.
- ``recalculate`` tidak melakukan ``commit``. Pemanggil (F06) menyimpan
  perubahan masukan lalu memanggil mesin lalu ``commit`` dalam satu transaksi
  (TRD §5 langkah 3, FR9). Bila terjadi galat di tengah, mesin me-``rollback``
  sesi dan melempar ulang, sehingga data masukan dan tabel hasil kembali ke
  keadaan semula.
"""

from __future__ import annotations

import itertools
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    DailyProgress,
    ItemDependency,
    ProjectCalendarException,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
)
from smp.services.calendar import is_working_day, next_working_day

HOURS_PER_DAY = 8
WEIGHT_SCALE = 100_000_000  # 100% dalam satuan persen x 10^6
PERCENT_SCALE = 1_000_000  # 1% dalam satuan yang sama; 100% == WEIGHT_SCALE
DEFAULT_WORK_DAYS = "1111110"  # Senin-Sabtu kerja, Minggu libur
MAX_SIMULATION_DAYS = 20_000  # batas aman simulasi kalender per tim
PREVIEW_WORK_LIMIT = 20_000
PREVIEW_ROW_LIMIT = 500

TeamWindow = tuple[date | None, date | None]


class EngineError(Exception):
    """Keadaan masukan yang tidak dapat dijadwalkan oleh mesin."""


@dataclass(frozen=True)
class RecalcResult:
    total_effort_mh: int
    item_count: int
    bucket_count: int


@dataclass
class _ItemPlan:
    """Hasil antara per item; dipakai untuk menulis tabel hasil."""

    item_id: int
    type_id: int
    area_id: int
    team_ids: list[int]
    team_rates: list[int]
    n_teams: int
    qty_target: int
    remaining: int
    dur_full: int
    dur_rem: int
    effort: int
    installed_effort: int
    planned_effort: int
    planned_start: date | None
    weight: int = 0
    installed_weight: int = 0
    planned_weight: int = 0
    start: date | None = None
    end: date | None = None
    scheduled: bool = False
    bucket_workdays: int = 0
    # P3: kalender per tim (pola Senin..Minggu), ketergantungan eksplisit,
    # dan hasil CPM.
    work_masks: list[str] | None = None
    team_windows: dict[int, TeamWindow] | None = None
    deps: list[tuple[int, str, int]] | None = None
    float_days: int | None = None
    critical: bool = False


def _ceil_div(a: int, b: int) -> int:
    """Pembagian bulat ke atas untuk bilangan non-negatif."""
    if b <= 0:
        return 0
    return -(-a // b)


@dataclass(frozen=True)
class ItemMetrics:
    """Hasil hitung per item (dipakai mesin dan pratinjau, FR11)."""

    remaining: int
    dur_full: int
    dur_rem: int
    effort: int
    installed_effort: int
    planned_effort: int
    capacity: int


def _team_masks(work_days: list[str] | None, count: int) -> list[str]:
    """Pola hari kerja tiap tim; default Senin-Sabtu bila tidak diberikan."""
    if work_days is None or len(work_days) != count:
        return [DEFAULT_WORK_DAYS] * count
    return [
        mask if len(mask) == 7 and set(mask) <= {"0", "1"} else DEFAULT_WORK_DAYS
        for mask in work_days
    ]


def _simulate_team_days(
    rates: list[int], masks: list[str], qty: int, start_weekday: int = 0
) -> tuple[int, int]:
    """Simulasi ``(jumlah hari, jumlah tim-hari)`` sampai ``qty`` selesai.

    Dipakai saat kalender tim tidak seragam: satu hari hanya dihitung untuk tim
    yang bekerja pada hari itu. Tanpa tanggal pasti, siklus minggu dimulai dari
    ``start_weekday`` (0 = Senin); mesin penjadwalan memakai tanggal sebenarnya.
    """
    if qty <= 0:
        return 0, 0
    days = 0
    team_days = 0
    left = qty
    guard = 0
    while left > 0 and guard < MAX_SIMULATION_DAYS:
        guard += 1
        index = (start_weekday + guard - 1) % 7
        active = [
            rate
            for rate, mask in zip(rates, masks)
            if rate > 0 and mask[index] == "1"
        ]
        capacity = sum(active)
        if capacity <= 0:
            continue
        days += 1
        team_days += len(active)
        left -= min(capacity, left)
    return days, team_days


def compute_metrics(
    *,
    qty_target: int,
    installed_to_date: int,
    daily_plans: list[int],
    work_days: list[str] | None = None,
) -> ItemMetrics:
    """Hitung sisa, durasi, dan effort satu item dari nilai masukan.

    ``daily_plans`` berisi produksi harian tiap tim (skala 10^-3); kapasitas
    item adalah jumlahnya. Fungsi murni ini dipakai baik oleh
    :func:`recalculate` maupun oleh pratinjau ``POST /planning/items/preview``
    sehingga keduanya memakai rumus yang sama (FR11).

    ``work_days`` berisi pola hari kerja tiap tim. Bila semua tim seragam
    (default), rumus tertutup dipakai agar hasil dan performa identik dengan
    sebelumnya; bila tidak seragam, durasi dan effort dihitung dengan simulasi
    kalender per tim.
    """
    remaining = max(0, qty_target - installed_to_date)
    n_teams = len(daily_plans)
    capacity = sum(daily_plans)
    masks = _team_masks(work_days, n_teams)
    if n_teams > 0 and capacity > 0:
        if all(mask == DEFAULT_WORK_DAYS for mask in masks):
            dur_full = _ceil_div(qty_target, capacity)
            dur_rem = _ceil_div(remaining, capacity) if remaining > 0 else 0
            effort = n_teams * dur_full * HOURS_PER_DAY
        else:
            dur_full, team_days_full = _simulate_team_days(
                daily_plans, masks, qty_target
            )
            if remaining > 0:
                dur_rem, team_days_rem = _simulate_team_days(
                    daily_plans, masks, remaining
                )
            else:
                dur_rem, team_days_rem = 0, 0
            effort = team_days_full * HOURS_PER_DAY
            installed_effort = (team_days_full - team_days_rem) * HOURS_PER_DAY
            planned_effort = team_days_rem * HOURS_PER_DAY
            return ItemMetrics(
                remaining=remaining,
                dur_full=dur_full,
                dur_rem=dur_rem,
                effort=max(0, effort),
                installed_effort=max(0, installed_effort),
                planned_effort=max(0, planned_effort),
                capacity=capacity,
            )
    else:
        dur_full = 0
        dur_rem = 0
        effort = 0
    installed_effort = n_teams * (dur_full - dur_rem) * HOURS_PER_DAY
    planned_effort = n_teams * dur_rem * HOURS_PER_DAY
    return ItemMetrics(
        remaining=remaining,
        dur_full=dur_full,
        dur_rem=dur_rem,
        effort=effort,
        installed_effort=installed_effort,
        planned_effort=planned_effort,
        capacity=capacity,
    )


def _round_weight(effort: int, total: int) -> int:
    """Bobot ``effort/total`` sebagai persen x 10^6, pembulatan setengah ke atas."""
    if total <= 0:
        return 0
    return (effort * WEIGHT_SCALE + total // 2) // total


def _load_exceptions(session: Session) -> dict[date, str]:
    """Peta ``tanggal -> day_type`` untuk seluruh pengecualian kalender.

    Nilai berupa string ``day_type`` agar cocok dengan kontrak
    :func:`smp.services.calendar.is_working_day`.
    """
    return {
        row.calendar_date: row.day_type
        for row in session.scalars(select(ProjectCalendarException))
    }


def _active_team_ids(
    session: Session, teams: dict[int, Team], item_ids: list[int] | None = None,
) -> dict[int, list[WorkItemTeamAssignment]]:
    """Alokasi tim aktif dalam urutan ID tim untuk pembagian deterministik."""
    stmt = select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    if item_ids is not None:
        stmt = stmt.where(WorkItemTeamAssignment.scope_work_item_id.in_(item_ids)).limit(
            PREVIEW_WORK_LIMIT + 1
        )
    assigned: dict[int, list[WorkItemTeamAssignment]] = {}
    for index, row in enumerate(session.scalars(stmt)):
        if item_ids is not None and index >= PREVIEW_WORK_LIMIT:
            raise EngineError("Terlalu banyak alokasi tim untuk pratinjau jadwal.")
        if row.team_id in teams and teams[row.team_id].status == "ACTIVE":
            assigned.setdefault(row.scope_work_item_id, []).append(row)
    for rows in assigned.values():
        rows.sort(key=lambda row: row.team_id)
    return assigned


def _build_plans(
    session: Session, *, area_id: int | None = None,
) -> tuple[list[_ItemPlan], dict[date, str], date | None]:
    """Fase 1: hitung sisa, durasi, dan effort tiap item (tanpa tanggal)."""
    settings = session.get(ProjectSettings, 1)
    default_start = settings.default_start_date if settings else None
    exceptions = _load_exceptions(session)

    scope_stmt = select(Scope)
    if area_id is not None:
        scope_stmt = scope_stmt.where(Scope.facility_area_id == area_id)
    scopes = {scope.id: scope for scope in session.scalars(scope_stmt)}
    item_stmt = select(ScopeWorkItem).order_by(ScopeWorkItem.id)
    if area_id is not None:
        item_stmt = item_stmt.where(ScopeWorkItem.scope_id.in_(scope_stmt.with_only_columns(Scope.id))).limit(PREVIEW_ROW_LIMIT + 1)
    items = list(session.scalars(item_stmt))
    if area_id is not None and len(items) > PREVIEW_ROW_LIMIT:
        raise EngineError("Terlalu banyak pekerjaan untuk pratinjau jadwal.")
    item_ids = [item.id for item in items] if area_id is not None else None
    team_stmt = select(Team)
    if item_ids is not None:
        team_stmt = team_stmt.where(Team.id.in_(
            select(WorkItemTeamAssignment.team_id).where(
                WorkItemTeamAssignment.scope_work_item_id.in_(item_ids)
            )
        ))
    teams = {team.id: team for team in session.scalars(team_stmt)}
    active_teams = _active_team_ids(session, teams, item_ids)
    progress_stmt = select(DailyProgress.scope_work_item_id, func.sum(DailyProgress.qty))
    dep_stmt = select(ItemDependency).order_by(ItemDependency.id)
    if item_ids is not None:
        progress_stmt = progress_stmt.where(DailyProgress.scope_work_item_id.in_(item_ids))
        dep_stmt = dep_stmt.where(ItemDependency.successor_id.in_(item_ids)).limit(PREVIEW_ROW_LIMIT + 1)

    # Realisasi harian (P2): terpasang efektif = cut-off + Σ progres harian.
    actual = {
        item_id: int(qty or 0)
        for item_id, qty in session.execute(
            progress_stmt.group_by(DailyProgress.scope_work_item_id)
        )
    }
    deps: dict[int, list[tuple[int, str, int]]] = {}
    dependencies = list(session.scalars(dep_stmt))
    if area_id is not None and len(dependencies) > PREVIEW_ROW_LIMIT:
        raise EngineError("Terlalu banyak ketergantungan untuk pratinjau jadwal.")
    for dep in dependencies:
        deps.setdefault(dep.successor_id, []).append(
            (dep.predecessor_id, dep.dep_type, dep.lag_days)
        )

    plans: list[_ItemPlan] = []
    metrics_work = 0
    for item in items:
        scope = scopes.get(item.scope_id)
        if scope is None:  # pragma: no cover - FK menjamin ada
            continue
        assignments = active_teams.get(item.id, [])
        team_ids = [row.team_id for row in assignments]
        team_rates = [
            row.daily_plan if row.daily_plan is not None else item.daily_plan_per_team
            for row in assignments
        ]
        team_windows = {
            row.team_id: (row.planned_start_date, row.planned_end_date)
            for row in assignments
            if row.planned_start_date is not None or row.planned_end_date is not None
        }
        work_masks = [
            teams[tid].work_days or DEFAULT_WORK_DAYS for tid in team_ids
        ]
        n_teams = len(team_ids)
        installed = min(
            item.qty_target, item.installed_to_date + actual.get(item.id, 0)
        )
        if area_id is not None and any(mask != DEFAULT_WORK_DAYS for mask in work_masks):
            metrics_work += 2 * _preview_calendar_steps(item.qty_target, team_rates) * n_teams
            if metrics_work > PREVIEW_WORK_LIMIT:
                raise EngineError("Jadwal terlalu panjang untuk pratinjau.")
        metrics = compute_metrics(
            qty_target=item.qty_target,
            installed_to_date=installed,
            daily_plans=team_rates,
            work_days=work_masks,
        )

        plans.append(
            _ItemPlan(
                item_id=item.id,
                type_id=item.work_item_type_id,
                area_id=scope.facility_area_id,
                team_ids=team_ids,
                team_rates=team_rates,
                n_teams=n_teams,
                qty_target=item.qty_target,
                remaining=metrics.remaining,
                dur_full=metrics.dur_full,
                dur_rem=metrics.dur_rem,
                effort=metrics.effort,
                installed_effort=metrics.installed_effort,
                planned_effort=metrics.planned_effort,
                planned_start=item.planned_start_date,
                work_masks=work_masks,
                team_windows=team_windows or None,
                deps=deps.get(item.id, []),
            )
        )
    return plans, exceptions, default_start


def _assign_weights(plans: list[_ItemPlan], total: int) -> None:
    """Bobot item via metode sisa terbesar agar Σ = tepat 100,000000%.

    ``installed`` dan ``planned`` memakai pembulatan biasa; laporan menghitung
    dari ``effort_mh`` (FR10) sehingga tidak bergantung pada cache ini.
    """
    for plan in plans:
        plan.installed_weight = _round_weight(plan.installed_effort, total)
        plan.planned_weight = _round_weight(plan.planned_effort, total)
    if total <= 0:
        for plan in plans:
            plan.weight = 0
        return
    rows: list[tuple[_ItemPlan, int, int]] = []
    for plan in plans:
        floor, rem = divmod(plan.effort * WEIGHT_SCALE, total)
        rows.append((plan, floor, rem))
    deficit = WEIGHT_SCALE - sum(row[1] for row in rows)
    rows.sort(key=lambda row: row[2], reverse=True)
    for index, (plan, floor, _rem) in enumerate(rows):
        plan.weight = floor + (1 if index < deficit else 0)


def _working_days(start: date, count: int, exceptions: dict[date, str]) -> list[date]:
    """Daftar ``count`` hari kerja efektif dimulai dari ``start`` (inklusif).

    ``start`` diasumsikan sudah hari kerja efektif.
    """
    days: list[date] = []
    cursor = start
    for index in range(count):
        if index > 0:
            cursor = next_working_day(cursor, exceptions, include_self=False)
        days.append(cursor)
    return days


def _split_by_rate(total: int, rates: list[int]) -> list[int]:
    """Bagi ``total`` proporsional ke ``rates`` (metode sisa terbesar).

    Menjamin jumlah hasil sama dengan ``total`` dan deterministik saat rate
    sama: sisa dibagikan ke tim urutan lebih awal.
    """
    capacity = sum(rates)
    if capacity <= 0 or total <= 0:
        return [0 for _ in rates]
    shares = [total * rate // capacity for rate in rates]
    remainder = total - sum(shares)
    order = sorted(
        range(len(rates)), key=lambda i: (-(total * rates[i] % capacity), i)
    )
    for i in order[:remainder]:
        shares[i] += 1
    return shares


def _working_day_after(day: date, exceptions: dict[date, str], count: int = 1) -> date:
    """Hari kerja ke-``count`` setelah ``day`` (0 = ``day`` sendiri)."""
    cursor = day
    for _ in range(max(0, count)):
        cursor = next_working_day(cursor, exceptions, include_self=False)
    return cursor


def _working_day_before(day: date, exceptions: dict[date, str], count: int = 1) -> date:
    """Hari kerja ke-``count`` sebelum ``day`` (0 = ``day`` sendiri)."""
    cursor = day
    for _ in range(max(0, count)):
        cursor -= timedelta(days=1)
        while not is_working_day(cursor, exceptions):
            cursor -= timedelta(days=1)
    return cursor


def working_days_between(start: date, end: date, exceptions: dict[date, str]) -> int:
    """Jumlah hari kerja dari ``start`` sampai ``end`` (0 bila ``end <= start``)."""
    if end <= start:
        return 0
    cursor = start
    count = 0
    while cursor < end:
        cursor = next_working_day(cursor, exceptions, include_self=False)
        count += 1
    return count


def _dependency_constraints(
    plan: _ItemPlan, by_id: dict[int, _ItemPlan], exceptions: dict[date, str]
) -> tuple[date | None, date | None] | None:
    """Resolve start/finish floors; None means a required predecessor date is missing."""
    starts: list[date] = []
    finishes: list[date] = []
    for pred_id, dep_type, lag in plan.deps or []:
        pred = by_id.get(pred_id)
        if pred is None or pred.start is None:
            return None
        if dep_type == "SS":
            starts.append(_working_day_after(pred.start, exceptions, lag))
        elif dep_type in {"FF", "SF"}:
            anchor = pred.end if dep_type == "FF" else pred.start
            if anchor is None:
                return None
            # Retain the existing FF/SF lag convention. An unbounded item
            # still uses its nominal duration to derive the start date.
            finish = _working_day_before(anchor, exceptions, lag)
            if plan.team_windows and plan.remaining > 0:
                finishes.append(finish)
            else:
                starts.append(
                    _working_day_before(finish, exceptions, max(0, plan.dur_rem - 1))
                )
        else:  # FS
            if pred.end is None:
                return None
            starts.append(_working_day_after(pred.end, exceptions, 1 + lag))
    return max(starts, default=None), max(finishes, default=None)


def _plan_buckets(
    plan: _ItemPlan, start: date, exceptions: dict[date, str]
) -> list[tuple[int, date, int]]:
    """Bucket harian ``(team_id, tanggal, qty)`` untuk satu item.

    Kalender tim seragam memakai pembagian proporsional seperti sebelumnya;
    kalender berbeda disimulasikan hari demi hari agar tim yang libur tidak
    menghasilkan bucket pada hari itu.
    """
    if plan.remaining <= 0 or plan.n_teams == 0 or plan.dur_rem <= 0:
        return []
    masks = plan.work_masks or [DEFAULT_WORK_DAYS] * plan.n_teams
    if all(mask == DEFAULT_WORK_DAYS for mask in masks):
        days = _working_days(start, plan.dur_rem, exceptions)
        total_cap = sum(plan.team_rates)
        qty_left = plan.remaining
        rows: list[tuple[int, date, int]] = []
        for day_index, day in enumerate(days):
            if day_index == plan.dur_rem - 1:
                qty_today = qty_left
            else:
                qty_today = min(total_cap, qty_left)
            shares = _split_by_rate(qty_today, plan.team_rates)
            for team_id, team_qty in zip(plan.team_ids, shares):
                rows.append((team_id, day, team_qty))
            qty_left -= qty_today
        return rows

    rows = []
    qty_left = plan.remaining
    day = start
    guard = 0
    while qty_left > 0 and guard < MAX_SIMULATION_DAYS:
        guard += 1
        weekday = day.weekday()
        active = [
            index
            for index, mask in enumerate(masks)
            if mask[weekday] == "1" and plan.team_rates[index] > 0
        ]
        if active:
            rates = [plan.team_rates[index] for index in active]
            capacity = sum(rates)
            take = min(capacity, qty_left)
            shares = _split_by_rate(take, rates)
            for index, share in zip(active, shares):
                rows.append((plan.team_ids[index], day, share))
            qty_left -= take
        day = next_working_day(day, exceptions, include_self=False)
    return rows


def _windowed_buckets(
    plan: _ItemPlan,
    start: date,
    finish_floor: date | None,
    exceptions: dict[date, str],
    charge_work: Callable[[int], None] | None,
) -> tuple[list[tuple[int, date, int]], int]:
    """Allocate one shared remainder across teams inside inclusive windows."""
    windows = plan.team_windows or {}
    masks = _team_masks(plan.work_masks, plan.n_teams)
    # Sweep ordinal boundaries so future starts skip idle months/years without
    # scanning them, and an inclusive date.max does not overflow on removal.
    events: dict[int, list[tuple[bool, int]]] = {}
    last = date.max.toordinal()
    for index, (team_id, rate, mask) in enumerate(zip(plan.team_ids, plan.team_rates, masks)):
        earliest, latest = windows.get(team_id, (None, None))
        if earliest is not None and latest is not None and earliest > latest:
            raise EngineError("Tanggal akhir alokasi tim mendahului tanggal mulai.")
        if rate <= 0 or "1" not in mask[:6]:
            continue
        first_day = max(start, earliest or start).toordinal()
        last_day = latest.toordinal() if latest is not None else last
        if first_day <= last_day:
            events.setdefault(first_day, []).append((True, index))
            events.setdefault(last_day + 1, []).append((False, index))

    rows: list[tuple[int, date, int]] = []
    left = plan.remaining
    days_seen = 0
    eligible: set[int] = set()
    boundaries = sorted(events)
    for first, stop in itertools.pairwise(boundaries):
        for add, index in events[first]:
            if add:
                eligible.add(index)
            else:
                eligible.remove(index)
        if not eligible:
            continue
        if charge_work is not None:
            charge_work(len(eligible))
        # Keep the canonical team order for final-day integer apportionment.
        ordered = sorted(eligible)
        by_weekday = [
            [index for index in ordered if masks[index][weekday] == "1"]
            for weekday in range(6)
        ]
        ordinal = first
        while ordinal < stop:
            if left == 1 and finish_floor is not None:
                ordinal = max(ordinal, finish_floor.toordinal())
                if ordinal >= stop:
                    break
            day = date.fromordinal(ordinal)
            ordinal += 1
            days_seen += 1
            if days_seen > MAX_SIMULATION_DAYS:
                raise EngineError("Jadwal alokasi tim terlalu panjang.")
            if charge_work is not None:
                charge_work(1)
            if not is_working_day(day, exceptions):
                continue
            active = by_weekday[day.weekday()]
            if not active:
                continue
            if charge_work is not None:
                charge_work(len(active))
            rates = [plan.team_rates[index] for index in active]
            capacity = sum(rates)
            # FF/SF constrain completion, not production. Work may proceed
            # earlier, but leave a positive remainder until the finish floor.
            available_qty = left - 1 if finish_floor is not None and day < finish_floor else left
            take = min(capacity, available_qty)
            if take == 0:
                continue
            shares = rates if take == capacity else _split_by_rate(take, rates)
            rows.extend(
                (plan.team_ids[index], day, share)
                for index, share in zip(active, shares)
                if share > 0
            )
            left -= take
            if left == 0:
                return rows, 0
    return rows, left


def _plan_sort_key(plan: _ItemPlan) -> tuple[date, int]:
    """Urutan proses deterministik: tanggal mulai, lalu id item."""
    return (plan.planned_start or date.max, plan.item_id)


def _schedule(
    plans: list[_ItemPlan],
    exceptions: dict[date, str],
    default_start: date | None,
    *,
    calculate_float: bool = True,
    charge_work: Callable[[int], None] | None = None,
) -> list[tuple[int, int, date, int]]:
    """Fase 2: tetapkan tanggal mulai/selesai dan bucket per area.

    Item dijadwalkan dari tanggal mulai sendiri dan ketergantungan eksplisit.
    Mengembalikan daftar ``(item_id, team_id, tanggal, qty)`` per tim per hari.
    """
    buckets: list[tuple[int, int, date, int]] = []
    by_id = {plan.item_id: plan for plan in plans}

    succ_map: dict[int, list[tuple[_ItemPlan, str, int]]] = {}
    for plan in plans:
        for pred_id, dep_type, lag in plan.deps or []:
            succ_map.setdefault(pred_id, []).append((plan, dep_type, lag))

    # Kelompokkan per area; urutan proses hanya untuk memenuhi dependensi.
    area_plans: dict[int, list[_ItemPlan]] = {}
    for plan in plans:
        area_plans.setdefault(plan.area_id, []).append(plan)

    for area_plans_list in area_plans.values():
        ordered = sorted(area_plans_list, key=_plan_sort_key)
        area_ids = {plan.item_id for plan in ordered}

        pending: dict[int, set[int]] = {
            plan.item_id: {
                pred_id for pred_id, _t, _l in (plan.deps or []) if pred_id in area_ids
            }
            for plan in ordered
        }
        ready = sorted(
            (plan for plan in ordered if not pending[plan.item_id]), key=_plan_sort_key
        )
        order: list[_ItemPlan] = []
        placed: set[int] = set()
        while ready:
            plan = ready.pop(0)
            order.append(plan)
            placed.add(plan.item_id)
            for succ, _t, _l in succ_map.get(plan.item_id, []):
                if succ.item_id not in pending or succ.item_id in placed:
                    continue
                pending[succ.item_id].discard(plan.item_id)
                if not pending[succ.item_id]:
                    ready.append(succ)
                    ready.sort(key=_plan_sort_key)
        if len(order) < len(ordered):
            raise EngineError(
                "Ketergantungan item membentuk siklus; periksa tabel ketergantungan."
            )

        for plan in order:
            finish_floor = None
            if plan.deps:
                constraints = _dependency_constraints(plan, by_id, exceptions)
                if constraints is None:
                    continue
                start, finish_floor = constraints
                if plan.planned_start is not None:
                    earliest = next_working_day(plan.planned_start, exceptions, include_self=True)
                    start = max(start, earliest) if start is not None else earliest
            else:
                start = plan.planned_start
            if start is None and default_start is None:
                raise EngineError("Tanggal mulai belum diisi untuk salah satu item.")
            base = start or default_start
            assert base is not None
            if not plan.deps or start is None:
                start = next_working_day(base, exceptions, include_self=True)
            else:
                start = base

            if plan.remaining > 0 and plan.n_teams > 0:
                if plan.team_windows:
                    rows, left = _windowed_buckets(plan, start, finish_floor, exceptions, charge_work)
                    if rows:
                        plan.start = rows[0][1]
                        plan.bucket_workdays = len({day for _, day, _ in rows})
                        if left == 0:
                            plan.end = rows[-1][1]
                            plan.scheduled = True
                else:
                    rows = _plan_buckets(plan, start, exceptions)
                    if rows:
                        plan.start = start
                        plan.end = rows[-1][1]
                        plan.scheduled = True
                for team_id, day, qty in rows:
                    buckets.append((plan.item_id, team_id, day, qty))
            elif plan.remaining == 0:
                # Selesai (Pre-System): mulai = selesai.
                plan.start = start
                plan.end = start
                plan.scheduled = True
            else:
                # Item bermasalah (D10): sisa > 0 tanpa tim aktif. Tanpa bucket,
                # tanpa tanggal selesai.
                plan.start = None
                plan.end = None
                plan.scheduled = False

        if calculate_float:
            _assign_float(order, succ_map, exceptions)
    return buckets


def _preview_calendar_steps(qty: int, rates: list[int]) -> int:
    positive = [rate for rate in rates if rate > 0]
    return min(MAX_SIMULATION_DAYS, 7 * _ceil_div(qty, min(positive))) if positive else 0


def preview_schedule(
    session: Session,
    *,
    item_id: int | None,
    area_id: int,
    type_id: int,
    qty: int,
    metrics: ItemMetrics,
    team_ids: list[int],
    team_rates: list[int],
    work_masks: list[str],
    manual_start: date | None,
    team_windows: dict[int, TeamWindow] | None = None,
) -> tuple[int, date | None, date | None, list[tuple[int, int, date, int]], int, int | None, list[date]]:
    """Return the draft schedule, holiday count and first 12 holiday dates.

    Count holidays only in the effective range, up to the last allocation for an
    unfinished schedule. No allocation means there is no production range to count.

    Missing team IDs (or None) mean no window on that draft assignment.
    Other items keep their persisted windows.
    """
    plans, exceptions, default_start = _build_plans(session, area_id=area_id)
    existing = next((plan for plan in plans if plan.item_id == item_id), None)
    draft_id = existing.item_id if existing else max((p.item_id for p in plans), default=0) + 1
    start = manual_start or (existing.planned_start if existing else None) or default_start
    if start is None:
        return draft_id, None, None, [], metrics.remaining, None, []
    windows = team_windows or {}
    draft = _ItemPlan(
        item_id=draft_id,
        type_id=type_id,
        area_id=area_id,
        team_ids=team_ids,
        team_rates=team_rates,
        n_teams=len(team_ids),
        qty_target=qty,
        remaining=metrics.remaining,
        dur_full=metrics.dur_full,
        dur_rem=metrics.dur_rem,
        effort=metrics.effort,
        installed_effort=metrics.installed_effort,
        planned_effort=metrics.planned_effort,
        planned_start=start,
        work_masks=work_masks,
        team_windows={
            tid: windows[tid] for tid in team_ids
            if tid in windows and windows[tid] != (None, None)
        } or None,
        deps=existing.deps if existing else None,
    )
    area_plans = [p for p in plans if p.item_id != draft_id]
    area_plans.append(draft)
    work_left = PREVIEW_WORK_LIMIT

    def charge_work(units: int) -> None:
        nonlocal work_left
        work_left -= units
        if work_left < 0:
            raise EngineError("Jadwal terlalu panjang untuk pratinjau.")

    # Legacy routes retain their conservative preflight. Windowed routes
    # charge actual candidate days and bucket work across the same area budget.
    for plan in area_plans:
        if plan.team_windows:
            charge_work(plan.n_teams)
        else:
            steps = plan.dur_rem
            if plan.remaining > 0 and any(
                mask != DEFAULT_WORK_DAYS for mask in plan.work_masks or []
            ):
                steps = _preview_calendar_steps(plan.remaining, plan.team_rates)
            charge_work(steps * max(1, plan.n_teams))
        nominal_span = 0 if plan.team_windows and plan.remaining > 0 else plan.dur_rem
        charge_work(sum(abs(lag) + 1 + nominal_span for _, _, lag in plan.deps or []))
    buckets = _schedule(
        area_plans, exceptions, default_start, calculate_float=False, charge_work=charge_work
    )
    allocated = 0
    last_allocation = None
    for ident, _team, day, bucket_qty in buckets:
        if ident == draft_id and bucket_qty > 0:
            allocated += bucket_qty
            last_allocation = max(last_allocation, day) if last_allocation else day
    holidays = None
    holiday_dates: list[date] = []
    if draft.start is not None and last_allocation is not None:
        end = draft.end or last_allocation
        # Count Sundays without scanning long idle gaps between assignments.
        span = (end - draft.start).days
        first_sunday = 6 - draft.start.weekday()
        sunday_count = (span + 7 - first_sunday) // 7
        other_holidays = sorted(
            day for day in exceptions
            if draft.start <= day <= end and day.weekday() != 6 and not is_working_day(day, exceptions)
        )
        holidays = sunday_count + len(other_holidays)
        sundays = [
            draft.start + timedelta(days=first_sunday + 7 * index)
            for index in range(min(sunday_count, 12))
        ]
        holiday_dates = sorted(sundays + other_holidays[:12])[:12]
    return (
        draft_id, draft.start, draft.end, buckets,
        max(0, draft.remaining - allocated), holidays, holiday_dates,
    )


def _assign_float(
    order: list[_ItemPlan],
    succ_map: dict[int, list[tuple[_ItemPlan, str, int]]],
    exceptions: dict[date, str],
) -> None:
    """Backward pass CPM: total float (hari kerja) dan penanda jalur kritis.

    Only items with explicit dependencies get float. This pass uses nominal
    durations; it does not model when a constrained team can be moved.
    """
    scheduled = [plan for plan in order if plan.scheduled and plan.end is not None]
    if not scheduled:
        return
    area_end = max(plan.end for plan in scheduled if plan.end is not None)
    area_ids = {plan.item_id for plan in order}
    late_start: dict[int, date] = {}
    for plan in reversed(order):
        if not plan.scheduled or plan.end is None:
            continue
        succs = [
            row for row in succ_map.get(plan.item_id, []) if row[0].item_id in area_ids
        ]
        if not succs:
            late_finish = area_end
        else:
            candidates: list[date] = []
            span = max(0, plan.dur_rem - 1)
            for succ, dep_type, lag in succs:
                if succ.start is None or succ.end is None:
                    continue
                succ_ls = late_start.get(succ.item_id, succ.start)
                succ_lf = _working_day_after(
                    succ_ls, exceptions, max(0, succ.dur_rem - 1)
                )
                if dep_type == "FS":
                    candidates.append(
                        _working_day_before(succ_ls, exceptions, 1 + lag + span)
                    )
                elif dep_type == "SS":
                    candidates.append(
                        _working_day_before(succ_ls, exceptions, lag + span)
                    )
                elif dep_type == "FF":
                    candidates.append(
                        _working_day_before(succ_lf, exceptions, lag + span)
                    )
                else:  # SF
                    candidates.append(
                        _working_day_before(succ_ls, exceptions, lag + span)
                    )
            late_finish = min(candidates) if candidates else area_end
        ls = (
            late_finish
            if plan.dur_rem <= 1
            else _working_day_before(late_finish, exceptions, plan.dur_rem - 1)
        )
        late_start[plan.item_id] = ls
        if plan.deps and plan.start is not None:
            plan.float_days = working_days_between(plan.start, ls, exceptions)
            plan.critical = plan.float_days <= 0
        else:
            plan.float_days = None
            plan.critical = False


def _insert_buckets(
    session: Session,
    buckets: list[tuple[int, int, date, int]],
    bucket_weight: int,
) -> None:
    for item_id, team_id, plan_date, qty in buckets:
        session.add(
            DailyPlanBucket(
                scope_work_item_id=item_id,
                team_id=team_id,
                plan_date=plan_date,
                planned_qty=qty,
                planned_effort_mh=HOURS_PER_DAY,
                planned_weight_percentage=bucket_weight,
            )
        )


def _recalculate(session: Session) -> RecalcResult:
    plans, exceptions, default_start = _build_plans(session)
    total = sum(plan.effort for plan in plans)
    _assign_weights(plans, total)
    buckets = _schedule(plans, exceptions, default_start)

    # Tulis ulang penuh tabel hasil (FR9).
    session.execute(delete(DailyPlanBucket))
    for plan in plans:
        item = session.get(ScopeWorkItem, plan.item_id)
        if item is None:  # pragma: no cover - item baru saja dibaca
            continue
        item.remaining_qty = plan.remaining
        item.duration_full_workdays = plan.dur_full
        item.duration_workdays = plan.bucket_workdays if plan.team_windows else plan.dur_rem
        item.effort_mh = plan.effort
        item.installed_effort_mh = plan.installed_effort
        item.weight_percentage = plan.weight
        item.installed_weight_percentage = plan.installed_weight
        item.planned_weight_percentage = plan.planned_weight
        item.estimated_start_date = plan.start
        item.estimated_end_date = plan.end
        item.total_float_days = plan.float_days
        item.is_critical = 1 if plan.critical else 0

    bucket_weight = _round_weight(HOURS_PER_DAY, total)
    _insert_buckets(session, buckets, bucket_weight)
    session.flush()

    return RecalcResult(
        total_effort_mh=total,
        item_count=len(plans),
        bucket_count=len(buckets),
    )


def recalculate(session: Session) -> RecalcResult:
    """Hitung ulang seluruh baseline proyek dan tulis tabel hasil.

    Tidak melakukan ``commit``; pemanggil yang menyimpan transaksi. Bila gagal
    di tengah, sesi di-``rollback`` dan galat diteruskan sehingga data kembali
    ke keadaan semula (FR9).
    """
    try:
        return _recalculate(session)
    except Exception:
        session.rollback()
        raise


__all__ = [
    "HOURS_PER_DAY",
    "PERCENT_SCALE",
    "WEIGHT_SCALE",
    "EngineError",
    "ItemMetrics",
    "RecalcResult",
    "compute_metrics",
    "recalculate",
    "working_days_between",
]
