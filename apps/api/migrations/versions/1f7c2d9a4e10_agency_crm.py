"""agency CRM entities

Revision ID: 1f7c2d9a4e10
Revises: 0f4c8a9d2e11
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "1f7c2d9a4e10"
down_revision: Union[str, None] = "0f4c8a9d2e11"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agency_contacts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("contact_type", sa.String(length=40), nullable=False, server_default="prospect"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="active"),
        sa.Column("source", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agency_contacts_id", "agency_contacts", ["id"], unique=False)
    op.create_index("ix_agency_contacts_organization_id", "agency_contacts", ["organization_id"], unique=False)
    op.create_table(
        "agency_opportunities",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("contact_id", sa.Integer(), nullable=True),
        sa.Column("property_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("stage", sa.String(length=40), nullable=False, server_default="lead"),
        sa.Column("amount", sa.Float(), nullable=True),
        sa.Column("probability", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expected_close", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["contact_id"], ["agency_contacts.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agency_opportunities_id", "agency_opportunities", ["id"], unique=False)
    op.create_index("ix_agency_opportunities_organization_id", "agency_opportunities", ["organization_id"], unique=False)
    op.create_index("ix_agency_opportunities_contact_id", "agency_opportunities", ["contact_id"], unique=False)
    op.create_index("ix_agency_opportunities_property_id", "agency_opportunities", ["property_id"], unique=False)
    op.create_table(
        "agency_mandates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("property_id", sa.Integer(), nullable=False),
        sa.Column("contact_id", sa.Integer(), nullable=True),
        sa.Column("mandate_type", sa.String(length=40), nullable=False, server_default="simple"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("reference", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("fee_percent", sa.Float(), nullable=True),
        sa.Column("fixed_fee", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["contact_id"], ["agency_contacts.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agency_mandates_id", "agency_mandates", ["id"], unique=False)
    op.create_index("ix_agency_mandates_organization_id", "agency_mandates", ["organization_id"], unique=False)
    op.create_index("ix_agency_mandates_property_id", "agency_mandates", ["property_id"], unique=False)
    op.create_index("ix_agency_mandates_contact_id", "agency_mandates", ["contact_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_agency_mandates_contact_id", table_name="agency_mandates")
    op.drop_index("ix_agency_mandates_property_id", table_name="agency_mandates")
    op.drop_index("ix_agency_mandates_organization_id", table_name="agency_mandates")
    op.drop_index("ix_agency_mandates_id", table_name="agency_mandates")
    op.drop_table("agency_mandates")
    op.drop_index("ix_agency_opportunities_property_id", table_name="agency_opportunities")
    op.drop_index("ix_agency_opportunities_contact_id", table_name="agency_opportunities")
    op.drop_index("ix_agency_opportunities_organization_id", table_name="agency_opportunities")
    op.drop_index("ix_agency_opportunities_id", table_name="agency_opportunities")
    op.drop_table("agency_opportunities")
    op.drop_index("ix_agency_contacts_organization_id", table_name="agency_contacts")
    op.drop_index("ix_agency_contacts_id", table_name="agency_contacts")
    op.drop_table("agency_contacts")
