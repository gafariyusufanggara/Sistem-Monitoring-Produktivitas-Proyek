from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError

from smp.services.migrations import alembic_config


def test_migration_preserves_references_and_rejects_lossy_downgrade(
    tmp_path: Path,
) -> None:
    url = f"sqlite:///{(tmp_path / 'migration.db').as_posix()}"
    config = alembic_config(url)
    command.upgrade(config, "0003_timeline")
    engine = create_engine(url)
    with engine.begin() as conn:
        for sql in (
            (
                "INSERT INTO work_item_types (id, code, name, default_uom) "
                "VALUES (12, 'WT-01', 'Support', 'Unit')"
            ),
            (
                "INSERT INTO teams (id, code, name, headcount, primary_work_item_type_id) "
                "VALUES (1, 'T-01', 'Tim', 3, 12)"
            ),
            "INSERT INTO facility_areas (id, code, name) VALUES (1, 'A-01', 'Area')",
            (
                "INSERT INTO scopes (id, facility_area_id, sequence_order, code, name) "
                "VALUES (1, 1, 1, 'S-01', 'Cakupan')"
            ),
            (
                "INSERT INTO scope_work_items (scope_id, work_item_type_id, qty_target, "
                "daily_plan_per_team, planned_start_date, remaining_qty, duration_full_workdays, "
                "duration_workdays, effort_mh, installed_effort_mh, weight_percentage, "
                "installed_weight_percentage, planned_weight_percentage) "
                "VALUES (1, 12, 1, 1, '2026-12-16', 1, 1, 1, 8, 0, 100, 0, 0)"
            ),
        ):
            conn.exec_driver_sql(sql)

    command.upgrade(config, "0004_item_type_code")
    with engine.begin() as conn:
        assert (
            conn.exec_driver_sql(
                "SELECT code FROM work_item_types WHERE id = 12"
            ).scalar()
            == "WT-01"
        )
        assert (
            conn.exec_driver_sql("SELECT primary_work_item_type_id FROM teams").scalar()
            == 12
        )
        assert (
            conn.exec_driver_sql(
                "SELECT work_item_type_id FROM scope_work_items"
            ).scalar()
            == 12
        )
        assert not conn.exec_driver_sql("PRAGMA foreign_key_check").all()
        conn.exec_driver_sql(
            "INSERT INTO work_item_types (code, name, default_uom) VALUES ('WT-02', 'Support', 'Unit')"
        )
        with pytest.raises(IntegrityError):
            conn.exec_driver_sql(
                "INSERT INTO work_item_types (code, name, default_uom) VALUES ('wt-01', 'Lain', 'Unit')"
            )

    with pytest.raises(RuntimeError, match="nama jenis item duplikat"):
        command.downgrade(config, "0003_timeline")
    with engine.begin() as conn:
        assert (
            conn.exec_driver_sql("SELECT version_num FROM alembic_version").scalar()
            == "0004_item_type_code"
        )
        assert (
            conn.exec_driver_sql("SELECT COUNT(*) FROM work_item_types").scalar() == 2
        )
        conn.exec_driver_sql("DELETE FROM work_item_types WHERE code = 'WT-02'")
    command.downgrade(config, "0003_timeline")
    with engine.connect() as conn:
        assert (
            conn.exec_driver_sql("SELECT primary_work_item_type_id FROM teams").scalar()
            == 12
        )
        assert (
            conn.exec_driver_sql(
                "SELECT work_item_type_id FROM scope_work_items"
            ).scalar()
            == 12
        )
        assert not conn.exec_driver_sql("PRAGMA foreign_key_check").all()
    engine.dispose()


def test_assignment_date_migration_preserves_legacy_allocations(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'team-dates.db').as_posix()}"
    config = alembic_config(url)
    command.upgrade(config, "0004_item_type_code")
    engine = create_engine(url)
    with engine.begin() as conn:
        for sql in (
            "INSERT INTO work_item_types (id, code, name, default_uom) VALUES (1, 'P', 'Pipa', 'm')",
            "INSERT INTO teams (id, code, name, headcount) VALUES (1, 'A', 'Tim A', 3)",
            "INSERT INTO facility_areas (id, code, name) VALUES (1, 'A', 'Area')",
            "INSERT INTO scopes (id, facility_area_id, sequence_order, code, name) VALUES (1, 1, 1, 'S', 'Cakupan')",
            ("INSERT INTO scope_work_items (id, scope_id, work_item_type_id, qty_target, "
            "daily_plan_per_team, planned_start_date, remaining_qty, duration_full_workdays, "
            "duration_workdays, effort_mh, installed_effort_mh, weight_percentage, "
            "installed_weight_percentage, planned_weight_percentage) "
            "VALUES (1, 1, 1, 1, 1, '2026-12-16', 1, 1, 1, 8, 0, 100, 0, 0)"),
            ("INSERT INTO work_item_team_assignments (id, scope_work_item_id, team_id, daily_plan) "
            "VALUES (7, 1, 1, 5)"),
        ):
            conn.exec_driver_sql(sql)
    command.upgrade(config, "head")
    with engine.begin() as conn:
        assert conn.exec_driver_sql(
            "SELECT id, daily_plan, planned_start_date, planned_end_date FROM work_item_team_assignments"
        ).one() == (7, 5, None, None)
        with pytest.raises(IntegrityError):
            conn.exec_driver_sql(
                "UPDATE work_item_team_assignments SET planned_start_date='2026-12-19', planned_end_date='2026-12-18'"
            )
        conn.exec_driver_sql("UPDATE work_item_team_assignments SET planned_end_date='2026-12-19'")
    with pytest.raises(RuntimeError, match="discard team assignment dates"):
        command.downgrade(config, "0004_item_type_code")
    with engine.begin() as conn:
        assert conn.exec_driver_sql("SELECT planned_end_date FROM work_item_team_assignments").scalar() == "2026-12-19"
        assert not conn.exec_driver_sql("PRAGMA foreign_key_check").all()
        conn.exec_driver_sql("UPDATE work_item_team_assignments SET planned_end_date=NULL")
    command.downgrade(config, "0004_item_type_code")
    with engine.connect() as conn:
        assert conn.exec_driver_sql("SELECT id, daily_plan FROM work_item_team_assignments").one() == (7, 5)
    engine.dispose()
