"""add expiration to local API sessions

Revision ID: 20261215143707
Revises: 4b8d2e7f1a30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261215143707"
down_revision: Union[str, None] = "4b8d2e7f1a30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("access_tokens")}
    if "expires_at" not in columns:
        op.add_column("access_tokens", sa.Column("expires_at", sa.DateTime(), nullable=True))
        op.execute(sa.text(
            "UPDATE access_tokens SET expires_at = datetime(created_at, '+1 hour') "
            "WHERE expires_at IS NULL"
        ))
        op.alter_column("access_tokens", "expires_at", nullable=False)
    indexes = {index["name"] for index in inspector.get_indexes("access_tokens")}
    if "ix_access_tokens_expires_at" not in indexes:
        op.create_index("ix_access_tokens_expires_at", "access_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_access_tokens_expires_at", table_name="access_tokens")
    op.drop_column("access_tokens", "expires_at")
