"""dinheiro em numeric

Revision ID: 1a6a27adecb5
Revises: 0dad38ebc758
Create Date: 2026-12-21

Converte as colunas de dinheiro de Float para Numeric(10, 2), arredondando os
valores existentes para centavos (os dados são preservados).
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision = "1a6a27adecb5"
down_revision = "0dad38ebc758"
branch_labels = None
depends_on = None

MONEY_COLUMNS = (
    ("products", "purchase_value", True),
    ("products", "sale_value", False),
    ("sells", "total_value", False),
    ("sells", "received_value", True),
    ("sells", "change", True),
    ("sold_items", "unit_value", False),
    ("sold_items", "total_value", False),
)


def upgrade():
    for table, column, nullable in MONEY_COLUMNS:
        op.alter_column(
            table,
            column,
            existing_type=sa.Float(),
            type_=sa.Numeric(10, 2),
            existing_nullable=nullable,
            postgresql_using=f'round("{column}"::numeric, 2)',
        )


def downgrade():
    for table, column, nullable in MONEY_COLUMNS:
        op.alter_column(
            table,
            column,
            existing_type=sa.Numeric(10, 2),
            type_=sa.Float(),
            existing_nullable=nullable,
            postgresql_using=f'"{column}"::double precision',
        )
