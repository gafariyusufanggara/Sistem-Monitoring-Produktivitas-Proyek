from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from smp.models import ProjectCalendarException, ProjectSettings

INACTIVE_SATURDAY = "INACTIVE_SATURDAY"
NATIONAL_HOLIDAY = "NATIONAL_HOLIDAY"
MONTH_NAMES = (
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
)
WEEKDAY_LABELS = ("Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min")
BASE_FIRST_YEAR = 2025
BASE_LAST_YEAR = 2027


class CalendarLockedError(Exception):
    pass


class CalendarValidationError(Exception):
    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("validasi kalender gagal")
        self.errors = errors


@dataclass(frozen=True)
class CalendarDay:
    day: int
    iso: str
    status: str
    mark: str
    label: str
    date_text: str
    action: str
    description: str


@dataclass(frozen=True)
class HolidayRow:
    iso: str
    label: str
    description: str


@dataclass(frozen=True)
class CalendarMonth:
    index: int
    name: str
    work_days: int
    lead: int
    days: list[CalendarDay]
    holidays: list[HolidayRow]


def calendar_year_range(today: date | None = None) -> tuple[int, int]:
    current = (today or date.today()).year
    return min(BASE_FIRST_YEAR, current), max(BASE_LAST_YEAR, current)


def clamp_year(year: int, today: date | None = None) -> int:
    first, last = calendar_year_range(today)
    return max(first, min(last, year))


def is_working_day(
    day: date, exceptions: Mapping[date, str] | None = None
) -> bool:
    if day.weekday() == 6:
        return False
    day_type = (exceptions or {}).get(day)
    if day_type == NATIONAL_HOLIDAY:
        return False
    return not (day.weekday() == 5 and day_type == INACTIVE_SATURDAY)


def next_working_day(
    day: date,
    exceptions: Mapping[date, str] | None = None,
    *,
    include_self: bool = False,
) -> date:
    cursor = day if include_self else day + timedelta(days=1)
    for _ in range(3660):
        if is_working_day(cursor, exceptions):
            return cursor
        cursor += timedelta(days=1)
    raise ValueError("hari kerja berikutnya tidak ditemukan")


def is_locked(s: Session) -> bool:
    value = s.scalar(
        select(ProjectSettings.is_baseline_locked).where(ProjectSettings.id == 1)
    )
    return bool(value)


def _require_unlocked(s: Session) -> None:
    if is_locked(s):
        raise CalendarLockedError


def _format_date(day: date) -> str:
    return f"{day.day} {MONTH_NAMES[day.month - 1]} {day.year}"


def _year_exceptions(s: Session, year: int) -> dict[date, ProjectCalendarException]:
    """Peta ``tanggal -> baris ORM`` untuk satu tahun.

    Catatan kontrak: nilai di sini adalah **objek** ``ProjectCalendarException``
    (dipakai ``calendar_months`` yang membaca ``.day_type``/``.description``).
    Untuk fungsi murni :func:`is_working_day` / :func:`next_working_day`, ubah
    dulu ke peta ``tanggal -> day_type`` (str), seperti yang dilakukan mesin
    baseline di ``smp/services/engine.py`` (``_load_exceptions``).
    """
    rows = s.scalars(
        select(ProjectCalendarException).where(
            ProjectCalendarException.calendar_date.between(
                date(year, 1, 1), date(year, 12, 31)
            )
        )
    )
    return {row.calendar_date: row for row in rows}


def _days_in_month(year: int, month: int) -> int:
    next_month = date(year + (month == 12), month % 12 + 1, 1)
    return (next_month - timedelta(days=1)).day


def calendar_months(s: Session, year: int) -> list[CalendarMonth]:
    exceptions = _year_exceptions(s, year)
    day_types = {day: row.day_type for day, row in exceptions.items()}
    months: list[CalendarMonth] = []
    for month in range(1, 13):
        first = date(year, month, 1)
        days: list[CalendarDay] = []
        holidays: list[HolidayRow] = []
        work_days = 0
        for day_number in range(1, _days_in_month(year, month) + 1):
            current = date(year, month, day_number)
            exception = exceptions.get(current)
            description = (exception.description or "") if exception else ""
            holiday = exception is not None and exception.day_type == NATIONAL_HOLIDAY
            saturday_off = (
                current.weekday() == 5
                and exception is not None
                and exception.day_type == INACTIVE_SATURDAY
            )
            if is_working_day(current, day_types):
                work_days += 1
            if holiday:
                status = "holiday"
                mark = "L"
                action = "holiday"
                label = f"{_format_date(current)}, Hari libur"
                if description:
                    label = f"{label}, {description}"
                holidays.append(
                    HolidayRow(
                        iso=current.isoformat(),
                        label=f"{current.day} {MONTH_NAMES[month - 1]}",
                        description=description or "Hari libur",
                    )
                )
            elif current.weekday() == 6:
                status = "off"
                mark = ""
                action = ""
                label = f"{_format_date(current)}, Minggu libur permanen"
            elif saturday_off:
                status = "saturday-off"
                mark = "L"
                action = "saturday"
                label = f"{_format_date(current)}, Sabtu libur"
            elif current.weekday() == 5:
                status = "sat-work"
                mark = "K"
                action = "saturday"
                label = f"{_format_date(current)}, Sabtu kerja"
            else:
                status = "regular"
                mark = ""
                action = ""
                label = f"{_format_date(current)}, Hari kerja"
            days.append(
                CalendarDay(
                    day=day_number,
                    iso=current.isoformat(),
                    status=status,
                    mark=mark,
                    label=label,
                    date_text=_format_date(current),
                    action=action,
                    description=description,
                )
            )
        months.append(
            CalendarMonth(
                index=month,
                name=MONTH_NAMES[month - 1],
                work_days=work_days,
                lead=first.weekday(),
                days=days,
                holidays=holidays,
            )
        )
    return months


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise CalendarValidationError(
            {"date": "Pilih tanggal libur yang valid."}
        ) from exc


