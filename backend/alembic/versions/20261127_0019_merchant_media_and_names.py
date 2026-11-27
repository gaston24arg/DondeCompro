"""Agrega display_name, invoice_business_name, storefront_image_url y logo_image_url a merchants.

Revision ID: 20261127_0019
Revises: 20261127_0018
Create Date: 2026-11-27 13:55:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261127_0019"
down_revision: str | None = "20261127_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("merchants", sa.Column("display_name", sa.String(length=180), nullable=True))
    op.add_column(
        "merchants", sa.Column("invoice_business_name", sa.String(length=180), nullable=True)
    )
    op.add_column("merchants", sa.Column("storefront_image_url", sa.Text(), nullable=True))
    op.add_column("merchants", sa.Column("logo_image_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("merchants", "logo_image_url")
    op.drop_column("merchants", "storefront_image_url")
    op.drop_column("merchants", "invoice_business_name")
    op.drop_column("merchants", "display_name")
