"""Optional inclusive planning dates per team assignment."""

import sqlalchemy as sa
from alembic import op

revision = "0005_team_assignment_dates"
down_revision = "0004_item_type_code"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("work_item_team_assignments") as batch:
        batch.add_column(sa.Column("planned_start_date", sa.Date(), nullable=True))
        batch.add_column(sa.Column("planned_end_date", sa.Date(), nullable=True))
        batch.create_check_constraint(
            "ck_wita_date_order",
            "planned_start_date IS NULL OR planned_end_date IS NULL "
            "OR planned_start_date <= planned_end_date",
        )


def downgrade() -> None:
    if op.get_bind().execute(sa.text(
        "SELECT 1 FROM work_item_team_assignments "
        "WHERE planned_start_date IS NOT NULL OR planned_end_date IS NOT NULL LIMIT 1"
    )).first():
        raise RuntimeError("Downgrade would discard team assignment dates.")
    with op.batch_alter_table("work_item_team_assignments") as batch:
        batch.drop_constraint("ck_wita_date_order", type_="check")
        batch.drop_column("planned_end_date")
        batch.drop_column("planned_start_date")
