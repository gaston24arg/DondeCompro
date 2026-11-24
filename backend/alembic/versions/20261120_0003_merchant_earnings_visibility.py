"""Permisos de visibilidad de ganancias (día/mes) para perfil Vendedor

Revision ID: 20261120_0003
Revises: 20261119_0002
Create Date: 2026-11-20 10:28:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261120_0003"
down_revision: str | None = "20261119_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "merchants",
        sa.Column(
            "vendedor_can_see_daily_earnings",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
    )
    op.add_column(
        "merchants",
        sa.Column(
            "vendedor_can_see_monthly_earnings",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )


def downgrade() -> None:
    op.drop_column("merchants", "vendedor_can_see_monthly_earnings")
    op.drop_column("merchants", "vendedor_can_see_daily_earnings")
