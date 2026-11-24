"""Verificación por email, OAuth Google/Apple, aprobación comercios y membresías

Revision ID: 20261119_0002
Revises: 20261119_0001
Create Date: 2026-11-19 14:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261119_0002"
down_revision: str | None = "20261119_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Nuevas columnas en users (OAuth Google/Apple + verificación por correo)
    op.add_column(
        "users",
        sa.Column("auth_provider", sa.String(24), nullable=False, server_default="LOCAL"),
    )
    op.add_column(
        "users",
        sa.Column("provider_subject_id", sa.String(255), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.create_index("ix_users_provider_subject_id", "users", ["provider_subject_id"])

    # Marcar usuarios existentes (seed previos) como verificados
    op.execute("UPDATE users SET email_verified = TRUE")

    # 2. Tabla email_verification_codes
    op.create_table(
        "email_verification_codes",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("code", sa.String(6), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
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
    op.create_index("ix_email_verification_codes_user_id", "email_verification_codes", ["user_id"])
    op.create_index("ix_email_verification_codes_email", "email_verification_codes", ["email"])

    # 3. Nuevas columnas en merchants: activo, en_funcionamiento y approval_status
    op.add_column(
        "merchants",
        sa.Column("activo", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.add_column(
        "merchants",
        sa.Column(
            "en_funcionamiento", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
    )
    op.add_column(
        "merchants",
        sa.Column(
            "approval_status",
            sa.String(24),
            nullable=False,
            server_default="PENDING_APPROVAL",
        ),
    )
    op.create_index("ix_merchants_approval_status", "merchants", ["approval_status"])

    # Los comercios demo ya existentes en Neuquén quedan aprobados y en funcionamiento
    op.execute(
        "UPDATE merchants SET activo = is_active, en_funcionamiento = TRUE, approval_status = 'APPROVED'"
    )

    # 4. Tabla membership_pricing (montos mensual y anual configurables por Admin Global)
    op.create_table(
        "membership_pricing",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("monthly_price", sa.Numeric(12, 2), nullable=False, server_default="25000.00"),
        sa.Column("annual_price", sa.Numeric(12, 2), nullable=False, server_default="240000.00"),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ARS"),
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
    )
    op.execute(
        "INSERT INTO membership_pricing (monthly_price, annual_price, currency) VALUES (25000.00, 240000.00, 'ARS')"
    )

    # 5. Tabla membresias (registro de pagos mensuales / anuales de los comercios)
    op.create_table(
        "membresias",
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
        sa.Column("billing_cycle", sa.String(16), nullable=False, server_default="MONTHLY"),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="ARS"),
        sa.Column("status", sa.String(24), nullable=False, server_default="PAID"),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payment_method", sa.String(32), nullable=False, server_default="MERCADOPAGO"),
        sa.Column("payment_reference", sa.String(120), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "recorded_by",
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
    op.create_index("ix_membresias_merchant_id", "membresias", ["merchant_id"])
    op.create_index("ix_membresias_status", "membresias", ["status"])


def downgrade() -> None:
    op.drop_table("membresias")
    op.drop_table("membership_pricing")
    op.drop_index("ix_merchants_approval_status", table_name="merchants")
    op.drop_column("merchants", "approval_status")
    op.drop_column("merchants", "en_funcionamiento")
    op.drop_column("merchants", "activo")
    op.drop_table("email_verification_codes")
    op.drop_index("ix_users_provider_subject_id", table_name="users")
    op.drop_column("users", "email_verified")
    op.drop_column("users", "provider_subject_id")
    op.drop_column("users", "auth_provider")
