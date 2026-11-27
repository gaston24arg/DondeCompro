"""Tablas price_adjustment_batches / price_adjustment_items y campos de auditoría en price_update_logs.

Revision ID: 20261127_0011
Revises: 20261126_0010
Create Date: 2026-11-27 08:50:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261127_0011"
down_revision: str | None = "20261126_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "price_adjustment_batches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'PREVIEW'"),
        ),
        sa.Column(
            "filters_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("percentage", sa.Numeric(7, 2), nullable=False),
        sa.Column(
            "apply_to",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'sale_price'"),
        ),
        sa.Column("target_margin_percent", sa.Numeric(7, 2), nullable=True),
        sa.Column(
            "rounding_mode",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'none'"),
        ),
        sa.Column("affected_count", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("committed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reverted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "ix_price_adjustment_batches_tenant_id",
        "price_adjustment_batches",
        ["tenant_id"],
    )
    op.create_index(
        "ix_price_adjustment_batches_status",
        "price_adjustment_batches",
        ["status"],
    )

    op.create_table(
        "price_adjustment_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "batch_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("price_adjustment_batches.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("product_name_snapshot", sa.String(length=255), nullable=False),
        sa.Column("brand_snapshot", sa.String(length=120), nullable=True),
        sa.Column("previous_cost_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("new_cost_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("previous_sale_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("new_sale_price", sa.Numeric(12, 2), nullable=True),
    )
    op.create_index(
        "ix_price_adjustment_items_batch_id",
        "price_adjustment_items",
        ["batch_id"],
    )
    op.create_index(
        "ix_price_adjustment_items_product_id",
        "price_adjustment_items",
        ["product_id"],
    )

    # Extensión no destructiva en price_update_logs para vincular batch_id y origen
    op.add_column(
        "price_update_logs",
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.add_column(
        "price_update_logs",
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_index(
        "ix_price_update_logs_reference_id",
        "price_update_logs",
        ["reference_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_price_update_logs_reference_id", table_name="price_update_logs")
    op.drop_column("price_update_logs", "notes")
    op.drop_column("price_update_logs", "reference_id")

    op.drop_index("ix_price_adjustment_items_product_id", table_name="price_adjustment_items")
    op.drop_index("ix_price_adjustment_items_batch_id", table_name="price_adjustment_items")
    op.drop_table("price_adjustment_items")

    op.drop_index("ix_price_adjustment_batches_status", table_name="price_adjustment_batches")
    op.drop_index("ix_price_adjustment_batches_tenant_id", table_name="price_adjustment_batches")
    op.drop_table("price_adjustment_batches")
