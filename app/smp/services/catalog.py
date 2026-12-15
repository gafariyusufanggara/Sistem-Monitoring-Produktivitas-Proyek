from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from smp.models import (
    ProjectSettings,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import recalculate

TYPE_CODE_PREFIX = "WT-"
TYPE_CODE_PATTERN = re.compile(r"^WT-(\d+)$")


class CatalogLockedError(Exception):
    pass


class CatalogValidationError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("validasi katalog gagal")
        self.errors = errors


@dataclass(frozen=True)
class TeamRow:
    id: int
    code: str
    name: str
    headcount: int
    status: str
    primary_type_id: int | None
    primary_type_name: str
    allocation_count: int


@dataclass(frozen=True)
class TypeRow:
    id: int
    code: str
    name: str
    uom: str
    item_count: int
    qty_total: int
    team_count: int


def is_locked(s: Session) -> bool:
    value = s.scalar(
        select(ProjectSettings.is_baseline_locked).where(ProjectSettings.id == 1)
    )
    return bool(value)


def _require_unlocked(s: Session) -> None:
    if is_locked(s):
        raise CatalogLockedError


def team_rows(s: Session) -> list[TeamRow]:
    types = {t.id: t.name for t in s.scalars(select(WorkItemType))}
    allocations = dict(
        s.execute(
            select(
                WorkItemTeamAssignment.team_id,
                func.count(WorkItemTeamAssignment.id),
            ).group_by(WorkItemTeamAssignment.team_id)
        ).all()
    )
    teams = s.scalars(select(Team).order_by(func.lower(Team.code), Team.id)).all()
    return [
        TeamRow(
            id=t.id,
            code=t.code,
            name=t.name,
            headcount=t.headcount,
            status=t.status,
            primary_type_id=t.primary_work_item_type_id,
            primary_type_name=types.get(t.primary_work_item_type_id or 0, ""),
            allocation_count=int(allocations.get(t.id, 0)),
        )
        for t in teams
    ]


def type_rows(s: Session) -> list[TypeRow]:
    usage = {
        type_id: (int(items), int(qty))
        for type_id, items, qty in s.execute(
            select(
                ScopeWorkItem.work_item_type_id,
                func.count(ScopeWorkItem.id),
                func.coalesce(func.sum(ScopeWorkItem.qty_target), 0),
            ).group_by(ScopeWorkItem.work_item_type_id)
        ).all()
    }
    types = s.scalars(
        select(WorkItemType).order_by(func.lower(WorkItemType.code), WorkItemType.id)
    ).all()
    team_usage = dict(
        s.execute(
            select(Team.primary_work_item_type_id, func.count(Team.id))
            .where(Team.primary_work_item_type_id.is_not(None))
            .group_by(Team.primary_work_item_type_id)
        ).all()
    )
    return [
        TypeRow(
            id=w.id,
            code=w.code,
            name=w.name,
            uom=w.default_uom,
            item_count=usage.get(w.id, (0, 0))[0],
            qty_total=usage.get(w.id, (0, 0))[1],
            team_count=int(team_usage.get(w.id, 0)),
        )
        for w in types
    ]


def type_options(s: Session) -> list[WorkItemType]:
    return list(
        s.scalars(select(WorkItemType).order_by(func.lower(WorkItemType.name)))
    )


def next_type_code(s: Session) -> str:
    highest = 0
    for code in s.scalars(select(WorkItemType.code)):
        match = TYPE_CODE_PATTERN.match(code or "")
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{TYPE_CODE_PREFIX}{highest + 1:02d}"


def _clean_text(value: str) -> str:
    return " ".join(value.split())


def _validate_team(
    s: Session,
    code: str,
    name: str,
    headcount: str,
    status: str,
    team_id: int | None,
) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not code:
        errors["code"] = "Kode tim wajib diisi."
    elif len(code) > 40:
        errors["code"] = "Kode tim maksimal 40 karakter."
    elif s.scalar(
        select(Team.id).where(
            func.lower(Team.code) == code.lower(),
            Team.id != (team_id or 0),
        )
    ):
        errors["code"] = "Kode tim sudah dipakai. Gunakan kode lain."
    if not name:
        errors["name"] = "Nama tim wajib diisi."
    elif len(name) > 120:
        errors["name"] = "Nama tim maksimal 120 karakter."
    try:
        people = int(headcount)
    except (TypeError, ValueError):
        people = 0
    if people < 1:
        errors["headcount"] = "Jumlah personel minimal 1 orang."
    if status not in {"ACTIVE", "INACTIVE"}:
        errors["status"] = "Status tim tidak dikenal."
    return errors


def save_team(
    s: Session,
    *,
    team_id: int | None,
    code: str,
    name: str,
    headcount: str,
    primary_type_id: str,
    status: str,
) -> None:
    _require_unlocked(s)
    code = _clean_text(code).upper()
    name = _clean_text(name)
    errors = _validate_team(s, code, name, headcount, status, team_id)
    if errors:
        raise CatalogValidationError(errors)
    type_id: int | None = None
    if primary_type_id:
        try:
            type_id = int(primary_type_id)
        except ValueError:
            type_id = None
        if type_id is not None and s.get(WorkItemType, type_id) is None:
            type_id = None
    team = s.get(Team, team_id) if team_id else None
    if team is None:
        team = Team()
        s.add(team)
    team.code = code
    team.name = name
    team.headcount = int(headcount)
    team.primary_work_item_type_id = type_id
    team.status = status
    s.flush()
    recalculate(s)
    s.commit()


def delete_team(s: Session, team_id: int) -> None:
    _require_unlocked(s)
    team = s.get(Team, team_id)
    if team is None:
        raise LookupError("tim tidak ditemukan")
    used = s.scalar(
        select(func.count(WorkItemTeamAssignment.id)).where(
            WorkItemTeamAssignment.team_id == team_id
        )
    )
    if used:
        raise CatalogValidationError(
            {"team": "Tim masih dialokasikan ke item pekerjaan. Lepaskan alokasi sebelum menghapus."}
        )
    s.delete(team)
    s.flush()
    recalculate(s)
    s.commit()


def _validate_type(
    s: Session, name: str, uom: str, type_id: int | None
) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not name:
        errors["name"] = "Nama jenis item wajib diisi."
    elif len(name) > 120:
        errors["name"] = "Nama jenis item maksimal 120 karakter."
    elif s.scalar(
        select(WorkItemType.id).where(
            func.lower(WorkItemType.name) == name.lower(),
            WorkItemType.id != (type_id or 0),
        )
    ):
        errors["name"] = "Nama jenis item sudah ada. Gunakan nama lain."
    if not uom:
        errors["uom"] = "Satuan wajib diisi."
    elif len(uom) > 24:
        errors["uom"] = "Satuan maksimal 24 karakter."
    return errors


def save_type(s: Session, *, type_id: int | None, name: str, uom: str) -> None:
    _require_unlocked(s)
    name = _clean_text(name)
    uom = _clean_text(uom)
    errors = _validate_type(s, name, uom, type_id)
    if errors:
        raise CatalogValidationError(errors)
    item = s.get(WorkItemType, type_id) if type_id else None
    if item is None:
        item = WorkItemType(code=next_type_code(s))
        s.add(item)
    item.name = name
    item.default_uom = uom
    s.commit()


def delete_type(s: Session, type_id: int) -> None:
    _require_unlocked(s)
    item = s.get(WorkItemType, type_id)
    if item is None:
        raise LookupError("jenis item tidak ditemukan")
    used_by_item = s.scalar(
        select(func.count(ScopeWorkItem.id)).where(
            ScopeWorkItem.work_item_type_id == type_id
        )
    )
    used_by_team = s.scalar(
        select(func.count(Team.id)).where(Team.primary_work_item_type_id == type_id)
    )
    if used_by_item or used_by_team:
        raise CatalogValidationError(
            {"type": "Jenis item masih dipakai tim atau item pekerjaan. Lepaskan pemakaian sebelum menghapus."}
        )
    total = s.scalar(select(func.count(WorkItemType.id)))
    if (total or 0) <= 1:
        raise CatalogValidationError(
            {"type": "Minimal satu jenis item harus tersedia."}
        )
    s.delete(item)
    s.commit()
