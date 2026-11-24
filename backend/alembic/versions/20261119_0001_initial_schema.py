"""Esquema inicial DondeCompro (PostgreSQL + PostGIS + Catálogo Maestro Dual)

Revision ID: 20261119_0001
Revises:
Create Date: 2026-11-19 09:58:00
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261119_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Extensiones PostgreSQL
    op.execute('CREATE EXTENSION IF NOT EXISTS "pgcrypto"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "postgis"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "pg_trgm"')
    op.execute('CREATE EXTENSION IF NOT EXISTS "unaccent"')

    # 2. users
    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("global_role", sa.String(32), nullable=False, server_default="CONSUMER"),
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
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    # 3. subscription_plans
    op.create_table(
        "subscription_plans",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("code", sa.String(40), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("monthly_price", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ARS"),
        sa.Column("allowed_mode", sa.String(24), nullable=False, server_default="DIRECTORY"),
        sa.Column(
            "features",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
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

    # 4. merchants
    op.create_table(
        "merchants",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("business_name", sa.String(180), nullable=False),
        sa.Column("slug", sa.String(200), nullable=False, unique=True),
        sa.Column("tax_id", sa.String(32), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("address_text", sa.String(255), nullable=False),
        sa.Column("city", sa.String(120), nullable=False),
        sa.Column("province", sa.String(120), nullable=False),
        sa.Column(
            "location",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("whatsapp_number", sa.String(32), nullable=False),
        sa.Column("operating_mode", sa.String(24), nullable=False, server_default="DIRECTORY"),
        sa.Column("show_prices", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("rating_avg", sa.Numeric(3, 2), nullable=False, server_default="0.00"),
        sa.Column("review_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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
    op.create_index(
        "idx_merchants_location_gist", "merchants", ["location"], postgresql_using="gist"
    )
    op.create_index("ix_merchants_city", "merchants", ["city"])

    # 5. merchant_users
    op.create_table(
        "merchant_users",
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
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(32), nullable=False, server_default="OWNER"),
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
        sa.UniqueConstraint("merchant_id", "user_id", name="uq_merchant_users_merchant_user"),
    )
    op.create_index("ix_merchant_users_merchant_id", "merchant_users", ["merchant_id"])
    op.create_index("ix_merchant_users_user_id", "merchant_users", ["user_id"])

    # 6. merchant_hours
    op.create_table(
        "merchant_hours",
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
        sa.Column("day_of_week", sa.SmallInteger(), nullable=False),
        sa.Column("open_time", sa.Time(), nullable=True),
        sa.Column("close_time", sa.Time(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_merchant_hours_dow"),
    )
    op.create_index("ix_merchant_hours_merchant_id", "merchant_hours", ["merchant_id"])

    # 7. merchant_special_hours
    op.create_table(
        "merchant_special_hours",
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
        sa.Column("special_date", sa.Date(), nullable=False),
        sa.Column("open_time", sa.Time(), nullable=True),
        sa.Column("close_time", sa.Time(), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("reason", sa.String(200), nullable=True),
    )
    op.create_index(
        "ix_merchant_special_hours_merchant_id", "merchant_special_hours", ["merchant_id"]
    )
    op.create_index("ix_merchant_special_hours_date", "merchant_special_hours", ["special_date"])

    # 8. merchant_subscriptions
    op.create_table(
        "merchant_subscriptions",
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
            "plan_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("subscription_plans.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(24), nullable=False, server_default="TRIAL"),
        sa.Column("current_period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("mp_preapproval_id", sa.String(120), nullable=True),
        sa.Column("auto_renew", sa.Boolean(), nullable=False, server_default=sa.text("true")),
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
        "ix_merchant_subscriptions_merchant_id", "merchant_subscriptions", ["merchant_id"]
    )

    # 9. categories
    op.create_table(
        "categories",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "parent_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scope", sa.String(16), nullable=False, server_default="PRODUCT"),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(140), nullable=False, unique=True),
        sa.Column("icon", sa.String(80), nullable=True),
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

    # 10. master_products (Tabla general única de productos)
    op.create_table(
        "master_products",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("brand", sa.String(120), nullable=True),
        sa.Column("model", sa.String(120), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("ean_barcode", sa.String(64), nullable=True, unique=True),
        sa.Column("unit_measure", sa.String(16), nullable=False, server_default="UNIT"),
        sa.Column("default_image_url", sa.String(500), nullable=True),
        sa.Column(
            "synonyms",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "suggested_by_merchant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        "idx_master_products_search_vector",
        "master_products",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.create_index(
        "idx_master_products_name_trgm",
        "master_products",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index("ix_master_products_category_id", "master_products", ["category_id"])

    # 11. master_services (Tabla general única de servicios)
    op.create_table(
        "master_services",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "category_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("categories.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("billing_unit", sa.String(16), nullable=False, server_default="FIXED"),
        sa.Column("default_duration_minutes", sa.Integer(), nullable=True),
        sa.Column(
            "is_home_service_eligible",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("default_image_url", sa.String(500), nullable=True),
        sa.Column(
            "synonyms",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("search_vector", postgresql.TSVECTOR(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "suggested_by_merchant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
        "idx_master_services_search_vector",
        "master_services",
        ["search_vector"],
        postgresql_using="gin",
    )
    op.create_index(
        "idx_master_services_name_trgm",
        "master_services",
        ["name"],
        postgresql_using="gin",
        postgresql_ops={"name": "gin_trgm_ops"},
    )
    op.create_index("ix_master_services_category_id", "master_services", ["category_id"])

    # Triggers automáticos de search_vector (español + unaccent) para productos y servicios maestros
    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_update_master_product_search_vector()
        RETURNS trigger AS $$
        BEGIN
            NEW.search_vector :=
                setweight(to_tsvector('spanish', unaccent(coalesce(NEW.name, ''))), 'A') ||
                setweight(to_tsvector('spanish', unaccent(coalesce(NEW.brand, '') || ' ' || coalesce(NEW.model, ''))), 'B') ||
                setweight(to_tsvector('spanish', unaccent(array_to_string(coalesce(NEW.synonyms, '{}'::text[]), ' '))), 'A') ||
                setweight(to_tsvector('spanish', unaccent(coalesce(NEW.description, ''))), 'C');
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER master_products_search_vector_trg
        BEFORE INSERT OR UPDATE OF name, brand, model, synonyms, description
        ON master_products
        FOR EACH ROW EXECUTE FUNCTION trg_update_master_product_search_vector()
        """
    )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION trg_update_master_service_search_vector()
        RETURNS trigger AS $$
        BEGIN
            NEW.search_vector :=
                setweight(to_tsvector('spanish', unaccent(coalesce(NEW.name, ''))), 'A') ||
                setweight(to_tsvector('spanish', unaccent(array_to_string(coalesce(NEW.synonyms, '{}'::text[]), ' '))), 'A') ||
                setweight(to_tsvector('spanish', unaccent(coalesce(NEW.description, ''))), 'C');
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        """
        CREATE TRIGGER master_services_search_vector_trg
        BEFORE INSERT OR UPDATE OF name, synonyms, description
        ON master_services
        FOR EACH ROW EXECUTE FUNCTION trg_update_master_service_search_vector()
        """
    )

    # 12. merchant_products
    op.create_table(
        "merchant_products",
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
            "master_product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("master_products.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("internal_sku", sa.String(80), nullable=True),
        sa.Column("sale_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("cost_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ARS"),
        sa.Column("stock_qty", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
        sa.Column("min_stock_alert", sa.Numeric(12, 3), nullable=False, server_default="0.000"),
        sa.Column("track_stock", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("show_price_override", sa.Boolean(), nullable=True),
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
        sa.UniqueConstraint(
            "merchant_id", "master_product_id", name="uq_merchant_products_merchant_master"
        ),
    )
    op.create_index(
        "idx_merchant_products_merchant_available",
        "merchant_products",
        ["merchant_id", "is_available"],
    )
    op.create_index(
        "ix_merchant_products_master_product_id", "merchant_products", ["master_product_id"]
    )

    # 13. merchant_services
    op.create_table(
        "merchant_services",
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
            "master_service_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("master_services.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("price", sa.Numeric(12, 2), nullable=True),
        sa.Column("price_type", sa.String(24), nullable=False, server_default="FIXED"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ARS"),
        sa.Column("duration_minutes", sa.Integer(), nullable=True),
        sa.Column(
            "offers_home_service", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("show_price_override", sa.Boolean(), nullable=True),
        sa.Column("merchant_notes", sa.Text(), nullable=True),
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
        sa.UniqueConstraint(
            "merchant_id", "master_service_id", name="uq_merchant_services_merchant_master"
        ),
    )
    op.create_index(
        "idx_merchant_services_merchant_available",
        "merchant_services",
        ["merchant_id", "is_available"],
    )
    op.create_index(
        "ix_merchant_services_master_service_id", "merchant_services", ["master_service_id"]
    )

    # 14. stock_movements
    op.create_table(
        "stock_movements",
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
            "merchant_product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_products.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("movement_type", sa.String(24), nullable=False),
        sa.Column("qty_delta", sa.Numeric(12, 3), nullable=False),
        sa.Column("balance_after", sa.Numeric(12, 3), nullable=False),
        sa.Column("reference_type", sa.String(24), nullable=False, server_default="MANUAL"),
        sa.Column("reference_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_stock_movements_merchant_id", "stock_movements", ["merchant_id"])
    op.create_index("ix_stock_movements_product_id", "stock_movements", ["merchant_product_id"])

    # 15. price_update_logs
    op.create_table(
        "price_update_logs",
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
        sa.Column("item_kind", sa.String(16), nullable=False),
        sa.Column(
            "merchant_product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_products.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "merchant_service_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_services.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("old_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("new_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("reason", sa.String(24), nullable=False, server_default="MANUAL"),
        sa.Column(
            "updated_by",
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.CheckConstraint(
            "num_nonnulls(merchant_product_id, merchant_service_id) = 1",
            name="ck_price_update_logs_exactly_one_target",
        ),
    )
    op.create_index("ix_price_update_logs_merchant_id", "price_update_logs", ["merchant_id"])

    # 16. sales
    op.create_table(
        "sales",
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
        sa.Column("sale_number", sa.String(40), nullable=False),
        sa.Column(
            "cashier_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "consumer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("customer_name", sa.String(150), nullable=True),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("discount_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING_PAYMENT"),
        sa.Column("review_token", sa.String(64), nullable=False, unique=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.UniqueConstraint("merchant_id", "sale_number", name="uq_sales_merchant_number"),
    )
    op.create_index("ix_sales_merchant_id", "sales", ["merchant_id"])
    op.create_index("ix_sales_status", "sales", ["status"])

    # 17. quotes
    op.create_table(
        "quotes",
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
        sa.Column("quote_number", sa.String(40), nullable=False),
        sa.Column("customer_name", sa.String(150), nullable=True),
        sa.Column("customer_phone", sa.String(40), nullable=True),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("discount_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("total_amount", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
        sa.Column("valid_until", sa.Date(), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="DRAFT"),
        sa.Column(
            "converted_sale_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sales.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint("merchant_id", "quote_number", name="uq_quotes_merchant_number"),
    )
    op.create_index("ix_quotes_merchant_id", "quotes", ["merchant_id"])

    # 18. quote_items
    op.create_table(
        "quote_items",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "quote_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("quotes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("item_kind", sa.String(16), nullable=False),
        sa.Column(
            "merchant_product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "merchant_service_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_services.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("item_name_snapshot", sa.String(220), nullable=False),
        sa.Column("qty", sa.Numeric(12, 3), nullable=False, server_default="1.000"),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint(
            "num_nonnulls(merchant_product_id, merchant_service_id) <= 1",
            name="ck_quote_items_max_one_ref",
        ),
    )
    op.create_index("ix_quote_items_quote_id", "quote_items", ["quote_id"])

    # 19. sale_items
    op.create_table(
        "sale_items",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "sale_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sales.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("item_kind", sa.String(16), nullable=False),
        sa.Column(
            "merchant_product_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_products.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "merchant_service_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchant_services.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("item_name_snapshot", sa.String(220), nullable=False),
        sa.Column("qty", sa.Numeric(12, 3), nullable=False, server_default="1.000"),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("cost_snapshot", sa.Numeric(12, 2), nullable=True),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.CheckConstraint(
            "num_nonnulls(merchant_product_id, merchant_service_id) <= 1",
            name="ck_sale_items_max_one_ref",
        ),
    )
    op.create_index("ix_sale_items_sale_id", "sale_items", ["sale_id"])

    # 20. sale_payments
    op.create_table(
        "sale_payments",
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
            "sale_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sales.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("method", sa.String(24), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="PENDING"),
        sa.Column("mp_external_reference", sa.String(120), nullable=True, unique=True),
        sa.Column("mp_payment_id", sa.String(80), nullable=True),
        sa.Column("mp_order_id", sa.String(80), nullable=True),
        sa.Column("mp_point_intent_id", sa.String(120), nullable=True),
        sa.Column("raw_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index("ix_sale_payments_sale_id", "sale_payments", ["sale_id"])
    op.create_index("ix_sale_payments_mp_payment_id", "sale_payments", ["mp_payment_id"])

    # 21. merchant_mp_configs
    op.create_table(
        "merchant_mp_configs",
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
            unique=True,
        ),
        sa.Column("mp_user_id", sa.String(80), nullable=True),
        sa.Column("access_token_enc", sa.Text(), nullable=True),
        sa.Column("refresh_token_enc", sa.Text(), nullable=True),
        sa.Column("token_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("mp_store_id", sa.String(80), nullable=True),
        sa.Column("mp_pos_id", sa.String(80), nullable=True),
        sa.Column("mp_qr_external_id", sa.String(100), nullable=True),
        sa.Column("point_devices", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_connected", sa.Boolean(), nullable=False, server_default=sa.text("false")),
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

    # 22. mp_webhook_events
    op.create_table(
        "mp_webhook_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("mp_event_id", sa.String(120), nullable=False, unique=True),
        sa.Column("topic", sa.String(80), nullable=False),
        sa.Column(
            "merchant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("processed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("error_log", sa.Text(), nullable=True),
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
    op.create_index("ix_mp_webhook_events_processed", "mp_webhook_events", ["processed"])

    # 23. reviews
    op.create_table(
        "reviews",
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
            "consumer_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "sale_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("sales.id", ondelete="SET NULL"),
            nullable=True,
            unique=True,
        ),
        sa.Column("rating", sa.SmallInteger(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column(
            "is_verified_purchase", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
        sa.Column("merchant_reply", sa.Text(), nullable=True),
        sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="PUBLISHED"),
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
        sa.CheckConstraint("rating >= 1 AND rating <= 5", name="ck_reviews_rating_range"),
    )
    op.create_index("ix_reviews_merchant_id", "reviews", ["merchant_id"])
    op.create_index("ix_reviews_consumer_id", "reviews", ["consumer_id"])


def downgrade() -> None:
    op.drop_table("reviews")
    op.drop_table("mp_webhook_events")
    op.drop_table("merchant_mp_configs")
    op.drop_table("sale_payments")
    op.drop_table("sale_items")
    op.drop_table("quote_items")
    op.drop_table("quotes")
    op.drop_table("sales")
    op.drop_table("price_update_logs")
    op.drop_table("stock_movements")
    op.drop_table("merchant_services")
    op.drop_table("merchant_products")
    op.execute("DROP TRIGGER IF EXISTS master_services_search_vector_trg ON master_services")
    op.execute("DROP FUNCTION IF EXISTS trg_update_master_service_search_vector()")
    op.execute("DROP TRIGGER IF EXISTS master_products_search_vector_trg ON master_products")
    op.execute("DROP FUNCTION IF EXISTS trg_update_master_product_search_vector()")
    op.drop_table("master_services")
    op.drop_table("master_products")
    op.drop_table("categories")
    op.drop_table("merchant_subscriptions")
    op.drop_table("merchant_special_hours")
    op.drop_table("merchant_hours")
    op.drop_table("merchant_users")
    op.drop_table("merchants")
    op.drop_table("subscription_plans")
    op.drop_table("users")
