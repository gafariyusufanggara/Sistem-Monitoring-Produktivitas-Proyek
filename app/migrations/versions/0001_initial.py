"""initial schema: 13 tables, ADMIN role, project settings row

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-03
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _ts() -> sa.Column:
    return sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def _upd() -> sa.Column:
    return sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("description", sa.String(), nullable=True),
        _ts(),
        _upd(),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("is_active", sa.Integer(), nullable=False, server_default="1"),
        _ts(),
        _upd(),
        sa.CheckConstraint("is_active IN (0, 1)", name="ck_users_is_active"),
    )
    op.create_index("uq_users_email_ci", "users", [sa.text("lower(email)")], unique=True)

    op.create_table(
        "permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("description", sa.String(), nullable=True),
        _ts(),
        _upd(),
    )
    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "permission_id",
            sa.Integer(),
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_pair"),
    )

    op.create_table(
        "project_settings",
        sa.Column("id", sa.Integer(), primary_key=True, server_default="1"),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("default_start_date", sa.Date(), nullable=True),
        sa.Column("is_baseline_locked", sa.Integer(), nullable=False, server_default="0"),
        _ts(),
        _upd(),
        sa.CheckConstraint("id = 1", name="ck_project_settings_singleton"),
        sa.CheckConstraint("is_baseline_locked IN (0, 1)", name="ck_project_settings_locked"),
    )

    op.create_table(
        "facility_areas",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        _ts(),
        _upd(),
    )
    op.create_table(
        "scopes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "facility_area_id",
            sa.Integer(),
            sa.ForeignKey("facility_areas.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence_order", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("name", sa.String(), nullable=False),
        _ts(),
        _upd(),
        sa.UniqueConstraint("facility_area_id", "sequence_order", name="uq_scopes_area_sequence"),
        sa.CheckConstraint("sequence_order >= 1", name="ck_scopes_sequence_min"),
    )

    op.create_table(
        "work_item_types",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(), nullable=False, unique=True),
        sa.Column("name", sa.String(), nullable=False, unique=True),
        sa.Column("default_uom", sa.String(), nullable=False),
        _ts(),
        _upd(),
    )

    op.create_table(
        "teams",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("headcount", sa.Integer(), nullable=False),
        sa.Column(
            "primary_work_item_type_id",
            sa.Integer(),
            sa.ForeignKey("work_item_types.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("status", sa.String(), nullable=False, server_default="ACTIVE"),
        _ts(),
        _upd(),
        sa.CheckConstraint("headcount >= 1", name="ck_teams_headcount"),
        sa.CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_teams_status"),
    )
    op.create_index("uq_teams_code_ci", "teams", [sa.text("lower(code)")], unique=True)

    op.create_table(
        "scope_work_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("scope_id", sa.Integer(), sa.ForeignKey("scopes.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "work_item_type_id",
            sa.Integer(),
            sa.ForeignKey("work_item_types.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("qty_target", sa.Integer(), nullable=False),
        sa.Column("installed_to_date", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("daily_plan_per_team", sa.Integer(), nullable=False),
        sa.Column("planned_start_date", sa.Date(), nullable=False),
        sa.Column("is_start_date_overridden", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("remaining_qty", sa.Integer(), nullable=False),
        sa.Column("duration_full_workdays", sa.Integer(), nullable=False),
        sa.Column("duration_workdays", sa.Integer(), nullable=False),
        sa.Column("effort_mh", sa.Integer(), nullable=False),
        sa.Column("installed_effort_mh", sa.Integer(), nullable=False),
        sa.Column("weight_percentage", sa.Integer(), nullable=False),
        sa.Column("installed_weight_percentage", sa.Integer(), nullable=False),
        sa.Column("planned_weight_percentage", sa.Integer(), nullable=False),
        sa.Column("estimated_end_date", sa.Date(), nullable=True),
        _ts(),
        _upd(),
        sa.UniqueConstraint("scope_id", "work_item_type_id", name="uq_scope_work_items_pair"),
        sa.CheckConstraint("qty_target > 0", name="ck_swi_qty_target"),
        sa.CheckConstraint(
            "installed_to_date >= 0 AND installed_to_date <= qty_target", name="ck_swi_installed"
        ),
        sa.CheckConstraint("daily_plan_per_team > 0", name="ck_swi_daily_plan"),
        sa.CheckConstraint("is_start_date_overridden IN (0, 1)", name="ck_swi_override"),
        sa.CheckConstraint("remaining_qty >= 0", name="ck_swi_remaining"),
        sa.CheckConstraint("duration_full_workdays >= 0", name="ck_swi_dur_full"),
        sa.CheckConstraint("duration_workdays >= 0", name="ck_swi_dur"),
        sa.CheckConstraint("effort_mh >= 0", name="ck_swi_effort"),
        sa.CheckConstraint("installed_effort_mh >= 0", name="ck_swi_installed_effort"),
    )

    op.create_table(
        "work_item_team_assignments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "scope_work_item_id",
            sa.Integer(),
            sa.ForeignKey("scope_work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False),
        sa.UniqueConstraint("scope_work_item_id", "team_id", name="uq_wita_pair"),
    )
    op.create_index("ix_wita_team_id", "work_item_team_assignments", ["team_id"])

    op.create_table(
        "daily_plan_buckets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "scope_work_item_id",
            sa.Integer(),
            sa.ForeignKey("scope_work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("plan_date", sa.Date(), nullable=False),
        sa.Column("planned_qty", sa.Integer(), nullable=False),
        sa.Column("planned_effort_mh", sa.Integer(), nullable=False, server_default="8"),
        sa.Column("planned_weight_percentage", sa.Integer(), nullable=False),
        sa.UniqueConstraint("scope_work_item_id", "team_id", "plan_date", name="uq_bucket_triple"),
        sa.CheckConstraint("planned_qty >= 0", name="ck_bucket_qty"),
        sa.CheckConstraint("planned_effort_mh > 0", name="ck_bucket_effort"),
    )
    op.create_index("ix_bucket_plan_date", "daily_plan_buckets", ["plan_date"])
    op.create_index("ix_bucket_team_date", "daily_plan_buckets", ["team_id", "plan_date"])

    op.create_table(
        "project_calendar_exceptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("calendar_date", sa.Date(), nullable=False, unique=True),
        sa.Column("day_type", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        _ts(),
        _upd(),
        sa.CheckConstraint(
            "day_type IN ('INACTIVE_SATURDAY', 'NATIONAL_HOLIDAY')", name="ck_calexc_day_type"
        ),
    )

    now = datetime.now(UTC)
    op.bulk_insert(
        sa.table(
            "roles",
            sa.column("name", sa.String),
            sa.column("description", sa.String),
            sa.column("created_at", sa.DateTime(timezone=True)),
            sa.column("updated_at", sa.DateTime(timezone=True)),
        ),
        [{"name": "ADMIN", "description": "Akses penuh", "created_at": now, "updated_at": now}],
    )


def downgrade() -> None:
    for name in (
        "project_calendar_exceptions",
        "daily_plan_buckets",
        "work_item_team_assignments",
        "scope_work_items",
        "teams",
        "work_item_types",
        "scopes",
        "facility_areas",
        "project_settings",
        "role_permissions",
        "permissions",
        "users",
        "roles",
    ):
        op.drop_table(name)
