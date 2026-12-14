"""bank reconciliation

Revision ID: bc6f9a2d4e10
Revises: ab5e8c1d3f20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bc6f9a2d4e10"
down_revision: Union[str, None] = "ab5e8c1d3f20"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "bank_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=False),
        sa.Column("account_label", sa.String(length=120), nullable=False, server_default=""),
        sa.Column("booking_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("direction", sa.String(length=10), nullable=False, server_default="credit"),
        sa.Column("label", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("reference", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="unmatched"),
        sa.Column("matched_charge_id", sa.Integer(), nullable=True),
        sa.Column("imported_at", sa.DateTime(), nullable=False),
        sa.Column("matched_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["matched_charge_id"], ["rent_charges.id"]),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in ("id", "organization_id", "matched_charge_id"):
        op.create_index(f"ix_bank_transactions_{column}", "bank_transactions", [column], unique=False)


def downgrade() -> None:
    for column in ("matched_charge_id", "organization_id", "id"):
        op.drop_index(f"ix_bank_transactions_{column}", table_name="bank_transactions")
    op.drop_table("bank_transactions")
