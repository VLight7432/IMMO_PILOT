"""agency estimation and comparables

Revision ID: 5e8b3d1c7a20
Revises: 4d7a2c9e5b10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "5e8b3d1c7a20"
down_revision: Union[str, None] = "4d7a2c9e5b10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agency_comparables",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("property_id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("address", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("city", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("surface_m2", sa.Float(), nullable=False),
        sa.Column("sale_price", sa.Float(), nullable=False),
        sa.Column("transaction_date", sa.Date(), nullable=True),
        sa.Column("condition", sa.String(length=40), nullable=False, server_default="unknown"),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "agency_estimates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("property_id", sa.Integer(), nullable=False),
        sa.Column("method", sa.String(length=40), nullable=False, server_default="comparables"),
        sa.Column("low_value", sa.Float(), nullable=False),
        sa.Column("central_value", sa.Float(), nullable=False),
        sa.Column("high_value", sa.Float(), nullable=False),
        sa.Column("price_m2", sa.Float(), nullable=False),
        sa.Column("comparable_count", sa.Integer(), nullable=False),
        sa.Column("confidence", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("assumptions", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for table, columns in {
        "agency_comparables": ("id", "organization_id", "property_id"),
        "agency_estimates": ("id", "organization_id", "property_id"),
    }.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column], unique=False)


def downgrade() -> None:
    for table, columns in {
        "agency_estimates": ("property_id", "organization_id", "id"),
        "agency_comparables": ("property_id", "organization_id", "id"),
    }.items():
        for column in columns:
            op.drop_index(f"ix_{table}_{column}", table_name=table)
    op.drop_table("agency_estimates")
    op.drop_table("agency_comparables")
