"""assign maintenance work orders

Revision ID: 20261216105842
Revises: 20261216100134
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261216105842"
down_revision: Union[str, None] = "20261216100134"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("maintenance_work_orders") as batch:
        batch.add_column(sa.Column("assigned_user_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_maintenance_work_orders_assigned_user",
            "users",
            ["assigned_user_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_index("ix_maintenance_work_orders_assigned_user_id", ["assigned_user_id"])


def downgrade() -> None:
    with op.batch_alter_table("maintenance_work_orders") as batch:
        batch.drop_index("ix_maintenance_work_orders_assigned_user_id")
        batch.drop_constraint("fk_maintenance_work_orders_assigned_user", type_="foreignkey")
        batch.drop_column("assigned_user_id")
