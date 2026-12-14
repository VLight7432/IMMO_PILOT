"""document_retention

Revision ID: aadebbc8db31
Revises: 1a037f56e24f
Create Date: 2026-12-03 13:40:54.785125
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = 'aadebbc8db31'
down_revision: Union[str, None] = '1a037f56e24f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    with op.batch_alter_table('documents') as batch:
        batch.add_column(sa.Column('retention_until', sa.Date(), nullable=True))
        batch.add_column(sa.Column('deleted_at', sa.DateTime(), nullable=True))

def downgrade() -> None:
    with op.batch_alter_table('documents') as batch:
        batch.drop_column('deleted_at')
        batch.drop_column('retention_until')
