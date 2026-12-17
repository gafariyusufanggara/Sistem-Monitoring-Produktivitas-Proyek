"""timeline baseline, daily progress, dependencies, team calendars

Revision ID: 0003_timeline
Revises: 0002_team_daily_plan
Create Date: 2026-12-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003_timeline"
down_revision: str | None = "0002_team_daily_plan"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "scope_work_items", sa.Column("estimated_start_date", sa.Date(), nullable=True)
    )
    op.add_column(
        "scope_work_items", sa.Column("baseline_start_date", sa.Date(), nullable=True)
    )
    op.add_column(
        "scope_work_items", sa.Column("baseline_end_date", sa.Date(), nullable=True)
    )
    op.add_column(
        "scope_work_items", sa.Column("total_float_days", sa.Integer(), nullable=True)
    )
    op.add_column(
        "scope_work_items",
        sa.Column("is_critical", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "project_settings",
        sa.Column("baseline_saved_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "teams",
        sa.Column(
            "work_days", sa.String(length=7), nullable=False, server_default="1111110"
        ),
    )
    op.create_table(
        "daily_progress",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "scope_work_item_id",
            sa.Integer(),
            sa.ForeignKey("scope_work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "team_id",
            sa.Integer(),
            sa.ForeignKey("teams.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("progress_date", sa.Date(), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint(
            "scope_work_item_id", "team_id", "progress_date", name="uq_progress_triple"
        ),
        sa.CheckConstraint("qty > 0", name="ck_progress_qty"),
    )
    op.create_index(
        "ix_progress_item_date",
        "daily_progress",
        ["scope_work_item_id", "progress_date"],
    )
    op.create_table(
        "item_dependencies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "predecessor_id",
            sa.Integer(),
            sa.ForeignKey("scope_work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "successor_id",
            sa.Integer(),
            sa.ForeignKey("scope_work_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "dep_type", sa.String(), nullable=False, server_default="FS"
        ),
        sa.Column("lag_days", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("predecessor_id", "successor_id", name="uq_dep_pair"),
        sa.CheckConstraint(
            "dep_type IN ('FS', 'SS', 'FF', 'SF')", name="ck_dep_type"
        ),
        sa.CheckConstraint("lag_days >= 0", name="ck_dep_lag"),
        sa.CheckConstraint("predecessor_id <> successor_id", name="ck_dep_self"),
    )
    op.create_index("ix_dep_successor", "item_dependencies", ["successor_id"])


def downgrade() -> None:
    op.drop_index("ix_dep_successor", table_name="item_dependencies")
    op.drop_table("item_dependencies")
    op.drop_index("ix_progress_item_date", table_name="daily_progress")
    op.drop_table("daily_progress")
    with op.batch_alter_table("teams") as batch:
        batch.drop_column("work_days")
    with op.batch_alter_table("project_settings") as batch:
        batch.drop_column("baseline_saved_at")
    with op.batch_alter_table("scope_work_items") as batch:
        batch.drop_column("is_critical")
        batch.drop_column("total_float_days")
        batch.drop_column("baseline_end_date")
        batch.drop_column("baseline_start_date")
        batch.drop_column("estimated_start_date")
