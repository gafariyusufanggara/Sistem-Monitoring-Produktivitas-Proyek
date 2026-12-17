"""Data contoh Perencanaan (F06) untuk demo/dev lokal.

Memakai layanan katalog dan perencanaan yang sudah ada, sehingga bobot, bucket
harian, dan rantai estafet dihitung mesin baseline persis seperti input manual.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from smp.models import FacilityArea, Team, WorkItemType
from smp.services.catalog import save_team, save_type
from smp.services.planning import save_area, save_item, save_scope


class SeedSkipped(Exception):
    """Basis data sudah berisi area; seed tidak dijalankan ulang."""


@dataclass(frozen=True)
class _Item:
    type_name: str
    qty: str
    installed: str
    daily: str
    teams: tuple[str, ...]
    start: str = ""


TYPES: tuple[tuple[str, str], ...] = (
    ("Pipe Support", "Unit"),
    ("Pipe Welding", "Joint"),
    ("Painting", "m²"),
    ("Hydrotest", "Line"),
)

TEAMS: tuple[tuple[str, str, int, str], ...] = (
    ("SUP-01", "Tim Support 01", 6, "Pipe Support"),
    ("WLD-A", "Tim Welding A", 8, "Pipe Welding"),
    ("COAT-A", "Tim Coating A", 5, "Painting"),
    ("HT-01", "Tim Hydrotest 01", 4, "Hydrotest"),
)

AREAS: tuple[tuple[str, str], ...] = (
    ("On Plot - Barat", "Stasiun metering, regulating & scrubber sisi barat"),
    ("Off Plot - Barat", "Jalur pipa transmisi KP 0+000 s.d. KP 2+000"),
)

# (area, cakupan, item) — cakupan ke-2 sengaja tanpa tanggal mulai agar estafet.
SCOPES: tuple[tuple[str, str, tuple[_Item, ...]], ...] = (
    (
        "On Plot - Barat",
        "Main Header Barat",
        (
            _Item("Pipe Support", "390", "20", "6", ("SUP-01",), "2026-01-05"),
            _Item("Pipe Welding", "330", "20", "5", ("WLD-A",), "2026-01-05"),
            _Item("Painting", "3900", "200", "60", ("COAT-A",), "2026-01-05"),
            _Item("Hydrotest", "5", "0", "1", ("HT-01",), "2026-01-05"),
        ),
    ),
    (
        "On Plot - Barat",
        "CTI-01",
        (
            _Item("Pipe Support", "390", "20", "6", ("SUP-01",)),
            _Item("Pipe Welding", "330", "20", "5", ("WLD-A",)),
            _Item("Painting", "3900", "200", "60", ("COAT-A",)),
        ),
    ),
    (
        "Off Plot - Barat",
        "Jalur Pipa KP 0+000 - KP 2+000",
        (
            _Item("Pipe Support", "390", "20", "6", ("SUP-01",), "2026-06-01"),
            _Item("Pipe Welding", "330", "20", "5", ("WLD-A",), "2026-06-01"),
            _Item("Painting", "3900", "200", "60", ("COAT-A",), "2026-06-01"),
        ),
    ),
    (
        "Off Plot - Barat",
        "Pig Launcher Barat",
        (
            _Item("Pipe Welding", "330", "20", "5", ("WLD-A",)),
            _Item("Painting", "3900", "200", "60", ("COAT-A",)),
        ),
    ),
)


def seed_demo(s: Session) -> dict[str, int]:
    if s.scalar(select(FacilityArea.id).limit(1)) is not None:
        raise SeedSkipped

    type_ids: dict[str, int] = {}
    existing_codes = set(s.scalars(select(WorkItemType.code)))
    code_number = 0
    for name, uom in TYPES:
        while True:
            code_number += 1
            code = f"WT-{code_number:02d}"
            if code not in existing_codes:
                break
        type_ids[name] = save_type(s, type_id=None, code=code, name=name, uom=uom)

    for code, name, headcount, primary in TEAMS:
        save_team(
            s,
            team_id=None,
            code=code,
            name=name,
            headcount=str(headcount),
            primary_type_id=str(type_ids[primary]),
            status="ACTIVE",
        )
    team_ids = {t.code: t.id for t in s.scalars(select(Team))}

    area_ids: dict[str, int] = {}
    for name, description in AREAS:
        area_ids[name] = save_area(s, area_id=None, name=name, description=description)

    for area_name, scope_name, items in SCOPES:
        scope_id = save_scope(
            s,
            scope_id=None,
            area_id=area_ids[area_name],
            name=scope_name,
        )
        for item in items:
            save_item(
                s,
                item_id=None,
                scope_id=scope_id,
                type_id=type_ids[item.type_name],
                qty_target=item.qty,
                installed_to_date=item.installed,
                daily_plan_per_team=item.daily,
                team_ids=[team_ids[code] for code in item.teams],
                planned_start_date=item.start,
            )

    return {
        "area": len(area_ids),
        "scope": len(SCOPES),
        "item": sum(len(items) for _, _, items in SCOPES),
    }


__all__ = ["SeedSkipped", "seed_demo"]
