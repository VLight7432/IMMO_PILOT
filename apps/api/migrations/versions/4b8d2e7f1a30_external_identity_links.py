"""add verified external identity links to users

Revision ID: 4b8d2e7f1a30
Revises: 3a7c1e9d5b20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4b8d2e7f1a30"
down_revision: Union[str, None] = "3a7c1e9d5b20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("users")}
    if "external_provider" not in columns:
        op.add_column("users", sa.Column("external_provider", sa.String(length=40), nullable=True))
    if "external_subject" not in columns:
        op.add_column("users", sa.Column("external_subject", sa.String(length=255), nullable=True))
    indexes = {index["name"] for index in inspector.get_indexes("users")}
    if "uq_users_external_identity" not in indexes:
        op.create_index(
            "uq_users_external_identity",
            "users",
            ["external_provider", "external_subject"],
            unique=True,
        )


def downgrade() -> None:
    op.drop_index("uq_users_external_identity", table_name="users")
    op.drop_column("users", "external_subject")
    op.drop_column("users", "external_provider")
