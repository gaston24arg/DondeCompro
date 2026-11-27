"""Crea tabla kardex_movements, allow_negative_stock en merchants y stock_qty NUMERIC(14,4).

Revision ID: 20261127_0014
Revises: 20261127_0013
Create Date: 2026-11-27 11:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261127_0014"
down_revision: str | None = "20261127_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UNIT_CHECK_EXPR = (
    "unit_type IN ("
    "'UNIDAD', 'LITROS', 'CENTIMETROS', 'METROS CUADRADOS', "
    "'GRAMOS', 'MILIGRAMOS', 'MILILITROS')"
)


def upgrade() -> None:
    # 1. Política de stock negativo por comercio
    op.add_column(
        "merchants",
        sa.Column(
            "allow_negative_stock",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )

    # 2. Alinear precisión de stock en merchant_products a NUMERIC(14, 4)
    op.alter_column(
        "merchant_products",
        "stock_qty",
        existing_type=sa.Numeric(precision=12, scale=3),
        type_=sa.Numeric(precision=14, scale=4),
        existing_nullable=False,
    )

    # 3. Tabla inmutable kardex_movements
    op.create_table(
        "kardex_movements",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("barcode", sa.String(length=20), nullable=True),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column(
            "unit_type",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'UNIDAD'"),
        ),
        sa.Column("movement_type", sa.String(length=30), nullable=False),
        sa.Column("quantity_delta", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("previous_stock", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("resulting_stock", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("reason_code", sa.String(length=40), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(_UNIT_CHECK_EXPR, name="ck_kardex_movements_unit_type"),
    )

    op.create_index(
        "idx_kardex_tenant_created",
        "kardex_movements",
        ["tenant_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "idx_kardex_tenant_product_created",
        "kardex_movements",
        ["tenant_id", "product_id", sa.text("created_at DESC")],
    )
    op.create_index(
        "idx_kardex_tenant_barcode",
        "kardex_movements",
        ["tenant_id", "barcode"],
        postgresql_where=sa.text("barcode IS NOT NULL"),
    )
    op.create_index(
        "idx_kardex_tenant_movement_type",
        "kardex_movements",
        ["tenant_id", "movement_type"],
    )
    op.create_index(
        "idx_kardex_tenant_unit_type",
        "kardex_movements",
        ["tenant_id", "unit_type"],
    )


def downgrade() -> None:
    op.drop_index("idx_kardex_tenant_unit_type", table_name="kardex_movements")
    op.drop_index("idx_kardex_tenant_movement_type", table_name="kardex_movements")
    op.drop_index("idx_kardex_tenant_barcode", table_name="kardex_movements")
    op.drop_index("idx_kardex_tenant_product_created", table_name="kardex_movements")
    op.drop_index("idx_kardex_tenant_created", table_name="kardex_movements")
    op.drop_table("kardex_movements")

    op.alter_column(
        "merchant_products",
        "stock_qty",
        existing_type=sa.Numeric(precision=14, scale=4),
        type_=sa.Numeric(precision=12, scale=3),
        existing_nullable=False,
    )
    op.drop_column("merchants", "allow_negative_stock")
