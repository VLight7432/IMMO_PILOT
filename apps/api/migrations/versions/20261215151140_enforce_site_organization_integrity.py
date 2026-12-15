"""enforce site and organization consistency

Revision ID: 20261215151140
Revises: 20261215144211
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "20261215151140"
down_revision: Union[str, None] = "20261215144211"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    op.create_unique_constraint(
        "sites_id_organization_unique",
        "sites",
        ["id", "organization_id"],
    )
    op.create_foreign_key(
        "fk_properties_site_organization",
        "properties",
        "sites",
        ["site_id", "organization_id"],
        ["id", "organization_id"],
    )
    op.create_foreign_key(
        "fk_memberships_site_organization",
        "memberships",
        "sites",
        ["site_id", "organization_id"],
        ["id", "organization_id"],
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        return
    op.drop_constraint("fk_memberships_site_organization", "memberships", type_="foreignkey")
    op.drop_constraint("fk_properties_site_organization", "properties", type_="foreignkey")
    op.drop_constraint("sites_id_organization_unique", "sites", type_="unique")
