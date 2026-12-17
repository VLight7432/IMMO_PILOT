"""stakeholder interactions

Revision ID: 20261217162409
Revises: 20261216105842
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261217162409"
down_revision: Union[str, None] = "20261216105842"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "stakeholder_interactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("property_id", sa.Integer(), nullable=False),
        sa.Column("stakeholder_type", sa.String(length=20), nullable=False),
        sa.Column("stakeholder_name", sa.String(length=160), nullable=False),
        sa.Column("contact_email", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("channel", sa.String(length=20), nullable=False, server_default="email"),
        sa.Column("direction", sa.String(length=20), nullable=False, server_default="outbound"),
        sa.Column("subject", sa.String(length=180), nullable=False),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("next_action_date", sa.Date(), nullable=True),
        sa.Column("created_by_user_id", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.ForeignKeyConstraint(["property_id"], ["properties.id"]),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_stakeholder_interactions_id", "stakeholder_interactions", ["id"], unique=False)
    op.create_index("ix_stakeholder_interactions_organization_id", "stakeholder_interactions", ["organization_id"], unique=False)
    op.create_index("ix_stakeholder_interactions_property_id", "stakeholder_interactions", ["property_id"], unique=False)
    op.create_index("ix_stakeholder_interactions_stakeholder_type", "stakeholder_interactions", ["stakeholder_type"], unique=False)
    op.create_index("ix_stakeholder_interactions_created_by_user_id", "stakeholder_interactions", ["created_by_user_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_stakeholder_interactions_created_by_user_id", table_name="stakeholder_interactions")
    op.drop_index("ix_stakeholder_interactions_stakeholder_type", table_name="stakeholder_interactions")
    op.drop_index("ix_stakeholder_interactions_property_id", table_name="stakeholder_interactions")
    op.drop_index("ix_stakeholder_interactions_organization_id", table_name="stakeholder_interactions")
    op.drop_index("ix_stakeholder_interactions_id", table_name="stakeholder_interactions")
    op.drop_table("stakeholder_interactions")
