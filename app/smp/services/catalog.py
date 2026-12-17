from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from smp.models import (
    ProjectSettings,
    ScopeWorkItem,
    Team,
    WorkItemTeamAssignment,
    WorkItemType,
)
from smp.services.engine import recalculate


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
    work_days: str

    @property
    def work_days_label(self) -> str:
        labels = ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")
        return ", ".join(
            label for label, flag in zip(labels, self.work_days) if flag == "1"
        ) or "-"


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
            work_days=t.work_days or "1111110",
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


def _clean_text(value: str) -> str:
    return " ".join(value.split())


def _validate_team(
    s: Session,
    code: str,
    name: str,
    headcount: str,
    status: str,
    team_id: int | None,
    work_days: str = "1111110",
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
    if len(work_days) != 7 or set(work_days) - {"0", "1"}:
        errors["work_days"] = "Hari kerja tim tidak valid."
    elif "1" not in work_days:
        errors["work_days"] = "Pilih minimal satu hari kerja."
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
    work_days: str = "1111110",
) -> None:
    _require_unlocked(s)
    code = _clean_text(code).upper()
    name = _clean_text(name)
    errors = _validate_team(s, code, name, headcount, status, team_id, work_days)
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
    team.work_days = work_days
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
            {"team": "Tim masih ditugaskan ke item pekerjaan."}
        )
    s.delete(team)
    s.flush()
    recalculate(s)
    s.commit()


def _validate_type(
    s: Session, code: str, name: str, uom: str, type_id: int | None
) -> dict[str, str]:
    errors: dict[str, str] = {}
    if not name:
        errors["name"] = "Nama jenis item pekerjaan wajib diisi."
    elif len(name) > 120:
        errors["name"] = "Nama jenis item pekerjaan maksimal 120 karakter."
    if not code:
        errors["code"] = "Kode unik item wajib diisi."
    elif len(code) > 40:
        errors["code"] = "Kode unik item maksimal 40 karakter."
    elif s.scalar(
        select(WorkItemType.id).where(
            func.lower(WorkItemType.code) == code.lower(),
            WorkItemType.id != (type_id or 0),
        )
    ):
        errors["code"] = "Kode unik item sudah dipakai. Gunakan kode lain."
    if not uom:
        errors["uom"] = "Satuan ukur wajib diisi."
    elif len(uom) > 24:
        errors["uom"] = "Satuan ukur maksimal 24 karakter."
    return errors


def save_type(s: Session, *, type_id: int | None, code: str, name: str, uom: str) -> int:
    _require_unlocked(s)
    name = _clean_text(name)
    uom = _clean_text(uom)
    code = _clean_text(code).upper()
    errors = _validate_type(s, code, name, uom, type_id)
    if errors:
        raise CatalogValidationError(errors)
    item = s.get(WorkItemType, type_id) if type_id else None
    if item is None:
        if type_id is not None:
            raise LookupError("jenis item pekerjaan tidak ditemukan")
        item = WorkItemType()
        s.add(item)
    item.code = code
    item.name = name
    item.default_uom = uom
    try:
        s.commit()
    except IntegrityError as exc:
        s.rollback()
        if not any(key in str(exc.orig) for key in ("work_item_types.code", "uq_work_item_types_code_ci")):
            raise
        raise CatalogValidationError({"code": "Kode unik item sudah dipakai. Gunakan kode lain."}) from exc
    return item.id


def delete_type(s: Session, type_id: int) -> None:
    _require_unlocked(s)
    item = s.get(WorkItemType, type_id)
    if item is None:
        raise LookupError("jenis item pekerjaan tidak ditemukan")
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
            {"type": "Jenis item pekerjaan masih dipakai di cakupan atau menjadi spesialisasi tim."}
        )
    total = s.scalar(select(func.count(WorkItemType.id)))
    if (total or 0) <= 1:
        raise CatalogValidationError(
            {"type": "Minimal satu jenis item pekerjaan harus tersedia."}
        )
    s.delete(item)
    s.commit()
