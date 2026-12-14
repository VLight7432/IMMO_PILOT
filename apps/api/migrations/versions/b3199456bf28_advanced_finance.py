"""advanced_finance

Revision ID: b3199456bf28
Revises: 8c706d4cf8b1
Create Date: 2026-12-03 13:20:53.324309
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'b3199456bf28'
down_revision: Union[str, None] = '8c706d4cf8b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    with op.batch_alter_table('expenses') as batch:
        batch.add_column(sa.Column('payment_date', sa.Date(), nullable=True))
        batch.add_column(sa.Column('period_start', sa.Date(), nullable=True))
        batch.add_column(sa.Column('period_end', sa.Date(), nullable=True))
        batch.add_column(sa.Column('estimated', sa.Boolean(), nullable=False, server_default='0'))
        batch.add_column(sa.Column('capital_component', sa.Float(), nullable=True))
        batch.add_column(sa.Column('interest_component', sa.Float(), nullable=True))
    op.create_table(
        'expense_categories',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=80), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_expense_categories_id', 'expense_categories', ['id'], unique=False)
    op.create_index('ix_expense_categories_organization_id', 'expense_categories', ['organization_id'], unique=False)
    op.create_table(
        'exchange_rates',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.Integer(), nullable=False),
        sa.Column('base_currency', sa.String(length=3), nullable=False),
        sa.Column('quote_currency', sa.String(length=3), nullable=False),
        sa.Column('rate', sa.Float(), nullable=False),
        sa.Column('effective_date', sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_exchange_rates_id', 'exchange_rates', ['id'], unique=False)
    op.create_index('ix_exchange_rates_organization_id', 'exchange_rates', ['organization_id'], unique=False)

def downgrade() -> None:
    op.drop_index('ix_exchange_rates_organization_id', table_name='exchange_rates')
    op.drop_index('ix_exchange_rates_id', table_name='exchange_rates')
    op.drop_table('exchange_rates')
    op.drop_index('ix_expense_categories_organization_id', table_name='expense_categories')
    op.drop_index('ix_expense_categories_id', table_name='expense_categories')
    op.drop_table('expense_categories')
    with op.batch_alter_table('expenses') as batch:
        batch.drop_column('interest_component')
        batch.drop_column('capital_component')
        batch.drop_column('estimated')
        batch.drop_column('period_end')
        batch.drop_column('period_start')
        batch.drop_column('payment_date')
