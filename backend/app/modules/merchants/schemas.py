from datetime import datetime, time
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.modules.catalog.schemas import RubroOut
from app.services.content_moderation import assert_clean_text
from app.shared.enums import (
    BusinessActivity,
    MerchantApprovalStatus,
    MerchantRole,
    OperatingMode,
    ServicePriceType,
)


class MerchantHourIn(BaseModel):
    day_of_week: int = Field(ge=0, le=6, description="0=Lunes .. 6=Domingo")
    open_time: time | None = None
    close_time: time | None = None
    is_closed: bool = False

    @model_validator(mode="after")
    def validate_times(self) -> "MerchantHourIn":
        if not self.is_closed:
            if self.open_time is None or self.close_time is None:
                raise ValueError("open_time y close_time son obligatorios cuando is_closed=False.")
            if self.open_time >= self.close_time:
                raise ValueError("open_time debe ser menor que close_time.")
        return self


class MerchantHourOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    day_of_week: int
    open_time: time | None
    close_time: time | None
    is_closed: bool


class MerchantCreate(BaseModel):
    business_name: str = Field(min_length=2, max_length=180)
    display_name: str | None = Field(default=None, max_length=180)
    invoice_business_name: str | None = Field(default=None, max_length=180)
    tax_id: str | None = Field(default=None, max_length=32)
    description: str | None = None
    address_text: str = Field(min_length=3, max_length=255)
    city: str = Field(min_length=2, max_length=120)
    province: str = Field(min_length=2, max_length=120)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    whatsapp_number: str = Field(min_length=6, max_length=32)
    operating_mode: OperatingMode = OperatingMode.DIRECTORY
    business_activity: BusinessActivity = BusinessActivity.ARTICULOS_Y_SERVICIOS
    show_prices: bool = True
    rubro_ids: list[UUID] = Field(
        default_factory=list, description="Uno o más rubros asignados al comercio"
    )
    hours: list[MerchantHourIn] = Field(default_factory=list)

    @field_validator("business_name", "display_name", "invoice_business_name", "description")
    @classmethod
    def _moderate_fields(cls, v: str | None) -> str | None:
        return assert_clean_text(v, "comercio")


class MerchantUpdate(BaseModel):
    business_name: str | None = Field(default=None, min_length=2, max_length=180)
    display_name: str | None = Field(default=None, max_length=180)
    invoice_business_name: str | None = Field(default=None, max_length=180)
    storefront_image_url: str | None = None
    logo_image_url: str | None = None
    tax_id: str | None = Field(default=None, max_length=32)
    description: str | None = None
    address_text: str | None = Field(default=None, min_length=3, max_length=255)
    city: str | None = Field(default=None, min_length=2, max_length=120)
    province: str | None = Field(default=None, min_length=2, max_length=120)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    whatsapp_number: str | None = Field(default=None, min_length=6, max_length=32)
    operating_mode: OperatingMode | None = None
    business_activity: BusinessActivity | None = None
    show_prices: bool | None = None
    vendedor_can_see_daily_earnings: bool | None = None
    vendedor_can_see_monthly_earnings: bool | None = None
    rubro_ids: list[UUID] | None = None

    @field_validator("business_name", "description")
    @classmethod
    def _moderate_fields(cls, v: str | None) -> str | None:
        return assert_clean_text(v, "comercio")


class MerchantOut(BaseModel):
    id: UUID
    business_name: str
    display_name: str | None = None
    invoice_business_name: str | None = None
    storefront_image_url: str | None = None
    logo_image_url: str | None = None
    slug: str
    tax_id: str | None
    description: str | None
    address_text: str
    city: str
    province: str
    latitude: float
    longitude: float
    whatsapp_number: str
    whatsapp_url: str
    operating_mode: OperatingMode
    business_activity: BusinessActivity
    show_prices: bool
    rating_avg: Decimal
    review_count: int
    is_verified: bool
    is_active: bool
    activo: bool
    en_funcionamiento: bool
    approval_status: MerchantApprovalStatus
    vendedor_can_see_daily_earnings: bool
    vendedor_can_see_monthly_earnings: bool
    my_role: MerchantRole | None = None
    is_open_now: bool
    today_hours: list[dict[str, str]]
    rubros: list[RubroOut] = []
    hours: list[MerchantHourOut] = []


class PublicProductOfferingOut(BaseModel):
    merchant_product_id: UUID
    master_product_id: UUID
    name: str
    brand: str | None
    unit_measure: str
    visible_price: Decimal | None
    currency: str
    price_on_request: bool
    in_stock: bool


class PublicServiceOfferingOut(BaseModel):
    merchant_service_id: UUID
    master_service_id: UUID
    name: str
    billing_unit: str
    price_type: ServicePriceType
    visible_price: Decimal | None
    currency: str
    price_on_request: bool
    duration_minutes: int | None
    offers_home_service: bool
    merchant_notes: str | None


class MerchantPublicProfileOut(BaseModel):
    merchant: MerchantOut
    products: list[PublicProductOfferingOut]
    services: list[PublicServiceOfferingOut]


# --- Sub-usuarios del Comercio (Máx. 6: 1 Supervisor + hasta 5 Vendedores) ---
class StaffCreateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=40)
    role: Literal[MerchantRole.SUPERVISOR, MerchantRole.VENDEDOR] = MerchantRole.VENDEDOR


class StaffUpdateRequest(BaseModel):
    role: Literal[MerchantRole.SUPERVISOR, MerchantRole.VENDEDOR] | None = None
    is_active: bool | None = None


class StaffMemberOut(BaseModel):
    id: UUID
    user_id: UUID
    full_name: str
    email: str
    phone: str | None
    role: MerchantRole
    is_active: bool
    created_at: datetime


class StaffListResponse(BaseModel):
    max_subusers: int = 6
    max_supervisors: int = 1
    used_subusers: int
    used_supervisors: int
    members: list[StaffMemberOut]
