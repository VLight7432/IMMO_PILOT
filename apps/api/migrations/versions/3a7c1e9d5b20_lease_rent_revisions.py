"""version lease rent revision history for API deployments

Revision ID: 3a7c1e9d5b20
Revises: 2f6a9c1d4e80
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3a7c1e9d5b20"
down_revision: Union[str, None] = "2f6a9c1d4e80"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    if "lease_rent_revisions" not in inspector.get_table_names():
        op.create_table(
            "lease_rent_revisions",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("organization_id", sa.Integer(), nullable=False),
            sa.Column("lease_id", sa.Integer(), nullable=False),
            sa.Column("effective_date", sa.Date(), nullable=False),
            sa.Column("monthly_rent", sa.Numeric(14, 2), nullable=False),
            sa.Column("old_index", sa.Float(), nullable=False),
            sa.Column("new_index", sa.Float(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["lease_id"], ["leases.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_lease_rent_revisions_id", "lease_rent_revisions", ["id"], unique=False)
        op.create_index(
            "ix_lease_rent_revisions_organization_id",
            "lease_rent_revisions",
            ["organization_id"],
            unique=False,
        )
        op.create_index("ix_lease_rent_revisions_lease_id", "lease_rent_revisions", ["lease_id"], unique=False)
        op.create_index(
            "ix_lease_rent_revisions_effective_date",
            "lease_rent_revisions",
            ["effective_date"],
            unique=False,
        )
        return

    columns = {column["name"] for column in inspector.get_columns("lease_rent_revisions")}
    if "organization_id" not in columns:
        op.add_column("lease_rent_revisions", sa.Column("organization_id", sa.Integer(), nullable=True))
        op.execute(
            sa.text(
                "UPDATE lease_rent_revisions revisions "
                "SET organization_id = leases.organization_id "
                "FROM leases "
                "WHERE revisions.lease_id = leases.id "
                "AND revisions.organization_id IS NULL"
            )
        )
        op.create_foreign_key(
            "lease_rent_revisions_organization_id_fkey",
            "lease_rent_revisions",
            "organizations",
            ["organization_id"],
            ["id"],
            ondelete="CASCADE",
        )
        op.alter_column("lease_rent_revisions", "organization_id", nullable=False)
        op.create_index(
            "ix_lease_rent_revisions_organization_id",
            "lease_rent_revisions",
            ["organization_id"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_index("ix_lease_rent_revisions_effective_date", table_name="lease_rent_revisions")
    op.drop_index("ix_lease_rent_revisions_lease_id", table_name="lease_rent_revisions")
    op.drop_index("ix_lease_rent_revisions_organization_id", table_name="lease_rent_revisions")
    op.drop_index("ix_lease_rent_revisions_id", table_name="lease_rent_revisions")
    op.drop_table("lease_rent_revisions")
