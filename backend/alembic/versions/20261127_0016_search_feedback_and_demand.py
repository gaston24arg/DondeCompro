"""Crea tabla search_feedback_logs para encuesta post-búsqueda y demanda insatisfecha.

Revision ID: 20261127_0016
Revises: 20261127_0015
Create Date: 2026-11-27 12:45:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261127_0016"
down_revision: str | None = "20261127_0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "search_feedback_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("search_terms", sa.Text(), nullable=False),
        sa.Column("scope", sa.String(length=16), nullable=False, server_default=sa.text("'ALL'")),
        sa.Column("found", sa.Boolean(), nullable=False),
        sa.Column(
            "merchant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("rating", sa.SmallInteger(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("unmet_item_name", sa.String(length=255), nullable=True),
        sa.Column("city", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "idx_search_feedback_found_created",
        "search_feedback_logs",
        ["found", sa.text("created_at DESC")],
    )
    op.create_index(
        "idx_search_feedback_unmet",
        "search_feedback_logs",
        ["unmet_item_name"],
        postgresql_where=sa.text("unmet_item_name IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("idx_search_feedback_unmet", table_name="search_feedback_logs")
    op.drop_index("idx_search_feedback_found_created", table_name="search_feedback_logs")
    op.drop_table("search_feedback_logs")
