from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin
from app.shared.enums import (
    ItemKind,
    PriceUpdateReason,
    ServicePriceType,
    StockMovementType,
    StockReferenceType,
)


class MerchantProduct(UUIDMixin, TimestampMixin, Base):
    """Selección de un producto del catálogo maestro ofrecido por un comercio."""

    __tablename__ = "merchant_products"
    __table_args__ = (
        UniqueConstraint(
            "merchant_id", "master_product_id", name="uq_merchant_products_merchant_master"
        ),
        Index("idx_merchant_products_merchant_available", "merchant_id", "is_available"),
    )

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    master_product_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("master_products.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    internal_sku: Mapped[str | None] = mapped_column(String(80), nullable=True)
    unit_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="UNIDAD", index=True
    )
    sale_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    cost_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="ARS")
    stock_qty: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), nullable=False, default=Decimal("0.0000")
    )
    min_stock_alert: Mapped[Decimal] = mapped_column(
        Numeric(12, 3), nullable=False, default=Decimal("0.000")
    )
    track_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    show_price_override: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    master_product = relationship("MasterProduct")


class MerchantService(UUIDMixin, TimestampMixin, Base):
    """Selección de un servicio del catálogo maestro ofrecido por un comercio."""

    __tablename__ = "merchant_services"
    __table_args__ = (
        UniqueConstraint(
            "merchant_id", "master_service_id", name="uq_merchant_services_merchant_master"
        ),
        Index("idx_merchant_services_merchant_available", "merchant_id", "is_available"),
    )

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    master_service_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("master_services.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    price_type: Mapped[ServicePriceType] = mapped_column(
        SAEnum(ServicePriceType, native_enum=False, length=24),
        nullable=False,
        default=ServicePriceType.FIXED,
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="ARS")
    duration_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    offers_home_service: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    show_price_override: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    merchant_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    master_service = relationship("MasterService")


class StockMovement(UUIDMixin, TimestampMixin, Base):
    """Kardex inmutable exclusivo de productos físicos."""

    __tablename__ = "stock_movements"

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    merchant_product_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchant_products.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    movement_type: Mapped[StockMovementType] = mapped_column(
        SAEnum(StockMovementType, native_enum=False, length=24),
        nullable=False,
    )
    qty_delta: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    balance_after: Mapped[Decimal] = mapped_column(Numeric(12, 3), nullable=False)
    reference_type: Mapped[StockReferenceType] = mapped_column(
        SAEnum(StockReferenceType, native_enum=False, length=24),
        nullable=False,
        default=StockReferenceType.MANUAL,
    )
    reference_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class PriceUpdateLog(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "price_update_logs"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(merchant_product_id, merchant_service_id) = 1",
            name="ck_price_update_logs_exactly_one_target",
        ),
    )

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    item_kind: Mapped[ItemKind] = mapped_column(
        SAEnum(ItemKind, native_enum=False, length=16),
        nullable=False,
    )
    merchant_product_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchant_products.id", ondelete="CASCADE"),
        nullable=True,
    )
    merchant_service_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchant_services.id", ondelete="CASCADE"),
        nullable=True,
    )
    old_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    new_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    reason: Mapped[PriceUpdateReason] = mapped_column(
        SAEnum(PriceUpdateReason, native_enum=False, length=24),
        nullable=False,
        default=PriceUpdateReason.MANUAL,
    )
    reference_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), nullable=True, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
