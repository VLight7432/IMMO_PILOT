"""accounting connector foundation

Revision ID: 0f4c8a9d2e11
Revises: 9c60f324fbc4
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0f4c8a9d2e11"
down_revision: Union[str, None] = "9c60f324fbc4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "accounting_connectors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="disabled"),
        sa.Column("configuration", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id"),
    )
    op.create_index("ix_accounting_connectors_id", "accounting_connectors", ["id"], unique=False)
    op.create_index("ix_accounting_connectors_organization_id", "accounting_connectors", ["organization_id"], unique=True)
    op.create_table(
        "connector_idempotency_keys",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=128), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("response", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("organization_id", "key"),
    )
    op.create_index("ix_connector_idempotency_keys_id", "connector_idempotency_keys", ["id"], unique=False)
    op.create_index("ix_connector_idempotency_keys_organization_id", "connector_idempotency_keys", ["organization_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_connector_idempotency_keys_organization_id", table_name="connector_idempotency_keys")
    op.drop_index("ix_connector_idempotency_keys_id", table_name="connector_idempotency_keys")
    op.drop_table("connector_idempotency_keys")
    op.drop_index("ix_accounting_connectors_organization_id", table_name="accounting_connectors")
    op.drop_index("ix_accounting_connectors_id", table_name="accounting_connectors")
    op.drop_table("accounting_connectors")
