"""track retryable document storage cleanup

Revision ID: 20261215152050
Revises: 20261215151140
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261215152050"
down_revision: Union[str, None] = "20261215151140"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("storage_delete_status", sa.String(length=20), nullable=False, server_default="active"))
        batch.add_column(sa.Column("storage_delete_attempts", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("storage_delete_error", sa.Text(), nullable=True))
        batch.add_column(sa.Column("storage_deleted_at", sa.DateTime(), nullable=True))
    op.execute(
        "UPDATE documents SET storage_delete_status = 'pending' "
        "WHERE deleted_at IS NOT NULL AND storage_delete_status = 'active'"
    )
    op.create_index(
        "ix_documents_storage_cleanup",
        "documents",
        ["organization_id", "storage_delete_status", "deleted_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_documents_storage_cleanup", table_name="documents")
    with op.batch_alter_table("documents") as batch:
        batch.drop_column("storage_deleted_at")
        batch.drop_column("storage_delete_error")
        batch.drop_column("storage_delete_attempts")
        batch.drop_column("storage_delete_status")
