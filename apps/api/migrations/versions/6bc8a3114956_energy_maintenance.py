"""energy_maintenance

Revision ID: 6bc8a3114956
Revises: db8259f98cc1
Create Date: 2026-12-03 13:34:06.727905
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '6bc8a3114956'
down_revision: Union[str, None] = 'db8259f98cc1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'energy_readings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.Integer(), nullable=False),
        sa.Column('property_id', sa.Integer(), nullable=False),
        sa.Column('energy_type', sa.String(length=40), nullable=False),
        sa.Column('consumption', sa.Float(), nullable=False),
        sa.Column('unit', sa.String(length=20), nullable=False),
        sa.Column('period_start', sa.Date(), nullable=False),
        sa.Column('period_end', sa.Date(), nullable=False),
        sa.Column('cost', sa.Float(), nullable=True),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_table(
        'maintenance_work_orders',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.Integer(), nullable=False),
        sa.Column('property_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=180), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('supplier', sa.String(length=160), nullable=True),
        sa.Column('priority', sa.String(length=20), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('completed_at', sa.DateTime(), nullable=True),
        sa.Column('estimated_cost', sa.Float(), nullable=False),
        sa.Column('actual_cost', sa.Float(), nullable=True),
        sa.Column('currency', sa.String(length=3), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    for table in ('energy_readings', 'maintenance_work_orders'):
        op.create_index(f'ix_{table}_id', table, ['id'], unique=False)
        op.create_index(f'ix_{table}_organization_id', table, ['organization_id'], unique=False)
        op.create_index(f'ix_{table}_property_id', table, ['property_id'], unique=False)

def downgrade() -> None:
    for table in ('maintenance_work_orders', 'energy_readings'):
        op.drop_index(f'ix_{table}_property_id', table_name=table)
        op.drop_index(f'ix_{table}_organization_id', table_name=table)
        op.drop_index(f'ix_{table}_id', table_name=table)
        op.drop_table(table)
