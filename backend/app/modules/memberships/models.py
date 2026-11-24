from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Numeric, SmallInteger, String, Text
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin
from app.shared.enums import BillingMethodType, MembershipBillingCycle, MembershipPaymentStatus


class MembershipPricing(UUIDMixin, TimestampMixin, Base):
    """Configuración global de montos de membresía (mensual y anual) gestionada por el Admin."""

    __tablename__ = "membership_pricing"

    monthly_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("25000.00")
    )
    annual_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False, default=Decimal("240000.00")
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="ARS")
    updated_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class Membresia(UUIDMixin, TimestampMixin, Base):
    """Registro de pagos de membresía mensual o anual de cada comercio."""

    __tablename__ = "membresias"

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    billing_cycle: Mapped[MembershipBillingCycle] = mapped_column(
        SAEnum(MembershipBillingCycle, native_enum=False, length=16),
        nullable=False,
        default=MembershipBillingCycle.MONTHLY,
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="ARS")
    status: Mapped[MembershipPaymentStatus] = mapped_column(
        SAEnum(MembershipPaymentStatus, native_enum=False, length=24),
        nullable=False,
        default=MembershipPaymentStatus.PAID,
        index=True,
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    payment_method: Mapped[str] = mapped_column(String(32), nullable=False, default="MERCADOPAGO")
    payment_reference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    recorded_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class PlatformPayoutConfig(UUIDMixin, TimestampMixin, Base):
    """Datos de la cuenta receptora donde se depositan las membresías (configurada por Admin)."""

    __tablename__ = "platform_payout_config"

    account_holder_name: Mapped[str] = mapped_column(String(180), nullable=False, default="")
    tax_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    bank_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    cbu_cvu: Mapped[str | None] = mapped_column(String(40), nullable=True)
    alias: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mp_collector_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mp_public_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mp_access_token_enc: Mapped[str | None] = mapped_column(Text, nullable=True)
    support_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    updated_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


class MerchantBillingMethod(UUIDMixin, TimestampMixin, Base):
    """Medio de pago y débito automático de membresía configurado por cada comercio (PCI-safe)."""

    __tablename__ = "merchant_billing_methods"

    merchant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    method_type: Mapped[BillingMethodType] = mapped_column(
        SAEnum(BillingMethodType, native_enum=False, length=32),
        nullable=False,
        default=BillingMethodType.MERCADOPAGO_ACCOUNT,
    )
    auto_debit_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    billing_cycle: Mapped[MembershipBillingCycle] = mapped_column(
        SAEnum(MembershipBillingCycle, native_enum=False, length=16),
        nullable=False,
        default=MembershipBillingCycle.MONTHLY,
    )
    # Datos no sensibles de tarjeta (nunca almacenar PAN completo ni CVV)
    card_brand: Mapped[str | None] = mapped_column(String(32), nullable=True)
    card_last4: Mapped[str | None] = mapped_column(String(4), nullable=True)
    card_holder_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    card_exp_month: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    card_exp_year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    provider_card_token: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Cuenta Mercado Pago vinculada para débito recurrente
    mp_payer_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    mp_preapproval_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="ACTIVE")
    next_billing_date: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