def _recalculate(s: Session) -> None:
    # Impor lokal: engine mengimpor calendar.next_working_day (siklus modul).
    from smp.services.engine import recalculate

    recalculate(s)


def save_holiday(
    s: Session, *, original: str | None, day: str, description: str
) -> date:
    _require_unlocked(s)
    description = " ".join(description.split())
    errors: dict[str, str] = {}
    if not description:
        errors["description"] = "Masukkan nama hari libur."
    elif len(description) > 120:
        errors["description"] = "Nama hari libur maksimal 120 karakter."
    try:
        target = _parse_date(day)
    except CalendarValidationError as exc:
        raise CalendarValidationError({**exc.errors, **errors}) from exc
    first, last = calendar_year_range()
    if not first <= target.year <= last:
        errors["date"] = f"Pilih tanggal antara tahun {first} dan {last}."
    elif target.weekday() == 6:
        errors["date"] = "Minggu sudah libur. Pilih tanggal lain."
    if not errors:
        original_date = _parse_date(original) if original else None
        existing = s.scalar(
            select(ProjectCalendarException).where(
                ProjectCalendarException.calendar_date == target
            )
        )
        if existing is not None and existing.calendar_date != original_date:
            if existing.day_type == INACTIVE_SATURDAY:
                errors["date"] = "Tanggal ini sudah diliburkan sebagai Sabtu."
            else:
                errors["date"] = "Tanggal ini sudah terdaftar sebagai hari libur."
    if errors:
        raise CalendarValidationError(errors)
    row = (
        s.scalar(
            select(ProjectCalendarException).where(
                ProjectCalendarException.calendar_date == original_date
            )
        )
        if original_date
        else None
    )
    if original_date and (row is None or row.day_type != NATIONAL_HOLIDAY):
        raise LookupError("hari libur tidak ditemukan")
    if row is not None and original_date == target:
        row.description = description
        s.commit()
        return target
    if row is None:
        row = ProjectCalendarException()
        s.add(row)
    row.calendar_date = target
    row.day_type = NATIONAL_HOLIDAY
    row.description = description
    s.flush()
    _recalculate(s)
    s.commit()
    return target


def delete_holiday(s: Session, day: str) -> None:
    _require_unlocked(s)
    target = _parse_date(day)
    row = s.scalar(
        select(ProjectCalendarException).where(
            ProjectCalendarException.calendar_date == target,
            ProjectCalendarException.day_type == NATIONAL_HOLIDAY,
        )
    )
    if row is None:
        raise LookupError("hari libur tidak ditemukan")
    s.delete(row)
    s.flush()
    _recalculate(s)
    s.commit()


def toggle_saturday(s: Session, day: str, *, off: bool | None = None) -> bool:
    _require_unlocked(s)
    target = _parse_date(day)
    first, last = calendar_year_range()
    if not first <= target.year <= last:
        raise CalendarValidationError(
            {"date": f"Pilih tanggal antara tahun {first} dan {last}."}
        )
    if target.weekday() != 5:
        raise CalendarValidationError(
            {"date": "Hanya hari Sabtu yang dapat diubah."}
        )
    query = select(ProjectCalendarException).where(
        ProjectCalendarException.calendar_date == target
    )
    row = s.scalar(query)
    if row is not None and row.day_type == NATIONAL_HOLIDAY:
        raise CalendarValidationError(
            {"date": "Tanggal ini sudah ditandai sebagai hari libur."}
        )
    # POST lama tidak mengirim status tujuan; UI baru menetapkannya secara eksplisit.
    if off is None:
        off = row is None
    if off == (row is not None):
        return off
    if row is not None:
        s.delete(row)
        s.flush()
    else:
        s.add(
            ProjectCalendarException(
                calendar_date=target,
                day_type=INACTIVE_SATURDAY,
                description="Sabtu diliburkan",
            )
        )
        try:
            s.flush()
        except IntegrityError:
            # Tab lain dapat menyimpan pengecualian untuk tanggal yang sama.
            s.rollback()
            winner = s.scalar(query)
            if winner is None:
                raise
            if winner.day_type == NATIONAL_HOLIDAY:
                raise CalendarValidationError(
                    {"date": "Tanggal ini sudah ditandai sebagai hari libur."}
                ) from None
            if winner.day_type != INACTIVE_SATURDAY:
                raise
            return True
    _recalculate(s)
    s.commit()
    return off
