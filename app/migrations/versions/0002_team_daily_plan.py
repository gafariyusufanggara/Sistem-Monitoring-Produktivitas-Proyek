"""per-team daily production override

Revision ID: 0002_team_daily_plan
Revises: 0001_initial
Create Date: 2026-12-15
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_team_daily_plan"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("work_item_team_assignments") as batch:
        batch.add_column(sa.Column("daily_plan", sa.Integer(), nullable=True))
        batch.create_check_constraint(
            "ck_wita_daily_plan", "daily_plan IS NULL OR daily_plan > 0"
        )


def downgrade() -> None:
    with op.batch_alter_table("work_item_team_assignments") as batch:
        batch.drop_constraint("ck_wita_daily_plan", type_="check")
        batch.drop_column("daily_plan")
