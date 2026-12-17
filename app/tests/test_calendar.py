from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pytest
from flask import Flask
from flask.testing import FlaskClient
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
from smp.services.calendar import (
    INACTIVE_SATURDAY,
    NATIONAL_HOLIDAY,
    calendar_year_range,
    is_working_day,
    next_working_day,
    save_holiday,
)
from smp.services.engine import recalculate

PASSWORD = "rahasia-panjang-1"
EMAIL = "admin@example.test"


@pytest.fixture()
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Flask:
    monkeypatch.setenv("SMP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    return create_app()


@pytest.fixture()
def client(app: Flask) -> FlaskClient:
    client = app.test_client()
    token = _csrf(client.get("/setup").get_data(as_text=True))
    resp = client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": "Proyek Uji",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    assert resp.status_code == 302
    login_token = _csrf(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={"csrf_token": login_token, "email": EMAIL, "password": PASSWORD},
    )
    assert resp.status_code == 302
    return client


def _csrf(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match, "csrf token tidak ditemukan"
    return match.group(1)


def _token(client: FlaskClient) -> str:
    return _csrf(client.get("/calendar").get_data(as_text=True))


def _post_holiday(
    client: FlaskClient, day: str, description: str = "Hari Uji"
):
    return client.post(
        "/calendar/holidays",
        data={
            "csrf_token": _token(client),
            "year": "2026",
            "date": day,
            "description": description,
        },
    )


def _rows(app: Flask) -> list[ProjectCalendarException]:
    with Session(app.extensions["smp_engine"]) as s:
        return list(s.scalars(select(ProjectCalendarException)))


def test_sunday_is_not_working_day() -> None:
    assert is_working_day(date(2026, 1, 4)) is False


def test_saturday_is_working_by_default() -> None:
    assert is_working_day(date(2026, 1, 3)) is True


def test_inactive_saturday_is_not_working_day() -> None:
    exceptions = {date(2026, 1, 3): INACTIVE_SATURDAY}
    assert is_working_day(date(2026, 1, 3), exceptions) is False


def test_national_holiday_is_not_working_day() -> None:
    exceptions = {date(2026, 8, 17): NATIONAL_HOLIDAY}
    assert is_working_day(date(2026, 8, 17), exceptions) is False


def test_next_working_day_skips_inactive_saturday() -> None:
    exceptions = {
        date(2026, 1, 3): INACTIVE_SATURDAY,
        date(2026, 1, 4): NATIONAL_HOLIDAY,
    }
    assert next_working_day(date(2026, 1, 2), exceptions) == date(2026, 1, 5)


def test_next_working_day_finds_monday_after_sunday() -> None:
    assert next_working_day(date(2026, 1, 4)) == date(2026, 1, 5)


def test_year_range_widens_with_current_year() -> None:
    assert calendar_year_range(date(2024, 6, 1)) == (2024, 2027)
    assert calendar_year_range(date(2030, 6, 1)) == (2025, 2030)


def test_calendar_requires_login(app: Flask) -> None:
    client = app.test_client()
    token = _csrf(client.get("/setup").get_data(as_text=True))
    client.post(
        "/setup",
        data={
            "csrf_token": token,
            "project_name": "Proyek Uji",
            "email": EMAIL,
            "password": PASSWORD,
        },
    )
    resp = client.get("/calendar")
    assert resp.status_code == 302
    assert "/login" in resp.headers["Location"]


def test_calendar_page_renders_twelve_months(client: FlaskClient) -> None:
    html = client.get("/calendar").get_data(as_text=True)
    assert html.count('class="card calendar-month"') == 12
    assert "Kalender Kerja" in html
    assert "Januari" in html
    assert "Desember" in html


def test_calendar_year_switch_is_progressive(client: FlaskClient) -> None:
    """Ganti tahun tanpa reload: filter tetap formulir GET, penukar dimuat."""
    html = client.get("/calendar").get_data(as_text=True)
    assert "data-year-select" in html
    assert '<noscript><button' in html
    assert 'aria-describedby="calendarYearHelp"' in html
    assert 'id="calendarApplyYear"' not in html
    assert 'onchange=' not in html
    legend = re.search(r'<ul class="work-calendar-legend"[^>]*>(.*?)</ul>', html, re.DOTALL)
    assert legend is not None
    assert legend[1].count(">L</span>") == 1
    assert ">L</span><span>Hari libur" in legend[1]
    assert 'scope="col"' in html
    assert "js/calendar.js" in html
    assert "js/swapper.js" in html


def test_invalid_year_is_clamped(client: FlaskClient) -> None:
    _, last = calendar_year_range()
    html = client.get("/calendar?year=2099").get_data(as_text=True)
    assert f'<option value="{last}" selected>' in html


def test_create_holiday(app: Flask, client: FlaskClient) -> None:
    resp = _post_holiday(client, "2026-08-17", "Hari Kemerdekaan RI")
    assert resp.status_code == 302
    rows = _rows(app)
    assert len(rows) == 1
    assert rows[0].calendar_date == date(2026, 8, 17)
    assert rows[0].day_type == NATIONAL_HOLIDAY
    html = client.get("/calendar").get_data(as_text=True)
    assert "Hari Kemerdekaan RI" in html


def test_sunday_holiday_is_rejected(app: Flask, client: FlaskClient) -> None:
    resp = _post_holiday(client, "2026-01-04")
    assert resp.status_code == 400
    assert "Minggu sudah libur" in resp.get_data(as_text=True)
    assert _rows(app) == []


def test_duplicate_holiday_is_rejected(app: Flask, client: FlaskClient) -> None:
    assert _post_holiday(client, "2026-08-17").status_code == 302
    resp = _post_holiday(client, "2026-08-17")
    assert resp.status_code == 400
    assert "sudah terdaftar sebagai hari libur" in resp.get_data(as_text=True)
    assert len(_rows(app)) == 1


def test_holiday_description_is_required(app: Flask, client: FlaskClient) -> None:
    resp = _post_holiday(client, "2026-08-17", "")
    assert resp.status_code == 400
    assert "Masukkan nama hari libur" in resp.get_data(as_text=True)
    assert _rows(app) == []


def test_calendar_lists_year_holidays(client: FlaskClient) -> None:
    assert _post_holiday(client, "2026-08-17", "Hari Kemerdekaan RI").status_code == 302
    html = client.get("/calendar?year=2026").get_data(as_text=True)
    assert "Hari libur 2026" in html
    assert 'data-holiday-list-delete' in html
    assert 'aria-label="Hapus Hari Kemerdekaan RI, 17 Agustus 2026"' in html
    assert 'data-delete-url="/calendar/holidays/2026-08-17/delete"' in html
    assert re.search(r'data-date="2026-08-17"[^>]*>(?:(?!</button>).)*>L</small>', html, re.DOTALL)
    assert '>H</small>' not in html
    assert "libur nasional" not in html.lower()
    assert 'data-holiday-list-delete' not in client.get("/calendar?year=2025").get_data(as_text=True)
    assert 'datetime="2026-08-17"' in html
    assert "17 Agustus" in html


def test_calendar_holiday_list_empty_state(client: FlaskClient) -> None:
    html = client.get("/calendar?year=2025").get_data(as_text=True)
    assert "Hari libur 2025" in html
    assert "Belum ada hari libur yang dicatat." in html


def test_toggle_saturday(app: Flask, client: FlaskClient) -> None:
    token = _token(client)
    resp = client.post(
        "/calendar/saturdays/2026-01-03",
        data={"csrf_token": token, "year": "2026"},
    )
    assert resp.status_code == 302
    rows = _rows(app)
    assert len(rows) == 1
    assert rows[0].day_type == INACTIVE_SATURDAY
    html = client.get("/calendar?year=2026").get_data(as_text=True)
    assert "calendar-saturday-off" in html
    resp = client.post(
        "/calendar/saturdays/2026-01-03",
        data={"csrf_token": _token(client), "year": "2026"},
    )
    assert resp.status_code == 302
    assert _rows(app) == []


def test_saturday_confirmation_sets_explicit_state(app: Flask, client: FlaskClient) -> None:
    day = "2026-01-03"
    for off in ("1", "1", "0", "0"):
        response = client.post(
            f"/calendar/saturdays/{day}",
            data={"csrf_token": _token(client), "year": "2026", "off": off},
        )
        assert response.status_code == 302
        assert [row.day_type for row in _rows(app)] == (
            [INACTIVE_SATURDAY] if off == "1" else []
        )


def test_invalid_holiday_date_shows_both_field_errors(client: FlaskClient) -> None:
    response = _post_holiday(client, "", " ")
    assert response.status_code == 400
    html = response.get_data(as_text=True)
    assert "Pilih tanggal libur yang valid." in html
    assert "Masukkan nama hari libur." in html


def test_holiday_description_edit_does_not_recalculate(
    client: FlaskClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    day = "2026-08-17"
    assert _post_holiday(client, day).status_code == 302

    def unexpected_recalculation(_: Session) -> None:
        pytest.fail("Mengganti nama tidak mengubah jadwal")

    monkeypatch.setattr("smp.services.calendar._recalculate", unexpected_recalculation)
    response = client.post(
        f"/calendar/holidays/{day}",
        data={"csrf_token": _token(client), "year": "2026", "date": day,
              "description": "Nama baru"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "Nama baru" in response.get_data(as_text=True)


def test_toggle_non_saturday_is_rejected(app: Flask, client: FlaskClient) -> None:
    resp = client.post(
        "/calendar/saturdays/2026-01-05",
        data={"csrf_token": _token(client), "year": "2026"},
    )
    assert resp.status_code == 400
    assert "Hanya hari Sabtu" in resp.get_data(as_text=True)
    assert _rows(app) == []


def test_toggle_sunday_is_rejected(app: Flask, client: FlaskClient) -> None:
    resp = client.post(
        "/calendar/saturdays/2026-01-04",
        data={"csrf_token": _token(client), "year": "2026"},
    )
    assert resp.status_code == 400
    assert "Hanya hari Sabtu" in resp.get_data(as_text=True)
    assert _rows(app) == []


def test_toggle_out_of_range_saturday_is_rejected(
    app: Flask, client: FlaskClient
) -> None:
    _, last = calendar_year_range()
    day = date(last + 3, 1, 1)
    while day.weekday() != 5:
        day = day.replace(day=day.day + 1)
    resp = client.post(
        f"/calendar/saturdays/{day.isoformat()}",
        data={"csrf_token": _token(client), "year": "2026"},
    )
    assert resp.status_code == 400
    assert "Pilih tanggal antara tahun" in resp.get_data(as_text=True)
    assert _rows(app) == []


def test_locked_baseline_blocks_calendar_changes(
    app: Flask, client: FlaskClient
) -> None:
    with Session(app.extensions["smp_engine"]) as s:
        settings = s.scalar(select(ProjectSettings).where(ProjectSettings.id == 1))
        assert settings is not None
        settings.is_baseline_locked = 1
        s.commit()
    resp = _post_holiday(client, "2026-08-17")
    assert resp.status_code == 409
    assert "Baseline terkunci" in resp.get_data(as_text=True)
    assert _rows(app) == []
    html = client.get("/calendar").get_data(as_text=True)
    assert "Baseline terkunci" in html


def test_locked_baseline_hides_list_delete_and_rejects_post(
    app: Flask, client: FlaskClient
) -> None:
    assert _post_holiday(client, "2026-08-17").status_code == 302
    token = _token(client)
    with Session(app.extensions["smp_engine"]) as s:
        settings = s.get(ProjectSettings, 1)
        assert settings is not None
        settings.is_baseline_locked = 1
        s.commit()
    html = client.get("/calendar?year=2026").get_data(as_text=True)
    assert 'datetime="2026-08-17"' in html
    assert 'data-holiday-list-delete' not in html
    response = client.post(
        "/calendar/holidays/2026-08-17/delete", data={"csrf_token": token, "year": "2026"}
    )
    assert response.status_code == 409
    assert len(_rows(app)) == 1


def test_update_holiday(app: Flask, client: FlaskClient) -> None:
    assert _post_holiday(client, "2026-08-17", "Hari Lama").status_code == 302
    resp = client.post(
        "/calendar/holidays/2026-08-17",
        data={
            "csrf_token": _token(client),
            "year": "2026",
            "date": "2026-08-18",
            "description": "Hari Baru",
        },
    )
    assert resp.status_code == 302
    rows = _rows(app)
    assert len(rows) == 1
    assert rows[0].calendar_date == date(2026, 8, 18)
    assert rows[0].description == "Hari Baru"


def test_delete_holiday(app: Flask, client: FlaskClient) -> None:
    assert _post_holiday(client, "2026-08-17").status_code == 302
    resp = client.post(
        "/calendar/holidays/2026-08-17/delete",
        data={"csrf_token": _token(client), "year": "2026"},
    )
    assert resp.status_code == 302
    assert _rows(app) == []


def test_post_without_csrf_is_rejected(app: Flask, client: FlaskClient) -> None:
    resp = client.post(
        "/calendar/holidays",
        data={"date": "2026-08-17", "description": "Hari Uji"},
    )
    assert resp.status_code == 400
    assert _rows(app) == []


def test_holiday_recalculates_plan(app: Flask) -> None:
    """Hari libur baru harus menggeser bucket dan menjaga total qty (PRD §8.1)."""
    with Session(app.extensions["smp_engine"]) as s:
        s.add(
            ProjectSettings(
                id=1, name="Proyek Uji", default_start_date=date(2026, 1, 5)
            )
        )
        wtype = WorkItemType(code="WT-01", name="Support", default_uom="Unit")
        team = Team(code="SUP-01", name="Tim Support", headcount=6, status="ACTIVE")
        area = FacilityArea(code="AREA-01", name="Area 1")
        s.add_all([wtype, team, area])
        s.flush()
        scope = Scope(
            facility_area_id=area.id, sequence_order=1, code="SC-01", name="Cakupan 1"
        )
        s.add(scope)
        s.flush()
        item = ScopeWorkItem(
            scope_id=scope.id,
            work_item_type_id=wtype.id,
            qty_target=100_000,
            installed_to_date=0,
            daily_plan_per_team=6_000,
            planned_start_date=date(2026, 1, 5),
            is_start_date_overridden=0,
            remaining_qty=0,
            duration_full_workdays=0,
            duration_workdays=0,
            effort_mh=0,
            installed_effort_mh=0,
            weight_percentage=0,
            installed_weight_percentage=0,
            planned_weight_percentage=0,
        )
        s.add(item)
        s.flush()
        s.add(WorkItemTeamAssignment(scope_work_item_id=item.id, team_id=team.id))
        s.commit()
        recalculate(s)
        s.commit()

        before = [
            b.plan_date
            for b in s.scalars(
                select(DailyPlanBucket).where(
                    DailyPlanBucket.scope_work_item_id == item.id
                )
            )
        ]
        save_holiday(s, original=None, day="2026-01-14", description="Libur uji")
        buckets = list(
            s.scalars(
                select(DailyPlanBucket).where(
                    DailyPlanBucket.scope_work_item_id == item.id
                )
            )
        )

    assert date(2026, 1, 14) in before
    assert date(2026, 1, 14) not in {b.plan_date for b in buckets}
    assert sum(b.planned_qty for b in buckets) == 100_000
    assert max(b.plan_date for b in buckets) > max(before)
