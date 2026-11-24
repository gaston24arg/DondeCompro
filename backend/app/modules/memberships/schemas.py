from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import (
    AuthProvider,
    BillingMethodType,
    MembershipBillingCycle,
    MembershipPaymentStatus,
    MerchantApprovalStatus,
    OperatingMode,
)


class MembershipPricingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    monthly_price: Decimal
    annual_price: Decimal
    currency: str
    updated_at: datetime


class MembershipPricingUpdate(BaseModel):
    monthly_price: Decimal = Field(gt=0)
    annual_price: Decimal = Field(gt=0)
    currency: str = Field(default="ARS", min_length=3, max_length=3)


class MembresiaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    merchant_name: str | None = None
    billing_cycle: MembershipBillingCycle
    amount: Decimal
    currency: str
    status: MembershipPaymentStatus
    period_start: datetime
    period_end: datetime
    payment_method: str
    payment_reference: str | None
    notes: str | None
    paid_at: datetime | None
    created_at: datetime


class MerchantPayMembershipRequest(BaseModel):
    billing_cycle: MembershipBillingCycle = MembershipBillingCycle.MONTHLY
    payment_method: str = Field(default="MERCADOPAGO", max_length=32)
    payment_reference: str | None = Field(default=None, max_length=120)


class AdminRecordMembershipRequest(BaseModel):
    merchant_id: UUID
    billing_cycle: MembershipBillingCycle = MembershipBillingCycle.MONTHLY
    amount: Decimal | None = Field(
        default=None,
        gt=0,
        description="Si se omite, usa el valor mensual/anual configurado en membership_pricing",
    )
    payment_method: str = Field(default="MANUAL_ADMIN", max_length=32)
    payment_reference: str | None = Field(default=None, max_length=120)
    notes: str | None = None


class AdminMerchantSummaryOut(BaseModel):
    id: UUID
    business_name: str
    address_text: str
    city: str
    province: str
    latitude: float
    longitude: float
    whatsapp_number: str
    operating_mode: OperatingMode
    show_prices: bool
    activo: bool
    en_funcionamiento: bool
    approval_status: MerchantApprovalStatus
    rating_avg: Decimal
    review_count: int
    owner_name: str | None = None
    owner_email: str | None = None
    created_at: datetime


class AdminMerchantStatusUpdate(BaseModel):
    activo: bool | None = None
    en_funcionamiento: bool | None = None
    approval_status: MerchantApprovalStatus | None = None


class AdminConsumerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    full_name: str
    phone: str | None
    auth_provider: AuthProvider
    email_verified: bool
    is_active: bool
    created_at: datetime


# --- Configuración de Cuenta Receptora del Administrador Global ---
class PlatformPayoutPublicOut(BaseModel):
    account_holder_name: str
    tax_id: str | None = None
    bank_name: str | None = None
    cbu_cvu: str | None = None
    alias: str | None = None
    mp_collector_email: str | None = None
    support_email: str | None = None


class PlatformPayoutAdminOut(PlatformPayoutPublicOut):
    id: UUID
    mp_public_key: str | None = None
    has_mp_access_token: bool = False
    updated_at: datetime


class PlatformPayoutUpdate(BaseModel):
    account_holder_name: str = Field(min_length=2, max_length=180)
    tax_id: str | None = Field(default=None, max_length=32)
    bank_name: str | None = Field(default=None, max_length=120)
    cbu_cvu: str | None = Field(default=None, max_length=40)
    alias: str | None = Field(default=None, max_length=80)
    mp_collector_email: str | None = Field(default=None, max_length=255)
    mp_public_key: str | None = Field(default=None, max_length=255)
    mp_access_token: str | None = Field(
        default=None,
        description=(
            "Si se envía, se cifra con Fernet en base de datos. "
            "Dejar vacío para mantener el actual."
        ),
    )
    support_email: str | None = Field(default=None, max_length=255)


# --- Forma de Pago y Débito Automático de Membresía del Comercio ---
class MerchantBillingMethodUpsert(BaseModel):
    method_type: BillingMethodType
    auto_debit_enabled: bool = True
    billing_cycle: MembershipBillingCycle = MembershipBillingCycle.MONTHLY
    card_brand: str | None = Field(default=None, max_length=32)
    card_last4: str | None = Field(default=None, min_length=4, max_length=4, pattern=r"^\d{4}$")
    card_holder_name: str | None = Field(default=None, max_length=150)
    card_exp_month: int | None = Field(default=None, ge=1, le=12)
    card_exp_year: int | None = Field(default=None, ge=2025, le=2045)
    mp_payer_email: str | None = Field(default=None, max_length=255)


class MerchantBillingMethodOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    method_type: BillingMethodType
    auto_debit_enabled: bool
    billing_cycle: MembershipBillingCycle
    card_brand: str | None
    card_last4: str | None
    card_holder_name: str | None
    card_exp_month: int | None
    card_exp_year: int | None
    mp_payer_email: str | None
    mp_preapproval_id: str | None
    status: str
    next_billing_date: datetime | None
    updated_at: datetime
