"""Model ORM — 13 tabel PRD §10 (BACKEND_SCHEMA.md §4)."""

from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utcnow,
        onupdate=_utcnow,
        server_default=func.now(),
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        Index("uq_users_email_ci", text("lower(email)"), unique=True),
        CheckConstraint("is_active IN (0, 1)", name="ck_users_is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String, nullable=False)
    password_hash: Mapped[str] = mapped_column(String, nullable=False)
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), nullable=False
    )
    is_active: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )

    role: Mapped[Role] = relationship(back_populates="users")


class Role(TimestampMixin, Base):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(String)

    users: Mapped[list[User]] = relationship(back_populates="role")


class Permission(TimestampMixin, Base):
    __tablename__ = "permissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    description: Mapped[str | None] = mapped_column(String)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_pair"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), nullable=False
    )
    permission_id: Mapped[int] = mapped_column(
        ForeignKey("permissions.id", ondelete="CASCADE"), nullable=False
    )


class ProjectSettings(TimestampMixin, Base):
    __tablename__ = "project_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_project_settings_singleton"),
        CheckConstraint(
            "is_baseline_locked IN (0, 1)", name="ck_project_settings_locked"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    name: Mapped[str] = mapped_column(String, nullable=False)
    default_start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_baseline_locked: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )


class FacilityArea(TimestampMixin, Base):
    __tablename__ = "facility_areas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String)

    scopes: Mapped[list[Scope]] = relationship(
        back_populates="facility_area", cascade="all, delete-orphan"
    )


class Scope(TimestampMixin, Base):
    __tablename__ = "scopes"
    __table_args__ = (
        UniqueConstraint(
            "facility_area_id", "sequence_order", name="uq_scopes_area_sequence"
        ),
        CheckConstraint("sequence_order >= 1", name="ck_scopes_sequence_min"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    facility_area_id: Mapped[int] = mapped_column(
        ForeignKey("facility_areas.id", ondelete="CASCADE"), nullable=False
    )
    sequence_order: Mapped[int] = mapped_column(Integer, nullable=False)
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String, nullable=False)

    facility_area: Mapped[FacilityArea] = relationship(back_populates="scopes")
    items: Mapped[list[ScopeWorkItem]] = relationship(
        back_populates="scope", cascade="all, delete-orphan"
    )


class WorkItemType(TimestampMixin, Base):
    __tablename__ = "work_item_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String, nullable=False, unique=True)
    default_uom: Mapped[str] = mapped_column(String, nullable=False)


class Team(TimestampMixin, Base):
    __tablename__ = "teams"
    __table_args__ = (
        Index("uq_teams_code_ci", text("lower(code)"), unique=True),
        CheckConstraint("headcount >= 1", name="ck_teams_headcount"),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_teams_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String, nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    headcount: Mapped[int] = mapped_column(Integer, nullable=False)
    primary_work_item_type_id: Mapped[int | None] = mapped_column(
        ForeignKey("work_item_types.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(
        String, nullable=False, default="ACTIVE", server_default="ACTIVE"
    )


class ScopeWorkItem(TimestampMixin, Base):
    __tablename__ = "scope_work_items"
    __table_args__ = (
        UniqueConstraint(
            "scope_id", "work_item_type_id", name="uq_scope_work_items_pair"
        ),
        CheckConstraint("qty_target > 0", name="ck_swi_qty_target"),
        CheckConstraint(
            "installed_to_date >= 0 AND installed_to_date <= qty_target",
            name="ck_swi_installed",
        ),
        CheckConstraint("daily_plan_per_team > 0", name="ck_swi_daily_plan"),
        CheckConstraint("is_start_date_overridden IN (0, 1)", name="ck_swi_override"),
        CheckConstraint("remaining_qty >= 0", name="ck_swi_remaining"),
        CheckConstraint("duration_full_workdays >= 0", name="ck_swi_dur_full"),
        CheckConstraint("duration_workdays >= 0", name="ck_swi_dur"),
        CheckConstraint("effort_mh >= 0", name="ck_swi_effort"),
        CheckConstraint("installed_effort_mh >= 0", name="ck_swi_installed_effort"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope_id: Mapped[int] = mapped_column(
        ForeignKey("scopes.id", ondelete="CASCADE"), nullable=False
    )
    work_item_type_id: Mapped[int] = mapped_column(
        ForeignKey("work_item_types.id", ondelete="RESTRICT"), nullable=False
    )
    qty_target: Mapped[int] = mapped_column(Integer, nullable=False)
    installed_to_date: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    daily_plan_per_team: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    is_start_date_overridden: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    remaining_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_full_workdays: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_workdays: Mapped[int] = mapped_column(Integer, nullable=False)
    effort_mh: Mapped[int] = mapped_column(Integer, nullable=False)
    installed_effort_mh: Mapped[int] = mapped_column(Integer, nullable=False)
    weight_percentage: Mapped[int] = mapped_column(Integer, nullable=False)
    installed_weight_percentage: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_weight_percentage: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_end_date: Mapped[date | None] = mapped_column(Date)

    scope: Mapped[Scope] = relationship(back_populates="items")
    work_item_type: Mapped[WorkItemType] = relationship()


class WorkItemTeamAssignment(Base):
    __tablename__ = "work_item_team_assignments"
    __table_args__ = (
        UniqueConstraint("scope_work_item_id", "team_id", name="uq_wita_pair"),
        Index("ix_wita_team_id", "team_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope_work_item_id: Mapped[int] = mapped_column(
        ForeignKey("scope_work_items.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )


class DailyPlanBucket(Base):
    __tablename__ = "daily_plan_buckets"
    __table_args__ = (
        UniqueConstraint(
            "scope_work_item_id", "team_id", "plan_date", name="uq_bucket_triple"
        ),
        CheckConstraint("planned_qty >= 0", name="ck_bucket_qty"),
        CheckConstraint("planned_effort_mh > 0", name="ck_bucket_effort"),
        Index("ix_bucket_plan_date", "plan_date"),
        Index("ix_bucket_team_date", "team_id", "plan_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    scope_work_item_id: Mapped[int] = mapped_column(
        ForeignKey("scope_work_items.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        ForeignKey("teams.id", ondelete="RESTRICT"), nullable=False
    )
    plan_date: Mapped[date] = mapped_column(Date, nullable=False)
    planned_qty: Mapped[int] = mapped_column(Integer, nullable=False)
    planned_effort_mh: Mapped[int] = mapped_column(
        Integer, nullable=False, default=8, server_default="8"
    )
    planned_weight_percentage: Mapped[int] = mapped_column(Integer, nullable=False)


class ProjectCalendarException(TimestampMixin, Base):
    __tablename__ = "project_calendar_exceptions"
    __table_args__ = (
        CheckConstraint(
            "day_type IN ('INACTIVE_SATURDAY', 'NATIONAL_HOLIDAY')",
            name="ck_calexc_day_type",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    calendar_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True)
    day_type: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str | None] = mapped_column(String)
