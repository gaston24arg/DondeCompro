from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin


class MerchantMpConfig(UUIDMixin, TimestampMixin, Base):
    """Credenciales OAuth de Mercado Pago por comercio inquilino (tokens cifrados con Fernet)."""

    __tablename__ = "merchant_mp_configs"

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    mp_user_id: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    access_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    refresh_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    mp_store_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mp_pos_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mp_qr_external_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    point_devices: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    is_connected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class MpWebhookEvent(UUIDMixin, TimestampMixin, Base):
    """Registro idempotente de eventos recibidos desde webhooks de Mercado Pago."""

    __tablename__ = "mp_webhook_events"

    mp_event_id: Mapped[str] = mapped_column(String(120), unique=True, nullable=False, index=True)
    topic: Mapped[str] = mapped_column(String(80), nullable=False)
    merchant_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    processed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    error_log: Mapped[str | None] = mapped_column(Text, nullable=True)
