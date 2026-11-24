"""Rubros para productos maestros, servicios maestros y comercios (N:M)

Revision ID: 20261120_0004
Revises: 20261120_0003
Create Date: 2026-11-20 11:54:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261120_0004"
down_revision: str | None = "20261120_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Tabla rubros
    op.create_table(
        "rubros",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("slug", sa.String(140), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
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
    )
    op.create_index("ix_rubros_slug", "rubros", ["slug"], unique=True)

    # 2. Columna rubro_id en master_products y master_services
    op.add_column(
        "master_products",
        sa.Column(
            "rubro_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rubros.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    op.create_index("ix_master_products_rubro_id", "master_products", ["rubro_id"])

    op.add_column(
        "master_services",
        sa.Column(
            "rubro_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rubros.id", ondelete="RESTRICT"),
            nullable=True,
        ),
    )
    op.create_index("ix_master_services_rubro_id", "master_services", ["rubro_id"])

    # 3. Tabla puente N:M merchant_rubros (un comercio puede tener varios rubros)
    op.create_table(
        "merchant_rubros",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "merchant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rubro_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rubros.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index(
        "uq_merchant_rubros_merchant_rubro",
        "merchant_rubros",
        ["merchant_id", "rubro_id"],
        unique=True,
    )
    op.create_index("ix_merchant_rubros_merchant_id", "merchant_rubros", ["merchant_id"])
    op.create_index("ix_merchant_rubros_rubro_id", "merchant_rubros", ["rubro_id"])

    # 4. Rubros base iniciales
    op.execute(
        """
        INSERT INTO rubros (name, slug, description) VALUES
            ('Ferretería y Construcción', 'ferreteria-construccion', 'Corralones, ferreterías y materiales de obra'),
            ('Pinturería y Decoración', 'pintureria-decoracion', 'Pinturas, revestimientos y accesorios'),
            ('Electricidad e Iluminación', 'electricidad-iluminacion', 'Insumos eléctricos y luminarias'),
            ('Servicios para el Hogar', 'servicios-hogar', 'Electricistas, plomeros, técnicos y mantenimiento'),
            ('Almacén y Supermercado', 'almacen-supermercado', 'Alimentos, bebidas y artículos de consumo diario'),
            ('Farmacia y Salud', 'farmacia-salud', 'Farmacias, perfumería y cuidado personal'),
            ('Indumentaria y Calzado', 'indumentaria-calzado', 'Ropa, calzado y accesorios'),
            ('Tecnología y Celulares', 'tecnologia-celulares', 'Electrónica, informática y telefonía'),
            ('Automotor y Repuestos', 'automotor-repuestos', 'Repuestos, lubricentros y talleres mecánicos'),
            ('Gastronomía y Panadería', 'gastronomia-panaderia', 'Comidas, panaderías y cafeterías')
        ON CONFLICT (slug) DO NOTHING
        """
    )

    # 5. Backfill automático de rubros en productos, servicios y comercios existentes
    op.execute(
        """
        UPDATE master_products
        SET rubro_id = (SELECT id FROM rubros WHERE slug = 'pintureria-decoracion' LIMIT 1)
        WHERE rubro_id IS NULL AND lower(name) LIKE '%pintura%'
        """
    )
    op.execute(
        """
        UPDATE master_products
        SET rubro_id = (SELECT id FROM rubros WHERE slug = 'ferreteria-construccion' LIMIT 1)
        WHERE rubro_id IS NULL
        """
    )
    op.execute(
        """
        UPDATE master_services
        SET rubro_id = (SELECT id FROM rubros WHERE slug = 'servicios-hogar' LIMIT 1)
        WHERE rubro_id IS NULL
        """
    )
    # Asignar rubros acordes a todos los comercios existentes
    op.execute(
        """
        INSERT INTO merchant_rubros (merchant_id, rubro_id)
        SELECT m.id, r.id
        FROM merchants m
        JOIN rubros r ON r.slug IN ('ferreteria-construccion', 'servicios-hogar')
        ON CONFLICT DO NOTHING
        """
    )
    op.execute(
        """
        INSERT INTO merchant_rubros (merchant_id, rubro_id)
        SELECT m.id, r.id
        FROM merchants m
        JOIN rubros r ON r.slug = 'pintureria-decoracion'
        WHERE lower(m.business_name) LIKE '%pinturer%' OR lower(m.business_name) LIKE '%alto valle%'
        ON CONFLICT DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_table("merchant_rubros")
    op.drop_index("ix_master_services_rubro_id", table_name="master_services")
    op.drop_column("master_services", "rubro_id")
    op.drop_index("ix_master_products_rubro_id", table_name="master_products")
    op.drop_column("master_products", "rubro_id")
    op.drop_table("rubros")
