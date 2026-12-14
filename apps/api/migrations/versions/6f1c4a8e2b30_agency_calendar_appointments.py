"""agency calendar appointments

Revision ID: 6f1c4a8e2b30
Revises: 5e8b3d1c7a20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "6f1c4a8e2b30"
down_revision: Union[str, None] = "5e8b3d1c7a20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agency_appointments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("property_id", sa.Integer(), nullable=True),
        sa.Column("contact_id", sa.Integer(), nullable=True),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("mandate_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("appointment_type", sa.String(length=40), nullable=False, server_default="visit"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="scheduled"),
        sa.Column("starts_at", sa.DateTime(), nullable=False),
        sa.Column("ends_at", sa.DateTime(), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("outcome", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["contact_id"], ["agency_contacts.id"]),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["mandate_id"], ["agency_mandates.id"]),
        sa.ForeignKeyConstraint(["opportunity_id"], ["agency_opportunities.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "organization_id", "property_id", "contact_id", "opportunity_id", "mandate_id", "starts_at"):
        op.create_index(f"ix_agency_appointments_{column}", "agency_appointments", [column], unique=False)


def downgrade() -> None:
    for column in ("starts_at", "mandate_id", "opportunity_id", "contact_id", "property_id", "organization_id", "id"):
        op.drop_index(f"ix_agency_appointments_{column}", table_name="agency_appointments")
    op.drop_table("agency_appointments")
