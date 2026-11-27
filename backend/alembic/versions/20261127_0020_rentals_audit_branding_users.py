"""Crea rental_items, rental_bookings, audit_history_logs, system_branding_config y last_login_at.

Revision ID: 20261127_0020
Revises: 20261127_0019
Create Date: 2026-11-27 14:25:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20261127_0020"
down_revision: str | None = "20261127_0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 1. Última conexión de usuario
    op.add_column(
        "users",
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 2. Branding / Logo oficial del sistema DC (DondeCompro)
    op.create_table(
        "system_branding_config",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "company_name",
            sa.String(length=120),
            nullable=False,
            server_default=sa.text("'DondeCompro'"),
        ),
        sa.Column("logo_url", sa.Text(), nullable=True),
        sa.Column("favicon_url", sa.Text(), nullable=True),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    # 3. Historial de modificaciones con estado anterior/nuevo y botón Deshacer
    op.create_table(
        "audit_history_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("table_name", sa.String(length=80), nullable=False),
        sa.Column("record_id", sa.String(length=80), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("previous_data", postgresql.JSONB(), nullable=True),
        sa.Column("new_data", postgresql.JSONB(), nullable=True),
        sa.Column("changed_fields", postgresql.JSONB(), nullable=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("user_email", sa.String(length=255), nullable=True),
        sa.Column("reverted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "idx_audit_history_table_created",
        "audit_history_logs",
        ["table_name", sa.text("created_at DESC")],
    )

    # 4. Alquileres: ítems con tarifas por hora / día / semana y reservas con calendario
    op.create_table(
        "rental_items",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("rate_hour", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("rate_day", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("rate_week", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column(
            "deposit_amount",
            sa.Numeric(precision=14, scale=2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column("is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("idx_rental_items_tenant", "rental_items", ["tenant_id"])

    op.create_table(
        "rental_bookings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rental_item_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("rental_items.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("customer_name", sa.String(length=180), nullable=False),
        sa.Column("customer_phone", sa.String(length=40), nullable=True),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("billing_unit", sa.String(length=16), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "status", sa.String(length=20), nullable=False, server_default=sa.text("'CONFIRMED'")
        ),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index(
        "idx_rental_bookings_item_dates",
        "rental_bookings",
        ["rental_item_id", "start_at", "end_at"],
    )


def downgrade() -> None:
    op.drop_index("idx_rental_bookings_item_dates", table_name="rental_bookings")
    op.drop_table("rental_bookings")
    op.drop_index("idx_rental_items_tenant", table_name="rental_items")
    op.drop_table("rental_items")
    op.drop_index("idx_audit_history_table_created", table_name="audit_history_logs")
    op.drop_table("audit_history_logs")
    op.drop_table("system_branding_config")
    op.drop_column("users", "last_login_at")
