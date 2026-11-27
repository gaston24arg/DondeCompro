"""Incorpora columna unit_type con restricción CHECK de 7 valores en MAYÚSCULA.

Revision ID: 20261127_0013
Revises: 20261127_0012
Create Date: 2026-11-27 10:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261127_0013"
down_revision: str | None = "20261127_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UNIT_CHECK_EXPR = (
    "unit_type IN ("
    "'UNIDAD', 'LITROS', 'CENTIMETROS', 'METROS CUADRADOS', "
    "'GRAMOS', 'MILIGRAMOS', 'MILILITROS')"
)


def upgrade() -> None:
    # 1. Catálogo Maestro Global
    op.add_column(
        "global_catalog_products",
        sa.Column(
            "unit_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'UNIDAD'"),
        ),
    )
    op.create_check_constraint(
        "ck_global_catalog_products_unit_type",
        "global_catalog_products",
        _UNIT_CHECK_EXPR,
    )
    op.create_index(
        "ix_global_catalog_products_unit_type",
        "global_catalog_products",
        ["unit_type"],
    )

    # 2. Inventario / Artículos del Comercio
    op.add_column(
        "merchant_products",
        sa.Column(
            "unit_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'UNIDAD'"),
        ),
    )
    op.create_check_constraint(
        "ck_merchant_products_unit_type",
        "merchant_products",
        _UNIT_CHECK_EXPR,
    )
    op.create_index(
        "ix_merchant_products_unit_type",
        "merchant_products",
        ["unit_type"],
    )


def downgrade() -> None:
    op.drop_index("ix_merchant_products_unit_type", table_name="merchant_products")
    op.drop_constraint("ck_merchant_products_unit_type", "merchant_products", type_="check")
    op.drop_column("merchant_products", "unit_type")

    op.drop_index("ix_global_catalog_products_unit_type", table_name="global_catalog_products")
    op.drop_constraint(
        "ck_global_catalog_products_unit_type", "global_catalog_products", type_="check"
    )
    op.drop_column("global_catalog_products", "unit_type")
