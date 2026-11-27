from datetime import date, time
from decimal import Decimal
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin
from app.shared.enums import BusinessActivity, MerchantApprovalStatus, OperatingMode


class Merchant(UUIDMixin, TimestampMixin, Base):
    __tablename__ = "merchants"
    __table_args__ = (Index("idx_merchants_location_gist", "location", postgresql_using="gist"),)

    business_name: Mapped[str] = mapped_column(String(180), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    invoice_business_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    storefront_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    logo_image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    tax_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    address_text: Mapped[str] = mapped_column(String(255), nullable=False)
    city: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    province: Mapped[str] = mapped_column(String(120), nullable=False)
    location: Mapped[object] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False),
        nullable=False,
    )
    whatsapp_number: Mapped[str] = mapped_column(String(32), nullable=False)
    operating_mode: Mapped[OperatingMode] = mapped_column(
        SAEnum(OperatingMode, native_enum=False, length=24),
        nullable=False,
        default=OperatingMode.DIRECTORY,
    )
    business_activity: Mapped[BusinessActivity] = mapped_column(
        SAEnum(BusinessActivity, native_enum=False, length=32),
        nullable=False,
        default=BusinessActivity.ARTICULOS_Y_SERVICIOS,
    )
    show_prices: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    rating_avg: Mapped[Decimal] = mapped_column(
        Numeric(3, 2), nullable=False, default=Decimal("0.00")
    )
    review_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    # Columnas explícitas de gobierno y membresía del comercio
    activo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    en_funcionamiento: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approval_status: Mapped[MerchantApprovalStatus] = mapped_column(
        SAEnum(MerchantApprovalStatus, native_enum=False, length=24),
        nullable=False,
        default=MerchantApprovalStatus.PENDING_APPROVAL,
        index=True,
    )
    # Permisos configurables por el Supervisor para visibilidad de ganancias en perfil Vendedor
    vendedor_can_see_daily_earnings: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True
    )
    vendedor_can_see_monthly_earnings: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    allow_negative_stock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    staff_members = relationship("MerchantUser", back_populates="merchant")
    hours = relationship("MerchantHour", back_populates="merchant", cascade="all, delete-orphan")
    special_hours = relationship(
        "MerchantSpecialHour", back_populates="merchant", cascade="all, delete-orphan"
    )
    rubro_links = relationship(
        "MerchantRubro", back_populates="merchant", cascade="all, delete-orphan"
    )


class MerchantRubro(UUIDMixin, Base):
    """Relación N:M entre comercios y rubros (un comercio puede tener más de un rubro)."""

    __tablename__ = "merchant_rubros"
    __table_args__ = (
        Index("uq_merchant_rubros_merchant_rubro", "merchant_id", "rubro_id", unique=True),
    )

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    rubro_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("rubros.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    merchant = relationship("Merchant", back_populates="rubro_links")
    rubro = relationship("Rubro")


class MerchantHour(UUIDMixin, Base):
    """Soporta horario cortado (múltiples franjas por day_of_week: 0=Lunes .. 6=Domingo)."""

    __tablename__ = "merchant_hours"
    __table_args__ = (
        CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_merchant_hours_dow"),
    )

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    day_of_week: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    open_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    close_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    merchant = relationship("Merchant", back_populates="hours")


class MerchantSpecialHour(UUIDMixin, Base):
    __tablename__ = "merchant_special_hours"

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    special_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    open_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    close_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    reason: Mapped[str | None] = mapped_column(String(200), nullable=True)

    merchant = relationship("Merchant", back_populates="special_hours")
