"""home_loans

Revision ID: 1a037f56e24f
Revises: 6bc8a3114956
Create Date: 2026-12-03 13:35:05.690256
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '1a037f56e24f'
down_revision: Union[str, None] = '6bc8a3114956'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'loans',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.Integer(), nullable=False),
        sa.Column('property_id', sa.Integer(), nullable=False),
        sa.Column('lender', sa.String(length=160), nullable=True),
        sa.Column('name', sa.String(length=180), nullable=False),
        sa.Column('principal', sa.Float(), nullable=False),
        sa.Column('outstanding_principal', sa.Float(), nullable=False),
        sa.Column('annual_rate', sa.Float(), nullable=False),
        sa.Column('monthly_payment', sa.Float(), nullable=False),
        sa.Column('next_payment_date', sa.Date(), nullable=True),
        sa.Column('end_date', sa.Date(), nullable=True),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_loans_id', 'loans', ['id'], unique=False)
    op.create_index('ix_loans_organization_id', 'loans', ['organization_id'], unique=False)
    op.create_index('ix_loans_property_id', 'loans', ['property_id'], unique=False)

def downgrade() -> None:
    op.drop_index('ix_loans_property_id', table_name='loans')
    op.drop_index('ix_loans_organization_id', table_name='loans')
    op.drop_index('ix_loans_id', table_name='loans')
    op.drop_table('loans')
