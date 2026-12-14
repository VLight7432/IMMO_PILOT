"""convert persisted monetary values from float to numeric

Revision ID: 2f6a9c1d4e80
Revises: c4e7a1b9d203
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "2f6a9c1d4e80"
down_revision: Union[str, None] = "c4e7a1b9d203"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


MONEY_COLUMNS = {
    "properties": ("estimated_value",),
    "expenses": ("amount_excl_tax", "amount", "capital_component", "interest_component"),
    "business_costs": ("amount",),
    "scenarios": ("reference_cost", "estimated_cost", "implementation_cost", "transition_cost"),
    "energy_readings": ("cost",),
    "maintenance_work_orders": ("estimated_cost", "actual_cost"),
    "loans": ("principal", "outstanding_principal", "monthly_payment"),
    "leases": ("monthly_rent",),
    "rent_charges": ("rent_amount", "charges_amount", "total_amount"),
    "rent_payments": ("amount",),
    "bank_transactions": ("amount",),
    "contracts": ("amount",),
    "recommendations": ("potential_saving",),
    "agency_opportunities": ("amount",),
    "agency_mandates": ("fixed_fee",),
    "agency_comparables": ("sale_price",),
    "agency_estimates": ("low_value", "central_value", "high_value", "price_m2"),
    "agency_listings": ("asking_price",),
}


def _numeric() -> sa.Numeric:
    return sa.Numeric(14, 2, asdecimal=False)


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table, columns in MONEY_COLUMNS.items():
            for column in columns:
                op.execute(
                    sa.text(
                        f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
                        "TYPE NUMERIC(14, 2) "
                        f'USING ROUND("{column}"::numeric, 2)'
                    )
                )
        return

    for table, columns in MONEY_COLUMNS.items():
        with op.batch_alter_table(table) as batch_op:
            for column in columns:
                batch_op.alter_column(
                    column,
                    existing_type=sa.Float(),
                    type_=_numeric(),
                )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for table, columns in MONEY_COLUMNS.items():
            for column in columns:
                op.execute(
                    sa.text(
                        f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
                        "TYPE DOUBLE PRECISION "
                        f'USING "{column}"::double precision'
                    )
                )
        return

    for table, columns in MONEY_COLUMNS.items():
        with op.batch_alter_table(table) as batch_op:
            for column in columns:
                batch_op.alter_column(
                    column,
                    existing_type=_numeric(),
                    type_=sa.Float(),
                )
