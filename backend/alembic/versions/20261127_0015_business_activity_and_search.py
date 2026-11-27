"""Agrega modalidad comercial business_activity a merchants e índice para búsqueda rápida.

Revision ID: 20261127_0015
Revises: 20261127_0014
Create Date: 2026-11-27 12:40:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261127_0015"
down_revision: str | None = "20261127_0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ACTIVITY_CHECK = (
    "business_activity IN ("
    "'VENTA_ARTICULOS', 'SERVICIOS', 'ARTICULOS_Y_SERVICIOS', "
    "'ALQUILER', 'ALQUILER_Y_SERVICIOS')"
)


def upgrade() -> None:
    op.add_column(
        "merchants",
        sa.Column(
            "business_activity",
            sa.String(length=32),
            nullable=False,
            server_default=sa.text("'ARTICULOS_Y_SERVICIOS'"),
        ),
    )
    op.create_check_constraint(
        "ck_merchants_business_activity",
        "merchants",
        _ACTIVITY_CHECK,
    )
    op.create_index(
        "idx_merchants_activity_active",
        "merchants",
        ["business_activity", "activo", "en_funcionamiento"],
    )


def downgrade() -> None:
    op.drop_index("idx_merchants_activity_active", table_name="merchants")
    op.drop_constraint("ck_merchants_business_activity", "merchants", type_="check")
    op.drop_column("merchants", "business_activity")
