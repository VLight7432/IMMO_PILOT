"""agency signature workflow

Revision ID: 7a2d5c9e1b40
Revises: 6f1c4a8e2b30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "7a2d5c9e1b40"
down_revision: Union[str, None] = "6f1c4a8e2b30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agency_signature_envelopes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("mandate_id", sa.Integer(), nullable=True),
        sa.Column("opportunity_id", sa.Integer(), nullable=True),
        sa.Column("document_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=180), nullable=False),
        sa.Column("provider", sa.String(length=40), nullable=False, server_default="manual"),
        sa.Column("provider_envelope_id", sa.String(length=180), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="draft"),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("sent_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"]),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"]),
        sa.ForeignKeyConstraint(["mandate_id"], ["agency_mandates.id"]),
        sa.ForeignKeyConstraint(["opportunity_id"], ["agency_opportunities.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "agency_signature_recipients",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("envelope_id", sa.Integer(), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False, server_default="signatory"),
        sa.Column("signing_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("signed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["envelope_id"], ["agency_signature_envelopes.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for table, columns in {
        "agency_signature_envelopes": ("id", "organization_id", "mandate_id", "opportunity_id", "document_id"),
        "agency_signature_recipients": ("id", "envelope_id"),
    }.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column], unique=False)


def downgrade() -> None:
    for table, columns in {
        "agency_signature_recipients": ("envelope_id", "id"),
        "agency_signature_envelopes": ("document_id", "opportunity_id", "mandate_id", "organization_id", "id"),
    }.items():
        for column in columns:
            op.drop_index(f"ix_{table}_{column}", table_name=table)
    op.drop_table("agency_signature_recipients")
    op.drop_table("agency_signature_envelopes")
