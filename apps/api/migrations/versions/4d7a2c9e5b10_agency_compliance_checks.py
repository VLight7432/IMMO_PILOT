"""agency compliance checks

Revision ID: 4d7a2c9e5b10
Revises: 3c9f6e8a1b40
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4d7a2c9e5b10"
down_revision: Union[str, None] = "3c9f6e8a1b40"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agency_compliance_checks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("mandate_id", sa.Integer(), nullable=False),
        sa.Column("check_type", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("completed_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["completed_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["mandate_id"], ["agency_mandates.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agency_compliance_checks_id", "agency_compliance_checks", ["id"], unique=False)
    op.create_index("ix_agency_compliance_checks_organization_id", "agency_compliance_checks", ["organization_id"], unique=False)
    op.create_index("ix_agency_compliance_checks_mandate_id", "agency_compliance_checks", ["mandate_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_agency_compliance_checks_mandate_id", table_name="agency_compliance_checks")
    op.drop_index("ix_agency_compliance_checks_organization_id", table_name="agency_compliance_checks")
    op.drop_index("ix_agency_compliance_checks_id", table_name="agency_compliance_checks")
    op.drop_table("agency_compliance_checks")
