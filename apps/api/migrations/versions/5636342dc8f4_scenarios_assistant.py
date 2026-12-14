"""scenarios_assistant

Revision ID: 5636342dc8f4
Revises: b3199456bf28
Create Date: 2026-12-03 13:21:30.355709
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '5636342dc8f4'
down_revision: Union[str, None] = 'b3199456bf28'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'scenarios',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.Integer(), nullable=False),
        sa.Column('property_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=180), nullable=False),
        sa.Column('reference_cost', sa.Float(), nullable=False),
        sa.Column('estimated_cost', sa.Float(), nullable=False),
        sa.Column('implementation_cost', sa.Float(), nullable=False),
        sa.Column('transition_cost', sa.Float(), nullable=False),
        sa.Column('analysis_months', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=30), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.Column('updated_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['property_id'], ['properties.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_scenarios_id', 'scenarios', ['id'], unique=False)
    op.create_index('ix_scenarios_organization_id', 'scenarios', ['organization_id'], unique=False)
    op.create_index('ix_scenarios_property_id', 'scenarios', ['property_id'], unique=False)

def downgrade() -> None:
    op.drop_index('ix_scenarios_property_id', table_name='scenarios')
    op.drop_index('ix_scenarios_organization_id', table_name='scenarios')
    op.drop_index('ix_scenarios_id', table_name='scenarios')
    op.drop_table('scenarios')
