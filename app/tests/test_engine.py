"""Uji mesin baseline (F05): AC1–AC5, AC7, distribusi multi-tim, rollback.

Mesin murni: tidak butuh login. Fixture membuat aplikasi dengan basis data
sementara (migrasi berjalan), lalu tiap uji menyemai entitas dan memanggil
``recalculate``.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from flask import Flask
from sqlalchemy import select
from sqlalchemy.orm import Session

from smp import create_app
from smp.models import (
    DailyPlanBucket,
    FacilityArea,
    ProjectCalendarException,
    ProjectSettings,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import WEIGHT_SCALE, recalculate


@pytest.fixture()
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return create_app()


def _session(app: Flask) -> Session:
    return Session(app.extensions["smp_engine"])


def _settings(s: Session, default_start: date | None = None) -> None:
    s.add(ProjectSettings(id=1, name="Proyek Uji", default_start_date=default_start))


def _type(s: Session, name: str, uom: str = "Unit") -> WorkItemType:
    obj = WorkItemType(code=f"WT-{name[:2].upper()}", name=name, default_uom=uom)
    s.add(obj)
    s.flush()
    return obj


def _team(s: Session, code: str, status: str = "ACTIVE") -> Team:
    obj = Team(code=code, name=f"Tim {code}", headcount=6, status=status)
    s.add(obj)
    s.flush()
    return obj


def _area(s: Session, code: str = "AREA-01", name: str = "Area 1") -> FacilityArea:
    obj = FacilityArea(code=code, name=name)
    s.add(obj)
    s.flush()
    return obj


def _scope(
    s: Session, area: FacilityArea, sequence: int, code: str
) -> Scope:
    obj = Scope(
        facility_area_id=area.id, sequence_order=sequence, code=code, name=code
    )
    s.add(obj)
    s.flush()
    return obj


def _item(
    s: Session,
    scope: Scope,
    wtype: WorkItemType,
    *,
    qty: int,
    installed: int = 0,
    daily: int,
    start: date,
    overridden: bool = False,
    teams: list[Team] | None = None,
) -> ScopeWorkItem:
    item = ScopeWorkItem(
        scope_id=scope.id,
        work_item_type_id=wtype.id,
        qty_target=qty,
        installed_to_date=installed,
        daily_plan_per_team=daily,
        planned_start_date=start,
        is_start_date_overridden=1 if overridden else 0,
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
    s.flush()
    for team in teams or []:
        s.add(WorkItemTeamAssignment(scope_work_item_id=item.id, team_id=team.id))
    s.flush()
    return item


def _item_by_id(s: Session, item_id: int) -> ScopeWorkItem:
    obj = s.get(ScopeWorkItem, item_id)
    assert obj is not None
    return obj


def _buckets_for(s: Session, item_id: int) -> list[DailyPlanBucket]:
    return list(
        s.scalars(
            select(DailyPlanBucket)
            .where(DailyPlanBucket.scope_work_item_id == item_id)
            .order_by(DailyPlanBucket.plan_date, DailyPlanBucket.team_id)
        )
    )


# --------------------------------------------------------------------------
# AC1 — vektor bobot PRD §8.1: Support 136 MH 58,62% / Welding 96 MH 41,38%
# --------------------------------------------------------------------------
def test_ac1_weight_vector(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        t_sup = _team(s, "SUP-01")
        t_wld = _team(s, "WLD-01")
        wt_sup = _type(s, "Support")
        wt_wld = _type(s, "Welding", "Joint")
        # Support: 100 unit / 6 per tim / 1 tim -> 17 hari -> 136 MH
        sup = _item(
            s, scope, wt_sup, qty=100_000, daily=6_000,
            start=date(2026, 1, 5), teams=[t_sup],
        )
        # Welding: 60 joint / 5 per tim / 1 tim -> 12 hari -> 96 MH
        wld = _item(
            s, scope, wt_wld, qty=60_000, daily=5_000,
            start=date(2026, 1, 5), teams=[t_wld],
        )
        s.commit()

        result = recalculate(s)
        s.commit()

        assert result.total_effort_mh == 232
        sup = _item_by_id(s, sup.id)
        wld = _item_by_id(s, wld.id)
        assert sup.effort_mh == 136
        assert wld.effort_mh == 96
        # 58,62% dan 41,38% saat ditampilkan 2 desimal
        assert round(sup.weight_percentage / 1e6, 2) == 58.62
        assert round(wld.weight_percentage / 1e6, 2) == 41.38
        assert sup.weight_percentage + wld.weight_percentage == WEIGHT_SCALE


# --------------------------------------------------------------------------
# AC2 — Sisa Qty = 0 -> durasi 0, Selesai (Pre-System), bobot 0% (tanpa tim)
# --------------------------------------------------------------------------
def test_ac2_zero_remaining_is_complete(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        wt = _type(s, "Support")
        item = _item(
            s, scope, wt, qty=100_000, installed=100_000, daily=6_000,
            start=date(2026, 1, 5), teams=[],
        )
        s.commit()

        recalculate(s)
        s.commit()

        item = _item_by_id(s, item.id)
        assert item.remaining_qty == 0
        assert item.duration_workdays == 0
        assert item.effort_mh == 0
        assert item.weight_percentage == 0
        assert item.estimated_end_date == date(2026, 1, 5)  # mulai = selesai
        assert _buckets_for(s, item.id) == []


# --------------------------------------------------------------------------
# AC3 — tanggal melewati Minggu, Sabtu libur, dan Libur Nasional
# --------------------------------------------------------------------------
def test_ac3_dates_skip_weekend_and_holidays(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        team = _team(s, "SUP-01")
        wt = _type(s, "Support")
        # 2026-08-14 adalah Jumat. 2026-08-17 (Senin) libur nasional.
        # 2026-08-15 (Sabtu) diliburkan. 2026-08-16 Minggu.
        # Jadi hari kerja: Jum 14, Sel 18, Rab 19 ... (durasi 3 hari).
        s.add(
            ProjectCalendarException(
                calendar_date=date(2026, 8, 17),
                day_type="NATIONAL_HOLIDAY",
                description="Kemerdekaan",
            )
        )
        s.add(
            ProjectCalendarException(
                calendar_date=date(2026, 8, 15),
                day_type="INACTIVE_SATURDAY",
                description="Sabtu libur",
            )
        )
        # 18 unit / 6 per hari / 1 tim -> 3 hari kerja
        item = _item(
            s, scope, wt, qty=18_000, daily=6_000,
            start=date(2026, 8, 14), teams=[team],
        )
        s.commit()

        recalculate(s)
        s.commit()

        item = _item_by_id(s, item.id)
        assert item.duration_workdays == 3
        # Jum 14, Senin 17 libur, Selasa 18, Rabu 19
        assert item.estimated_end_date == date(2026, 8, 19)
        dates = [b.plan_date for b in _buckets_for(s, item.id)]
        assert dates == [date(2026, 8, 14), date(2026, 8, 18), date(2026, 8, 19)]


# --------------------------------------------------------------------------
# AC4 — estafet: item sejenis urutan ke-2+ mulai setelah item sebelumnya selesai,
#        dengan skip logic untuk cakupan tanpa jenis itu.
# --------------------------------------------------------------------------
def test_ac4_relay_and_skip_logic(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        sc1 = _scope(s, area, 1, "SC-01")
        sc2 = _scope(s, area, 2, "SC-02")  # tanpa jenis Support (skip)
        sc3 = _scope(s, area, 3, "SC-03")
        team = _team(s, "SUP-01")
        wt_sup = _type(s, "Support")
        wt_wld = _type(s, "Welding", "Joint")

        # sc1 Support: 18/6/1 -> 3 hari mulai Jum 2026-08-14 -> selesai Rab 19? pakai tanpa libur:
        first = _item(
            s, sc1, wt_sup, qty=18_000, daily=6_000,
            start=date(2026, 8, 14), teams=[team],
        )
        # sc2 hanya Welding (Support dilewati)
        _item(
            s, sc2, wt_wld, qty=10_000, daily=5_000,
            start=date(2026, 8, 14), teams=[_team(s, "WLD-01")],
        )
        # sc3 Support: estafet dari sc1 (skip sc2 karena tak punya Support)
        third = _item(
            s, sc3, wt_sup, qty=12_000, daily=6_000,
            start=date(2026, 8, 14), teams=[team],
        )
        s.commit()

        recalculate(s)
        s.commit()

        first = _item_by_id(s, first.id)
        third = _item_by_id(s, third.id)
        # first: Jum14, Sen18, Sel19 (17 Agu? tidak ada libur di uji ini) ->
        # tanpa pengecualian: Jum14, Sab15(kerja), Sen17? -> urut hari kerja.
        # Lebih aman: cek third.start = hari kerja pertama setelah first.end.
        from smp.services.calendar import next_working_day

        assert third.planned_start_date == date(2026, 8, 14)  # input manual
        expected_start = next_working_day(first.estimated_end_date)  # type: ignore[arg-type]
        assert _buckets_for(s, third.id)[0].plan_date == expected_start
        assert expected_start > first.estimated_end_date  # type: ignore[operator]


# --------------------------------------------------------------------------
# AC5 — Last-Day Capping: total bucket = Sisa Qty; vektor prototipe WI_1 370.
# --------------------------------------------------------------------------
def test_ac5_last_day_capping(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        team = _team(s, "SUP-01")
        wt = _type(s, "Support")
        # WI_1 prototipe: qty 390, terpasang 20 -> sisa 370; 6/tim -> 62 hari
        item = _item(
            s, scope, wt, qty=390_000, installed=20_000, daily=6_000,
            start=date(2026, 1, 5), teams=[team],
        )
        s.commit()

        recalculate(s)
        s.commit()

        item = _item_by_id(s, item.id)
        assert item.remaining_qty == 370_000
        assert item.duration_workdays == 62
        buckets = _buckets_for(s, item.id)
        assert sum(b.planned_qty for b in buckets) == 370_000
        assert buckets[-1].planned_qty == 4_000  # 61 x 6 + 4 = 370


# --------------------------------------------------------------------------
# AC7 — mengubah tim / rencana produksi / qty target mengembalikan total 100%.
# --------------------------------------------------------------------------
def test_ac7_total_weight_stays_full(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        wt = _type(s, "Support")
        team_a = _team(s, "SUP-01")
        team_b = _team(s, "SUP-02")
        item = _item(
            s, scope, wt, qty=100_000, daily=6_000,
            start=date(2026, 1, 5), teams=[team_a],
        )
        s.commit()

        def total_weight() -> int:
            recalculate(s)
            s.commit()
            rows = list(s.scalars(select(ScopeWorkItem)))
            return sum(r.weight_percentage for r in rows)

        assert total_weight() == WEIGHT_SCALE

        # tambah tim
        s.add(WorkItemTeamAssignment(scope_work_item_id=item.id, team_id=team_b.id))
        s.commit()
        assert total_weight() == WEIGHT_SCALE

        # ubah rencana produksi
        item = _item_by_id(s, item.id)
        item.daily_plan_per_team = 9_000
        s.commit()
        assert total_weight() == WEIGHT_SCALE

        # ubah qty target
        item = _item_by_id(s, item.id)
        item.qty_target = 240_000
        s.commit()
        assert total_weight() == WEIGHT_SCALE


# --------------------------------------------------------------------------
# Distribusi sisa hari terakhir merata ke tim, sisa ke tim urutan lebih awal.
# --------------------------------------------------------------------------
def test_multi_team_last_day_distribution(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        wt = _type(s, "Support")
        t1 = _team(s, "SUP-01")
        t2 = _team(s, "SUP-02")
        # 2 tim x 5/hari = 10/hari; sisa 13,001 -> 2 hari.
        # Hari terakhir 3,001 dibagi: tim urutan awal dapat sisa lebih.
        item = _item(
            s, scope, wt, qty=13_001, daily=5_000,
            start=date(2026, 1, 5), teams=[t1, t2],
        )
        s.commit()

        recalculate(s)
        s.commit()

        item = _item_by_id(s, item.id)
        assert item.duration_workdays == 2
        buckets = _buckets_for(s, item.id)
        by_date: dict[date, list[DailyPlanBucket]] = {}
        for b in buckets:
            by_date.setdefault(b.plan_date, []).append(b)
        last_day = max(by_date)
        # bucket terurut team_id; t1 lebih dulu dan menerima sisa pembagian.
        last_by_team = {
            b.team_id: b.planned_qty for b in by_date[last_day]
        }
        assert sum(b.planned_qty for b in buckets) == 13_001
        assert last_by_team[t1.id] == 1_501
        assert last_by_team[t2.id] == 1_500


# --------------------------------------------------------------------------
# Item bermasalah (D10): sisa > 0 tanpa tim aktif -> tanpa bucket, tidak geser.
# --------------------------------------------------------------------------
def test_problem_item_has_no_bucket(app: Flask) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        wt = _type(s, "Support")
        inactive = _team(s, "SUP-99", status="INACTIVE")
        item = _item(
            s, scope, wt, qty=100_000, daily=6_000,
            start=date(2026, 1, 5), teams=[inactive],
        )
        s.commit()

        recalculate(s)
        s.commit()

        item = _item_by_id(s, item.id)
        assert item.remaining_qty == 100_000
        assert item.estimated_end_date is None
        assert _buckets_for(s, item.id) == []


# --------------------------------------------------------------------------
# Rollback (FR9): kegagalan di tengah hitung ulang mengembalikan keadaan semula.
# --------------------------------------------------------------------------
def test_rollback_restores_state(app: Flask, monkeypatch: pytest.MonkeyPatch) -> None:
    with _session(app) as s:
        _settings(s)
        area = _area(s)
        scope = _scope(s, area, 1, "SC-01")
        team = _team(s, "SUP-01")
        wt = _type(s, "Support")
        item = _item(
            s, scope, wt, qty=100_000, daily=6_000,
            start=date(2026, 1, 5), teams=[team],
        )
        s.commit()
        item_id = item.id

        # Jalankan sekali agar ada hasil & bucket tersimpan.
        recalculate(s)
        s.commit()
        before = _item_by_id(s, item_id)
        before_weight = before.weight_percentage
        before_buckets = len(_buckets_for(s, item_id))
        assert before_weight > 0 and before_buckets > 0

        # Ubah masukan, lalu paksa galat di tengah penulisan bucket.
        item = _item_by_id(s, item_id)
        item.qty_target = 240_000
        s.flush()

        import smp.services.engine as engine_mod

        def boom(*_a, **_k):  # type: ignore[no-untyped-def]
            raise RuntimeError("gagal di tengah")

        monkeypatch.setattr(engine_mod, "_insert_buckets", boom)
        with pytest.raises(RuntimeError):
            engine_mod.recalculate(s)
        monkeypatch.undo()

        # Setelah rollback: masukan & hasil kembali ke keadaan ter-commit.
        s.expire_all()
        after = _item_by_id(s, item_id)
        assert after.qty_target == 100_000  # perubahan masukan dibatalkan
        assert after.weight_percentage == before_weight
        assert len(_buckets_for(s, item_id)) == before_buckets
