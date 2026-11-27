"""Modelos ORM para lotes de remarcación masiva de precios por porcentaje."""

from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin


class PriceAdjustmentBatch(UUIDMixin, TimestampMixin, Base):
    """Lote de remarcación masiva por porcentaje (PREVIEW -> COMMITTED -> REVERTED)."""

    __tablename__ = "price_adjustment_batches"

    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PREVIEW", index=True)
    filters_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    percentage: Mapped[Decimal] = mapped_column(Numeric(7, 2), nullable=False)
    apply_to: Mapped[str] = mapped_column(String(20), nullable=False, default="sale_price")
    target_margin_percent: Mapped[Decimal | None] = mapped_column(Numeric(7, 2), nullable=True)
    rounding_mode: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    affected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    committed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reverted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    items: Mapped[list["PriceAdjustmentItem"]] = relationship(
        "PriceAdjustmentItem",
        back_populates="batch",
        cascade="all, delete-orphan",
    )


class PriceAdjustmentItem(UUIDMixin, Base):
    """Detalle por artículo de un lote de remarcación masiva (permite reversión exacta)."""

    __tablename__ = "price_adjustment_items"

    batch_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("price_adjustment_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchant_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    product_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    brand_snapshot: Mapped[str | None] = mapped_column(String(120), nullable=True)
    previous_cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    new_cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    previous_sale_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    new_sale_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)

    batch: Mapped[PriceAdjustmentBatch] = relationship(
        "PriceAdjustmentBatch", back_populates="items"
    )
