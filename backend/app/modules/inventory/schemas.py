from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.shared.enums import (
    PriceUpdateReason,
    ServicePriceType,
    StockMovementType,
    StockReferenceType,
    UnitMeasure,
)
from app.shared.utils import (
    normalize_barcode_or_none,
    normalize_unit_type,
    normalize_upper,
)


class QuickCreateProductRequest(BaseModel):
    category_id: UUID
    rubro_id: UUID | None = None
    name: str = Field(min_length=2, max_length=200)
    brand: str | None = Field(default=None, max_length=120)
    ean_barcode: str | None = Field(default=None, max_length=64)
    unit_measure: UnitMeasure = UnitMeasure.UNIT
    unit_type: str = "UNIDAD"
    internal_sku: str | None = Field(default=None, max_length=80)
    sale_price: Decimal = Field(ge=0)
    cost_price: Decimal | None = Field(default=None, ge=0)
    stock_qty: Decimal = Field(default=Decimal("0.000"), ge=0)
    min_stock_alert: Decimal = Field(default=Decimal("0.000"), ge=0)
    synonyms: list[str] = Field(default_factory=list)

    @field_validator("name", "brand", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v

    @field_validator("ean_barcode", mode="before")
    @classmethod
    def _norm_ean(cls, v: object) -> object:
        return normalize_barcode_or_none(v) if isinstance(v, str) else v

    @field_validator("unit_type", mode="before")
    @classmethod
    def _norm_unit_type(cls, v: object) -> str:
        return normalize_unit_type(v if isinstance(v, str) else None)


class MerchantProductSelectIn(BaseModel):
    master_product_id: UUID
    internal_sku: str | None = Field(default=None, max_length=80)
    unit_type: str = "UNIDAD"
    sale_price: Decimal | None = Field(default=None, ge=0)
    cost_price: Decimal | None = Field(default=None, ge=0)
    currency: str = Field(default="ARS", min_length=3, max_length=3)
    stock_qty: Decimal = Field(default=Decimal("0.000"), ge=0)
    min_stock_alert: Decimal = Field(default=Decimal("0.000"), ge=0)
    track_stock: bool | None = None
    is_available: bool = True
    show_price_override: bool | None = None

    @field_validator("unit_type", mode="before")
    @classmethod
    def _norm_unit_type(cls, v: object) -> str:
        return normalize_unit_type(v if isinstance(v, str) else None)


class MerchantProductBulkSelectRequest(BaseModel):
    items: list[MerchantProductSelectIn] = Field(min_length=1, max_length=200)


class MerchantProductUpdate(BaseModel):
    internal_sku: str | None = Field(default=None, max_length=80)
    unit_type: str | None = None
    sale_price: Decimal | None = Field(default=None, ge=0)
    cost_price: Decimal | None = Field(default=None, ge=0)
    min_stock_alert: Decimal | None = Field(default=None, ge=0)
    track_stock: bool | None = None
    is_available: bool | None = None
    show_price_override: bool | None = None

    @field_validator("unit_type", mode="before")
    @classmethod
    def _norm_unit_type(cls, v: object) -> str | None:
        if v is None:
            return None
        return normalize_unit_type(v if isinstance(v, str) else str(v))


class MerchantProductOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    master_product_id: UUID
    master_name: str
    master_brand: str | None
    master_ean_barcode: str | None
    master_unit_measure: str
    unit_type: str = "UNIDAD"
    internal_sku: str | None
    sale_price: Decimal | None
    cost_price: Decimal | None
    currency: str
    stock_qty: Decimal
    min_stock_alert: Decimal
    track_stock: bool
    is_available: bool
    show_price_override: bool | None
    updated_at: datetime


class MerchantServiceSelectIn(BaseModel):
    master_service_id: UUID
    price: Decimal | None = Field(default=None, ge=0)
    price_type: ServicePriceType = ServicePriceType.FIXED
    currency: str = Field(default="ARS", min_length=3, max_length=3)
    duration_minutes: int | None = Field(default=None, ge=5, le=10080)
    offers_home_service: bool = False
    is_available: bool = True
    show_price_override: bool | None = None
    merchant_notes: str | None = None


class MerchantServiceBulkSelectRequest(BaseModel):
    items: list[MerchantServiceSelectIn] = Field(min_length=1, max_length=200)


class MerchantServiceUpdate(BaseModel):
    price: Decimal | None = Field(default=None, ge=0)
    price_type: ServicePriceType | None = None
    duration_minutes: int | None = Field(default=None, ge=5, le=10080)
    offers_home_service: bool | None = None
    is_available: bool | None = None
    show_price_override: bool | None = None
    merchant_notes: str | None = None


class MerchantServiceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    master_service_id: UUID
    master_name: str
    master_billing_unit: str
    price: Decimal | None
    price_type: ServicePriceType
    currency: str
    duration_minutes: int | None
    offers_home_service: bool
    is_available: bool
    show_price_override: bool | None
    merchant_notes: str | None
    updated_at: datetime


# --- Etapa 2: Kardex de Stock y Actualización Masiva de Precios ---
class StockAdjustmentRequest(BaseModel):
    merchant_product_id: UUID
    movement_type: Literal[
        StockMovementType.IN_PURCHASE,
        StockMovementType.ADJUSTMENT_IN,
        StockMovementType.ADJUSTMENT_OUT,
        StockMovementType.RETURN,
    ]
    qty: Decimal = Field(gt=0, description="Cantidad positiva del movimiento")
    notes: str | None = Field(default=None, max_length=500)


class StockMovementOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_product_id: UUID
    movement_type: StockMovementType
    qty_delta: Decimal
    balance_after: Decimal
    reference_type: StockReferenceType
    reference_id: UUID | None
    notes: str | None
    created_by: UUID | None
    created_at: datetime


class BulkPriceUpdateRequest(BaseModel):
    target: Literal["PRODUCT", "SERVICE", "ALL"] = "PRODUCT"
    category_id: UUID | None = None
    item_ids: list[UUID] | None = None
    percent_delta: Decimal | None = Field(
        default=None, ge=Decimal("-90"), le=Decimal("500"), description="Ej: 15 para +15%"
    )
    fixed_delta: Decimal | None = Field(default=None, description="Ej: 500 para +$500")
    round_to: int | None = Field(
        default=None, ge=1, le=10000, description="Redondeo opcional al múltiplo (ej. 10, 50, 100)"
    )
    reason: PriceUpdateReason = PriceUpdateReason.BULK_PERCENT

    @model_validator(mode="after")
    def check_delta(self) -> "BulkPriceUpdateRequest":
        if (self.percent_delta is None) == (self.fixed_delta is None):
            raise ValueError("Debés indicar exactamente uno de: percent_delta o fixed_delta.")
        return self


class BulkPriceUpdateResponse(BaseModel):
    updated_products: int
    updated_services: int
    total_updated: int
