"""business_costs_leases_finance_fields

Revision ID: 9c60f324fbc4
Revises: aadebbc8db31
Create Date: 2026-12-04 01:11:02.845540
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '9c60f324fbc4'
down_revision: Union[str, None] = 'aadebbc8db31'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        "business_costs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("activity", sa.String(length=120), nullable=False),
        sa.Column("employee_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="EUR"),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_business_costs_id", "business_costs", ["id"], unique=False)
    op.create_index("ix_business_costs_organization_id", "business_costs", ["organization_id"], unique=False)

    op.create_table(
        "leases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("property_id", sa.Integer(), nullable=False),
        sa.Column("tenant_name", sa.String(length=160), nullable=False),
        sa.Column("tenant_email", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("monthly_rent", sa.Float(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="EUR"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_leases_id", "leases", ["id"], unique=False)
    op.create_index("ix_leases_organization_id", "leases", ["organization_id"], unique=False)
    op.create_index("ix_leases_property_id", "leases", ["property_id"], unique=False)

def downgrade() -> None:
    op.drop_index("ix_leases_property_id", table_name="leases")
    op.drop_index("ix_leases_organization_id", table_name="leases")
    op.drop_index("ix_leases_id", table_name="leases")
    op.drop_table("leases")

    op.drop_index("ix_business_costs_organization_id", table_name="business_costs")
    op.drop_index("ix_business_costs_id", table_name="business_costs")
    op.drop_table("business_costs")

