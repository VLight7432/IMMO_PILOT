"""add shared authentication rate-limit buckets

Revision ID: 20261215144211
Revises: 20261215143707
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261215144211"
down_revision: Union[str, None] = "20261215143707"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "auth_rate_limit_buckets",
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("window_started_at", sa.DateTime(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.PrimaryKeyConstraint("key"),
    )


def downgrade() -> None:
    op.drop_table("auth_rate_limit_buckets")
