"""Tabla geocoding_cache (TTL 30 días) para minimizar llamadas a APIs de mapas.

Revision ID: 20261124_0007
Revises: 20261124_0006
Create Date: 2026-11-24
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261124_0007"
down_revision: str | None = "20261124_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "geocoding_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("query_key", sa.String(length=300), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("candidates_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_geocoding_cache_query_key", "geocoding_cache", ["query_key"], unique=True)
    op.create_index("ix_geocoding_cache_expires_at", "geocoding_cache", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_geocoding_cache_expires_at", table_name="geocoding_cache")
    op.drop_index("ix_geocoding_cache_query_key", table_name="geocoding_cache")
    op.drop_table("geocoding_cache")
