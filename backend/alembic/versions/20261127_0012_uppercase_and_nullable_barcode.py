"""Reglas globales: normalización a MAYÚSCULAS, barcode nullable UNIQUE y extensión unaccent.

Revision ID: 20261127_0012
Revises: 20261127_0011
Create Date: 2026-11-27 10:05:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261127_0012"
down_revision: str | None = "20261127_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Garantizar extensión unaccent para búsquedas sin tildes
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent;")

    # Regla 2: permitir barcode NULL manteniendo restricción UNIQUE en PostgreSQL
    op.alter_column("global_catalog_products", "barcode", nullable=True)

    # Limpiar cadenas vacías o solo espacios a NULL
    op.execute(
        "UPDATE global_catalog_products SET barcode = NULL WHERE TRIM(COALESCE(barcode, '')) = '';"
    )
    op.execute(
        "UPDATE master_products SET ean_barcode = NULL WHERE TRIM(COALESCE(ean_barcode, '')) = '';"
    )

    # Regla 1: normalizar todos los registros existentes a UPPER(TRIM(...))
    op.execute("UPDATE catalog_rubros SET name = UPPER(TRIM(name));")
    op.execute("UPDATE catalog_categories SET name = UPPER(TRIM(name));")
    op.execute("UPDATE catalog_subcategories SET name = UPPER(TRIM(name));")

    op.execute(
        """
        UPDATE global_catalog_products
        SET canonical_name = UPPER(TRIM(canonical_name)),
            brand = CASE WHEN brand IS NOT NULL AND TRIM(brand) <> '' THEN UPPER(TRIM(brand)) ELSE NULL END,
            presentation = CASE WHEN presentation IS NOT NULL AND TRIM(presentation) <> '' THEN UPPER(TRIM(presentation)) ELSE NULL END;
        """
    )

    op.execute("UPDATE rubros SET name = UPPER(TRIM(name));")
    op.execute("UPDATE categories SET name = UPPER(TRIM(name));")

    op.execute(
        """
        UPDATE master_products
        SET name = UPPER(TRIM(name)),
            brand = CASE WHEN brand IS NOT NULL AND TRIM(brand) <> '' THEN UPPER(TRIM(brand)) ELSE NULL END,
            model = CASE WHEN model IS NOT NULL AND TRIM(model) <> '' THEN UPPER(TRIM(model)) ELSE NULL END;
        """
    )
    op.execute("UPDATE master_services SET name = UPPER(TRIM(name));")

    op.execute(
        """
        UPDATE price_adjustment_items
        SET product_name_snapshot = UPPER(TRIM(product_name_snapshot)),
            brand_snapshot = CASE WHEN brand_snapshot IS NOT NULL AND TRIM(brand_snapshot) <> '' THEN UPPER(TRIM(brand_snapshot)) ELSE NULL END;
        """
    )


def downgrade() -> None:
    # No se revierte la normalización de mayúsculas ni el nullable si existen filas con barcode NULL
    pass
