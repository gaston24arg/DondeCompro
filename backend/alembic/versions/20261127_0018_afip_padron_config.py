"""Agrega configuración de Padrón ARCA (búsqueda de proveedores) a merchant_afip_configs.

Revision ID: 20261127_0018
Revises: 20261127_0017
Create Date: 2026-11-27 13:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261127_0018"
down_revision: str | None = "20261127_0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "merchant_afip_configs",
        sa.Column(
            "padron_enabled",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column(
        "merchant_afip_configs",
        sa.Column(
            "padron_service",
            sa.String(length=40),
            nullable=False,
            server_default=sa.text("'ws_sr_constancia_inscripcion'"),
        ),
    )
    op.add_column(
        "merchant_afip_configs",
        sa.Column(
            "padron_environment",
            sa.String(length=16),
            nullable=False,
            server_default=sa.text("'HOMOLOGACION'"),
        ),
    )
    op.add_column(
        "merchant_afip_configs",
        sa.Column(
            "padron_use_same_cert",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "merchant_afip_configs",
        sa.Column("padron_cert_pem_encrypted", sa.Text(), nullable=True),
    )
    op.add_column(
        "merchant_afip_configs",
        sa.Column("padron_private_key_encrypted", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("merchant_afip_configs", "padron_private_key_encrypted")
    op.drop_column("merchant_afip_configs", "padron_cert_pem_encrypted")
    op.drop_column("merchant_afip_configs", "padron_use_same_cert")
    op.drop_column("merchant_afip_configs", "padron_environment")
    op.drop_column("merchant_afip_configs", "padron_service")
    op.drop_column("merchant_afip_configs", "padron_enabled")
