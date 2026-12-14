"""agency follow-up tasks

Revision ID: 2a8e4c1d7b20
Revises: 1f7c2d9a4e10
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2a8e4c1d7b20"
down_revision: Union[str, None] = "1f7c2d9a4e10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agency_tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("contact_id", sa.Integer(), nullable=True),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("mandate_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("task_type", sa.String(length=40), nullable=False, server_default="follow_up"),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="open"),
        sa.Column("priority", sa.String(length=20), nullable=False, server_default="normal"),
        sa.Column("due_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["contact_id"], ["agency_contacts.id"]),
        sa.ForeignKeyConstraint(["mandate_id"], ["agency_mandates.id"]),
        sa.ForeignKeyConstraint(["opportunity_id"], ["agency_opportunities.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agency_tasks_id", "agency_tasks", ["id"], unique=False)
    op.create_index("ix_agency_tasks_organization_id", "agency_tasks", ["organization_id"], unique=False)
    op.create_index("ix_agency_tasks_contact_id", "agency_tasks", ["contact_id"], unique=False)
    op.create_index("ix_agency_tasks_opportunity_id", "agency_tasks", ["opportunity_id"], unique=False)
    op.create_index("ix_agency_tasks_mandate_id", "agency_tasks", ["mandate_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_agency_tasks_mandate_id", table_name="agency_tasks")
    op.drop_index("ix_agency_tasks_opportunity_id", table_name="agency_tasks")
    op.drop_index("ix_agency_tasks_contact_id", table_name="agency_tasks")
    op.drop_index("ix_agency_tasks_organization_id", table_name="agency_tasks")
    op.drop_index("ix_agency_tasks_id", table_name="agency_tasks")
    op.drop_table("agency_tasks")
