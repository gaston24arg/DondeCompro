"""Cuenta receptora SaaS (Admin) y medios de pago / débito automático de comercios

Revision ID: 20261120_0005
Revises: 20261120_0004
Create Date: 2026-11-20 13:57:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261120_0005"
down_revision: str | None = "20261120_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Tabla platform_payout_config (datos de cobro/depósito del Administrador Global)
    op.create_table(
        "platform_payout_config",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("account_holder_name", sa.String(180), nullable=False, server_default=""),
        sa.Column("tax_id", sa.String(32), nullable=True),
        sa.Column("bank_name", sa.String(120), nullable=True),
        sa.Column("cbu_cvu", sa.String(40), nullable=True),
        sa.Column("alias", sa.String(80), nullable=True),
        sa.Column("mp_collector_email", sa.String(255), nullable=True),
        sa.Column("mp_public_key", sa.String(255), nullable=True),
        sa.Column("mp_access_token_enc", sa.Text(), nullable=True),
        sa.Column("support_email", sa.String(255), nullable=True),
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
        """
        INSERT INTO platform_payout_config (
            account_holder_name, bank_name, alias, mp_collector_email, support_email
        ) VALUES (
            'DondeCompro SaaS', 'Mercado Pago', 'DONDECOMPRO.NQN',
            'pagos@dondecompro.app', 'soporte@dondecompro.app'
        )
        """
    )

    # 2. Tabla merchant_billing_methods (forma de pago y débito automático de membresía)
    op.create_table(
        "merchant_billing_methods",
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
        sa.Column(
            "method_type", sa.String(32), nullable=False, server_default="MERCADOPAGO_ACCOUNT"
        ),
        sa.Column("auto_debit_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("billing_cycle", sa.String(16), nullable=False, server_default="MONTHLY"),
        sa.Column("card_brand", sa.String(32), nullable=True),
        sa.Column("card_last4", sa.String(4), nullable=True),
        sa.Column("card_holder_name", sa.String(150), nullable=True),
        sa.Column("card_exp_month", sa.SmallInteger(), nullable=True),
        sa.Column("card_exp_year", sa.SmallInteger(), nullable=True),
        sa.Column("provider_card_token", sa.String(255), nullable=True),
        sa.Column("mp_payer_email", sa.String(255), nullable=True),
        sa.Column("mp_preapproval_id", sa.String(120), nullable=True),
        sa.Column("status", sa.String(24), nullable=False, server_default="ACTIVE"),
        sa.Column("next_billing_date", sa.DateTime(timezone=True), nullable=True),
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
        "ix_merchant_billing_methods_merchant_id",
        "merchant_billing_methods",
        ["merchant_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_table("merchant_billing_methods")
    op.drop_table("platform_payout_config")
