"""mfa_factors

Revision ID: db8259f98cc1
Revises: 5636342dc8f4
Create Date: 2026-12-03 13:33:18.411647
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'db8259f98cc1'
down_revision: Union[str, None] = '5636342dc8f4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'mfa_factors',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('secret', sa.String(length=64), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('user_id'),
    )
    op.create_index('ix_mfa_factors_id', 'mfa_factors', ['id'], unique=False)

def downgrade() -> None:
    op.drop_index('ix_mfa_factors_id', table_name='mfa_factors')
    op.drop_table('mfa_factors')
