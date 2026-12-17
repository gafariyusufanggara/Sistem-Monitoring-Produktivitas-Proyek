"""Identify work item types by code, not by name."""

import sqlalchemy as sa
from alembic import op

revision = "0004_item_type_code"
down_revision = "0003_timeline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table(
        "work_item_types",
        naming_convention={"uq": "uq_%(table_name)s_%(column_0_name)s"},
    ) as batch:
        batch.drop_constraint("uq_work_item_types_name", type_="unique")
    op.create_index(
        "uq_work_item_types_code_ci",
        "work_item_types",
        [sa.text("lower(code)")],
        unique=True,
    )


def downgrade() -> None:
    duplicate = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT 1 FROM work_item_types GROUP BY name HAVING COUNT(*) > 1 LIMIT 1"
            )
        )
        .first()
    )
    if duplicate:
        raise RuntimeError("Downgrade dibatalkan: nama jenis item duplikat.")
    op.drop_index("uq_work_item_types_code_ci", table_name="work_item_types")
    with op.batch_alter_table("work_item_types") as batch:
        batch.create_unique_constraint("uq_work_item_types_name", ["name"])
