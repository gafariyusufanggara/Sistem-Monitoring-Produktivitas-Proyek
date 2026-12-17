"""Realisasi harian per tim (P2).

Satu entri = satu tim mengerjakan satu item pada satu tanggal dengan volume
tertentu. ``ScopeWorkItem.installed_to_date`` tetap menjadi volume cut-off
(opening); volume terpasang efektif dihitung mesin sebagai cut-off + Σ entri.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from smp.models import (
    DailyProgress,
    Scope,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import recalculate
from smp.services.planning import PlanningValidationError, format_scaled, to_scaled

QTY_SCALE = 1_000


@dataclass(frozen=True)
class EntryRow:
    id: int
    item_id: int
    item_label: str
    scope_label: str
    team_name: str
    day: date
    qty: int
    note: str


@dataclass(frozen=True)
class ItemChoice:
    id: int
    label: str
    uom: str
    remaining: int
    team_ids: list[int]


@dataclass(frozen=True)
class TeamChoice:
    id: int
    name: str


@dataclass(frozen=True)
class ItemProgressRow:
    item_id: int
    label: str
    uom: str
    target: int
    cutoff: int
    actual: int
    remaining: int
    pct: float
    end: date | None


@dataclass
class DailyProgressView:
    entries: list[EntryRow]
    items: list[ItemChoice]
    teams: list[TeamChoice]
    summary: list[ItemProgressRow]
    today: date
    total_actual: int
    total_entries: int


def _item_labels(s: Session) -> tuple[dict[int, Scope], dict[int, WorkItemType]]:
    scopes = {row.id: row for row in s.scalars(select(Scope))}
    types = {row.id: row for row in s.scalars(select(WorkItemType))}
    return scopes, types


def _label(scope: Scope | None, wtype: WorkItemType | None) -> str:
    scope_part = scope.code if scope else "SC-?"
    type_part = wtype.name if wtype else "?"
    return f"{scope_part} · {type_part}"


def progress_input_view(s: Session, *, today: date | None = None) -> DailyProgressView:
    today = today or date.today()
    scopes, types = _item_labels(s)
    teams = {
        row.id: row
        for row in s.scalars(select(Team).order_by(Team.name))
        if row.status == "ACTIVE"
    }
    items = list(s.scalars(select(ScopeWorkItem).order_by(ScopeWorkItem.id)))
    item_by_id = {item.id: item for item in items}
    assignments: dict[int, list[int]] = {}
    for row in s.scalars(
        select(WorkItemTeamAssignment).order_by(WorkItemTeamAssignment.team_id)
    ):
        assignments.setdefault(row.scope_work_item_id, []).append(row.team_id)

    actual: dict[int, int] = {
        item_id: int(total or 0)
        for item_id, total in s.execute(
            select(
                DailyProgress.scope_work_item_id, func.sum(DailyProgress.qty)
            ).group_by(DailyProgress.scope_work_item_id)
        )
    }

    choices: list[ItemChoice] = []
    summary: list[ItemProgressRow] = []
    for item in items:
        scope = scopes.get(item.scope_id)
        wtype = types.get(item.work_item_type_id)
        label = _label(scope, wtype)
        installed = min(item.qty_target, item.installed_to_date + actual.get(item.id, 0))
        pct = round(installed / item.qty_target * 100, 2) if item.qty_target else 0.0
        summary.append(
            ItemProgressRow(
                item_id=item.id,
                label=label,
                uom=wtype.default_uom if wtype else "",
                target=item.qty_target,
                cutoff=item.installed_to_date,
                actual=actual.get(item.id, 0),
                remaining=max(0, item.qty_target - installed),
                pct=pct,
                end=item.estimated_end_date,
            )
        )
        if item.remaining_qty > 0:
            choices.append(
                ItemChoice(
                    id=item.id,
                    label=label,
                    uom=wtype.default_uom if wtype else "",
                    remaining=item.remaining_qty,
                    team_ids=[
                        tid
                        for tid in assignments.get(item.id, [])
                        if tid in teams
                    ],
                )
            )

    entries: list[EntryRow] = []
    for entry in s.scalars(
        select(DailyProgress)
        .order_by(DailyProgress.progress_date.desc(), DailyProgress.id.desc())
        .limit(80)
    ):
        entry_item = item_by_id.get(entry.scope_work_item_id)
        scope = scopes.get(entry_item.scope_id) if entry_item else None
        wtype = types.get(entry_item.work_item_type_id) if entry_item else None
        entries.append(
            EntryRow(
                id=entry.id,
                item_id=entry.scope_work_item_id,
                item_label=_label(scope, wtype),
                scope_label=scope.name if scope else "-",
                team_name=teams[entry.team_id].name if entry.team_id in teams else "-",
                day=entry.progress_date,
                qty=entry.qty,
                note=entry.note or "",
            )
        )

    return DailyProgressView(
        entries=entries,
        items=choices,
        teams=[
            TeamChoice(id=team.id, name=team.name)
            for team in sorted(teams.values(), key=lambda t: t.name.lower())
        ],
        summary=summary,
        today=today,
        total_actual=sum(actual.values()),
        total_entries=int(s.scalar(select(func.count(DailyProgress.id))) or 0),
    )


def save_entry(
    s: Session,
    *,
    item_id: int,
    team_id: int,
    day: date,
    qty: str,
    note: str = "",
) -> None:
    """Tambah realisasi harian; entri ganda untuk tim+tanggal yang sama diubah."""
    item = s.get(ScopeWorkItem, item_id)
    team = s.get(Team, team_id)
    errors: dict[str, str] = {}
    scaled = to_scaled(qty)
    if item is None:
        errors["item"] = "Pilih item pekerjaan."
    if team is None or team.status != "ACTIVE":
        errors["team"] = "Pilih tim aktif."
    if scaled is None or scaled <= 0:
        errors["qty"] = "Volume realisasi harus lebih dari 0."
    if item is not None and team is not None:
        assigned = s.scalar(
            select(WorkItemTeamAssignment).where(
                WorkItemTeamAssignment.scope_work_item_id == item.id,
                WorkItemTeamAssignment.team_id == team.id,
            )
        )
        if assigned is None:
            errors["team"] = "Tim ini tidak dialokasikan ke item tersebut."
    if errors:
        raise PlanningValidationError(errors)
    assert item is not None and team is not None

    existing_actual = int(
        s.scalar(
            select(func.sum(DailyProgress.qty)).where(
                DailyProgress.scope_work_item_id == item_id
            )
        )
        or 0
    )
    installed = item.installed_to_date + existing_actual
    if scaled is not None and installed + scaled > item.qty_target:
        sisa = max(0, item.qty_target - installed)
        raise PlanningValidationError(
            {
                "qty": (
                    "Volume melebihi sisa item "
                    f"({format_scaled(sisa)} {item.work_item_type.default_uom if item.work_item_type else ''})."
                )
            }
        )

    entry = s.scalar(
        select(DailyProgress).where(
            DailyProgress.scope_work_item_id == item_id,
            DailyProgress.team_id == team_id,
            DailyProgress.progress_date == day,
        )
    )
    if entry is None:
        entry = DailyProgress(
            scope_work_item_id=item_id,
            team_id=team_id,
            progress_date=day,
            qty=scaled or 0,
            note=note or None,
        )
        s.add(entry)
    else:
        entry.qty = scaled or 0
        entry.note = note or None
    s.flush()
    recalculate(s)
    s.commit()


def delete_entry(s: Session, entry_id: int) -> None:
    entry = s.get(DailyProgress, entry_id)
    if entry is None:
        raise LookupError("realisasi tidak ditemukan")
    s.delete(entry)
    s.flush()
    recalculate(s)
    s.commit()


def parse_day(value: str) -> date | None:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return None


__all__ = [
    "DailyProgressView",
    "EntryRow",
    "ItemChoice",
    "ItemProgressRow",
    "TeamChoice",
    "delete_entry",
    "parse_day",
    "progress_input_view",
    "save_entry",
]
