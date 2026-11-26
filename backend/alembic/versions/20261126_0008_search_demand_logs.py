"""Tabla search_demand_logs (PostGIS) para Radar de Demanda Insatisfecha.

Revision ID: 20261126_0008
Revises: 20261124_0007
Create Date: 2026-11-26
"""

from collections.abc import Sequence

import geoalchemy2
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261126_0008"
down_revision: str | None = "20261124_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "search_demand_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("query_term", sa.String(length=120), nullable=False),
        sa.Column("norm_term", sa.String(length=120), nullable=False),
        sa.Column(
            "location",
            geoalchemy2.Geography(geometry_type="POINT", srid=4326),
            nullable=False,
        ),
        sa.Column("results_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_search_demand_logs_norm_term", "search_demand_logs", ["norm_term"])
    op.create_index("ix_search_demand_logs_created_at", "search_demand_logs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_search_demand_logs_created_at", table_name="search_demand_logs")
    op.drop_index("ix_search_demand_logs_norm_term", table_name="search_demand_logs")
    op.drop_table("search_demand_logs")
