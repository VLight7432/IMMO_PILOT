"""immutable real-estate domain events

Revision ID: 3c9f6e8a1b40
Revises: 2a8e4c1d7b20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3c9f6e8a1b40"
down_revision: Union[str, None] = "2a8e4c1d7b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "domain_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=100), nullable=False),
        sa.Column("aggregate_type", sa.String(length=80), nullable=False),
        sa.Column("aggregate_id", sa.Integer(), nullable=True),
        sa.Column("payload", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("correlation_id", sa.String(length=100), nullable=True),
        sa.Column("occurred_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "organization_id", "actor_user_id", "event_type", "aggregate_type", "aggregate_id", "correlation_id", "occurred_at"):
        op.create_index(f"ix_domain_events_{column}", "domain_events", [column], unique=False)


def downgrade() -> None:
    for column in ("occurred_at", "correlation_id", "aggregate_id", "aggregate_type", "event_type", "actor_user_id", "organization_id", "id"):
        op.drop_index(f"ix_domain_events_{column}", table_name="domain_events")
    op.drop_table("domain_events")
