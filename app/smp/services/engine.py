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

from dataclasses import dataclass
from datetime import date

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from smp.models import (
    DailyPlanBucket,
    ProjectCalendarException,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
)
from smp.services.calendar import next_working_day

HOURS_PER_DAY = 8
WEIGHT_SCALE = 100_000_000  # 100% dalam satuan persen x 10^6
PERCENT_SCALE = 1_000_000  # 1% dalam satuan yang sama; 100% == WEIGHT_SCALE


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
    sequence_order: int
    team_ids: list[int]
    n_teams: int
    qty_target: int
    daily_plan: int
    remaining: int
    dur_full: int
    dur_rem: int
    effort: int
    installed_effort: int
    planned_effort: int
    planned_start: date | None
    overridden: bool
    weight: int = 0
    installed_weight: int = 0
    planned_weight: int = 0
    start: date | None = None
    end: date | None = None
    scheduled: bool = False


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


def compute_metrics(
    *, qty_target: int, installed_to_date: int, daily_plan: int, n_teams: int
) -> ItemMetrics:
    """Hitung sisa, durasi, dan effort satu item dari nilai masukan.

    Fungsi murni ini dipakai baik oleh :func:`recalculate` maupun oleh pratinjau
    ``POST /planning/items/preview`` sehingga keduanya memakai rumus yang sama
    (FR11). Kuantitas dalam skala 10^-3.
    """
    remaining = max(0, qty_target - installed_to_date)
    capacity = n_teams * daily_plan
    if n_teams > 0 and daily_plan > 0:
        dur_full = _ceil_div(qty_target, capacity)
    else:
        dur_full = 0
    if n_teams > 0 and daily_plan > 0 and remaining > 0:
        dur_rem = _ceil_div(remaining, capacity)
    else:
        dur_rem = 0
    effort = n_teams * dur_full * HOURS_PER_DAY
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
    session: Session, teams: dict[int, Team]
) -> dict[int, list[int]]:
    """Peta ``scope_work_item_id -> [team_id]`` yang berstatus ACTIVE saja."""
    assigned: dict[int, list[int]] = {}
    for row in session.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.id)
    ):
        assigned.setdefault(row.scope_work_item_id, []).append(row.team_id)
    active: dict[int, list[int]] = {}
    for item_id, team_ids in assigned.items():
        kept = [
            tid
            for tid in team_ids
            if tid in teams and teams[tid].status == "ACTIVE"
        ]
        # Urutkan stabil menurut id tim agar distribusi "tim urutan lebih awal"
        # deterministik.
        active[item_id] = sorted(kept)
    return active


