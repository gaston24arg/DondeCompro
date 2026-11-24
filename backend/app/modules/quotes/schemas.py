from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.sales.schemas import SalePaymentIn
from app.shared.enums import ItemKind, QuoteStatus


class QuoteItemIn(BaseModel):
    item_kind: ItemKind
    merchant_product_id: UUID | None = None
    merchant_service_id: UUID | None = None
    custom_name: str | None = Field(default=None, max_length=220)
    qty: Decimal = Field(default=Decimal("1.000"), gt=0)
    unit_price: Decimal | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_item(self) -> "QuoteItemIn":
        if self.item_kind == ItemKind.PRODUCT and self.merchant_product_id is None:
            raise ValueError("merchant_product_id es obligatorio cuando item_kind=PRODUCT.")
        if self.item_kind == ItemKind.SERVICE and self.merchant_service_id is None:
            raise ValueError("merchant_service_id es obligatorio cuando item_kind=SERVICE.")
        if self.item_kind == ItemKind.CUSTOM:
            if not self.custom_name or self.unit_price is None:
                raise ValueError(
                    "custom_name y unit_price son obligatorios cuando item_kind=CUSTOM."
                )
        return self


class QuoteCreateRequest(BaseModel):
    customer_name: str | None = Field(default=None, max_length=150)
    customer_phone: str | None = Field(default=None, max_length=40)
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    valid_until: date | None = None
    notes: str | None = None
    items: list[QuoteItemIn] = Field(min_length=1, max_length=200)


class QuoteStatusUpdate(BaseModel):
    status: QuoteStatus


class QuoteConvertRequest(BaseModel):
    payments: list[SalePaymentIn] = Field(default_factory=list)


class QuoteItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    item_kind: ItemKind
    merchant_product_id: UUID | None
    merchant_service_id: UUID | None
    item_name_snapshot: str
    qty: Decimal
    unit_price: Decimal
    line_total: Decimal


class QuoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    quote_number: str
    customer_name: str | None
    customer_phone: str | None
    subtotal: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    valid_until: date | None
    status: QuoteStatus
    converted_sale_id: UUID | None
    notes: str | None
    whatsapp_share_url: str | None
    created_at: datetime
    items: list[QuoteItemOut]
