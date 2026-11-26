"""Taxonomía comercial de 3 niveles y Catálogo Maestro Global de productos.

Revision ID: 20261126_0009
Revises: 20261126_0008
Create Date: 2026-11-26 12:05:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261126_0009"
down_revision: str | None = "20261126_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Garantizar extensión pg_trgm para búsquedas parciales y tolerantes a typos
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

    # Nivel 1: Rubros comerciales
    op.create_table(
        "catalog_rubros",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("icon", sa.String(length=80), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        sa.UniqueConstraint("slug", name="uq_catalog_rubros_slug"),
    )
    op.create_index("ix_catalog_rubros_slug", "catalog_rubros", ["slug"], unique=True)

    # Nivel 2: Categorías por rubro
    op.create_table(
        "catalog_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "rubro_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_rubros.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(length=140), nullable=False),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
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
        sa.UniqueConstraint("slug", name="uq_catalog_categories_slug"),
    )
    op.create_index("ix_catalog_categories_rubro_id", "catalog_categories", ["rubro_id"])
    op.create_index("ix_catalog_categories_slug", "catalog_categories", ["slug"], unique=True)

    # Nivel 3: Subcategorías por categoría
    op.create_table(
        "catalog_subcategories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_categories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=140), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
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
        sa.UniqueConstraint("slug", name="uq_catalog_subcategories_slug"),
    )
    op.create_index(
        "ix_catalog_subcategories_category_id", "catalog_subcategories", ["category_id"]
    )
    op.create_index(
        "ix_catalog_subcategories_slug", "catalog_subcategories", ["slug"], unique=True
    )

    # Catálogo Maestro Global desacoplado del inventario/precios por comercio
    op.create_table(
        "global_catalog_products",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("barcode", sa.String(length=20), nullable=False),
        sa.Column("canonical_name", sa.String(length=255), nullable=False),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column(
            "rubro_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_rubros.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "subcategory_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("catalog_subcategories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("presentation", sa.String(length=50), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column(
            "source",
            sa.String(length=50),
            nullable=False,
            server_default=sa.text("'manual_verified'"),
        ),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
        sa.UniqueConstraint("barcode", name="uq_global_catalog_products_barcode"),
    )
    op.create_index(
        "ix_global_catalog_products_barcode",
        "global_catalog_products",
        ["barcode"],
        unique=True,
    )
    op.create_index("ix_global_catalog_products_brand", "global_catalog_products", ["brand"])
    op.create_index(
        "ix_global_catalog_products_rubro_id", "global_catalog_products", ["rubro_id"]
    )
    op.create_index(
        "ix_global_catalog_products_category_id", "global_catalog_products", ["category_id"]
    )
    op.create_index(
        "ix_global_catalog_products_subcategory_id", "global_catalog_products", ["subcategory_id"]
    )
    # Índices GIN pg_trgm sobre canonical_name y brand
    op.create_index(
        "idx_global_catalog_products_name_trgm",
        "global_catalog_products",
        ["canonical_name"],
        postgresql_using="gin",
        postgresql_ops={"canonical_name": "gin_trgm_ops"},
    )
    op.create_index(
        "idx_global_catalog_products_brand_trgm",
        "global_catalog_products",
        ["brand"],
        postgresql_using="gin",
        postgresql_ops={"brand": "gin_trgm_ops"},
    )


def downgrade() -> None:
    op.drop_index("idx_global_catalog_products_brand_trgm", table_name="global_catalog_products")
    op.drop_index("idx_global_catalog_products_name_trgm", table_name="global_catalog_products")
    op.drop_index("ix_global_catalog_products_subcategory_id", table_name="global_catalog_products")
    op.drop_index("ix_global_catalog_products_category_id", table_name="global_catalog_products")
    op.drop_index("ix_global_catalog_products_rubro_id", table_name="global_catalog_products")
    op.drop_index("ix_global_catalog_products_brand", table_name="global_catalog_products")
    op.drop_index("ix_global_catalog_products_barcode", table_name="global_catalog_products")
    op.drop_table("global_catalog_products")

    op.drop_index("ix_catalog_subcategories_slug", table_name="catalog_subcategories")
    op.drop_index("ix_catalog_subcategories_category_id", table_name="catalog_subcategories")
    op.drop_table("catalog_subcategories")

    op.drop_index("ix_catalog_categories_slug", table_name="catalog_categories")
    op.drop_index("ix_catalog_categories_rubro_id", table_name="catalog_categories")
    op.drop_table("catalog_categories")

    op.drop_index("ix_catalog_rubros_slug", table_name="catalog_rubros")
    op.drop_table("catalog_rubros")