def _build_plans(
    session: Session,
) -> tuple[list[_ItemPlan], dict[date, str], date | None]:
    """Fase 1: hitung sisa, durasi, dan effort tiap item (tanpa tanggal)."""
    settings = session.get(ProjectSettings, 1)
    default_start = settings.default_start_date if settings else None
    exceptions = _load_exceptions(session)

    teams = {team.id: team for team in session.scalars(select(Team))}
    active_teams = _active_team_ids(session, teams)

    scopes = {scope.id: scope for scope in session.scalars(select(Scope))}

    plans: list[_ItemPlan] = []
    for item in session.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)):
        scope = scopes.get(item.scope_id)
        if scope is None:  # pragma: no cover - FK menjamin ada
            continue
        team_ids = active_teams.get(item.id, [])
        n_teams = len(team_ids)
        metrics = compute_metrics(
            qty_target=item.qty_target,
            installed_to_date=item.installed_to_date,
            daily_plan=item.daily_plan_per_team,
            n_teams=n_teams,
        )

        plans.append(
            _ItemPlan(
                item_id=item.id,
                type_id=item.work_item_type_id,
                area_id=scope.facility_area_id,
                sequence_order=scope.sequence_order,
                team_ids=team_ids,
                n_teams=n_teams,
                qty_target=item.qty_target,
                daily_plan=item.daily_plan_per_team,
                remaining=metrics.remaining,
                dur_full=metrics.dur_full,
                dur_rem=metrics.dur_rem,
                effort=metrics.effort,
                installed_effort=metrics.installed_effort,
                planned_effort=metrics.planned_effort,
                planned_start=item.planned_start_date,
                overridden=bool(item.is_start_date_overridden),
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


def estimate_end_date(
    session: Session,
    *,
    item_id: int | None,
    area_id: int,
    sequence_order: int,
    type_id: int,
    dur_rem: int,
    plan_overridden: bool,
    manual_start: date | None,
) -> date | None:
    """Perkiraan tanggal selesai satu item untuk pratinjau (FR11).

    Memakai aturan rantai yang sama dengan :func:`_schedule`: item mengikuti
    akhir item sejenis pada cakupan sebelumnya, kecuali tanggal mulai dikunci.
    """
    exceptions = _load_exceptions(session)
    settings = session.get(ProjectSettings, 1)
    item = session.get(ScopeWorkItem, item_id) if item_id else None
    prev_end = session.scalar(
        select(func.max(ScopeWorkItem.estimated_end_date))
        .join(Scope, Scope.id == ScopeWorkItem.scope_id)
        .where(
            Scope.facility_area_id == area_id,
            Scope.sequence_order <= sequence_order,
            ScopeWorkItem.work_item_type_id == type_id,
            ScopeWorkItem.id != (item_id or 0),
        )
    )

    base = manual_start
    if base is None and item is not None:
        base = item.planned_start_date
    if base is None and settings is not None:
        base = settings.default_start_date

    if prev_end is not None and not plan_overridden:
        start = next_working_day(prev_end, exceptions, include_self=False)
    elif base is not None:
        start = next_working_day(base, exceptions, include_self=True)
    else:
        return None

    if dur_rem <= 0:
        return start
    return _working_days(start, dur_rem, exceptions)[-1]


def _schedule(
    plans: list[_ItemPlan],
    exceptions: dict[date, str],
    default_start: date | None,
) -> list[tuple[int, int, date, int]]:
    """Fase 2: tetapkan tanggal mulai/selesai (estafet per area) dan bucket.

    Mengembalikan daftar ``(item_id, team_id, tanggal, qty)`` per tim per hari.
    """
    buckets: list[tuple[int, int, date, int]] = []

    # Kelompokkan per area, lalu urutkan cakupan menurut sequence_order.
    area_plans: dict[int, list[_ItemPlan]] = {}
    for plan in plans:
        area_plans.setdefault(plan.area_id, []).append(plan)

    for area_plans_list in area_plans.values():
        ordered = sorted(area_plans_list, key=lambda p: (p.sequence_order, p.item_id))
        last_end_by_type: dict[int, date] = {}
        for plan in ordered:
            prev_end = last_end_by_type.get(plan.type_id)
            if prev_end is not None and not plan.overridden:
                start = next_working_day(prev_end, exceptions, include_self=False)
            else:
                base = plan.planned_start or default_start
                if base is None:
                    raise EngineError(
                        "Tanggal mulai belum diisi untuk salah satu item."
                    )
                start = next_working_day(base, exceptions, include_self=True)

            if plan.remaining > 0 and plan.n_teams > 0:
                days = _working_days(start, plan.dur_rem, exceptions)
                end = days[-1]
                total_cap = plan.n_teams * plan.daily_plan
                qty_left = plan.remaining
                for day_index, day in enumerate(days):
                    if day_index == plan.dur_rem - 1:
                        qty_today = qty_left
                    else:
                        qty_today = min(total_cap, qty_left)
                    base_qty, extra = divmod(qty_today, plan.n_teams)
                    for order, team_id in enumerate(plan.team_ids):
                        team_qty = base_qty + (1 if order < extra else 0)
                        buckets.append((plan.item_id, team_id, day, team_qty))
                    qty_left -= qty_today
                plan.start = start
                plan.end = end
                plan.scheduled = True
                last_end_by_type[plan.type_id] = end
            elif plan.remaining == 0:
                # Selesai (Pre-System): mulai = selesai, rantai tetap berlanjut.
                plan.start = start
                plan.end = start
                plan.scheduled = True
                last_end_by_type[plan.type_id] = start
            else:
                # Item bermasalah (D10): sisa > 0 tanpa tim aktif. Tanpa bucket,
                # tanpa tanggal selesai, dan tidak menggeser rantai estafet.
                plan.start = None
                plan.end = None
                plan.scheduled = False
    return buckets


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
        item.duration_workdays = plan.dur_rem
        item.effort_mh = plan.effort
        item.installed_effort_mh = plan.installed_effort
        item.weight_percentage = plan.weight
        item.installed_weight_percentage = plan.installed_weight
        item.planned_weight_percentage = plan.planned_weight
        item.estimated_end_date = plan.end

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
]
