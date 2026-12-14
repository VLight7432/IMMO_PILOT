"""hierarchy_rbac

Revision ID: 8c706d4cf8b1
Revises: 3d1c6a2844af
Create Date: 2026-12-03 13:19:57.522298
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '8c706d4cf8b1'
down_revision: Union[str, None] = '3d1c6a2844af'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        'sites',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('organization_id', sa.Integer(), nullable=False),
        sa.Column('parent_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=180), nullable=False),
        sa.Column('code', sa.String(length=80), nullable=False),
        sa.Column('site_type', sa.String(length=40), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['parent_id'], ['sites.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_sites_id', 'sites', ['id'], unique=False)
    op.create_index('ix_sites_organization_id', 'sites', ['organization_id'], unique=False)
    op.create_index('ix_sites_parent_id', 'sites', ['parent_id'], unique=False)
    with op.batch_alter_table('properties') as batch:
        batch.add_column(sa.Column('site_id', sa.Integer(), nullable=True))
        batch.create_foreign_key('fk_properties_site_id', 'sites', ['site_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_properties_site_id', 'properties', ['site_id'], unique=False)
    with op.batch_alter_table('memberships') as batch:
        batch.add_column(sa.Column('site_id', sa.Integer(), nullable=True))
        batch.add_column(sa.Column('permissions', sa.Text(), nullable=False, server_default='[]'))
        batch.create_foreign_key('fk_memberships_site_id', 'sites', ['site_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_memberships_site_id', 'memberships', ['site_id'], unique=False)

def downgrade() -> None:
    op.drop_index('ix_memberships_site_id', table_name='memberships')
    with op.batch_alter_table('memberships') as batch:
        batch.drop_constraint('fk_memberships_site_id', type_='foreignkey')
        batch.drop_column('permissions')
        batch.drop_column('site_id')
    op.drop_index('ix_properties_site_id', table_name='properties')
    with op.batch_alter_table('properties') as batch:
        batch.drop_constraint('fk_properties_site_id', type_='foreignkey')
        batch.drop_column('site_id')
    op.drop_index('ix_sites_parent_id', table_name='sites')
    op.drop_index('ix_sites_organization_id', table_name='sites')
    op.drop_index('ix_sites_id', table_name='sites')
    op.drop_table('sites')
