from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.shared.enums import ItemKind, PaymentMethod, PaymentStatus, SaleStatus


class SaleItemIn(BaseModel):
    item_kind: ItemKind
    merchant_product_id: UUID | None = None
    merchant_service_id: UUID | None = None
    custom_name: str | None = Field(default=None, max_length=220)
    qty: Decimal = Field(default=Decimal("1.000"), gt=0)
    unit_price: Decimal | None = Field(
        default=None, ge=0, description="Si se omite, toma el precio actual del catálogo del local"
    )

    @model_validator(mode="after")
    def validate_item(self) -> "SaleItemIn":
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


class SalePaymentIn(BaseModel):
    method: PaymentMethod
    amount: Decimal = Field(gt=0)


class SaleCreateRequest(BaseModel):
    customer_name: str | None = Field(default=None, max_length=150)
    consumer_id: UUID | None = None
    discount_amount: Decimal = Field(default=Decimal("0.00"), ge=0)
    items: list[SaleItemIn] = Field(min_length=1, max_length=200)
    payments: list[SalePaymentIn] = Field(
        default_factory=list,
        description="Pagos inmediatos (CASH, MP_TRANSFER). Vacío si cobrarás por QR/POSNET.",
    )


class SaleItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    item_kind: ItemKind
    merchant_product_id: UUID | None
    merchant_service_id: UUID | None
    item_name_snapshot: str
    qty: Decimal
    unit_price: Decimal
    cost_snapshot: Decimal | None
    line_total: Decimal


class SalePaymentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    method: PaymentMethod
    amount: Decimal
    status: PaymentStatus
    mp_external_reference: str | None
    mp_payment_id: str | None
    mp_order_id: str | None
    mp_point_intent_id: str | None
    confirmed_at: datetime | None
    created_at: datetime


class SaleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    sale_number: str
    cashier_id: UUID | None
    consumer_id: UUID | None
    customer_name: str | None
    subtotal: Decimal
    discount_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    balance_due: Decimal
    status: SaleStatus
    review_token: str
    paid_at: datetime | None
    created_at: datetime
    items: list[SaleItemOut]
    payments: list[SalePaymentOut]


class SalesSummaryOut(BaseModel):
    total_sales_count: int
    paid_sales_count: int
    total_revenue: Decimal
    by_payment_method: dict[str, Decimal]


class EarningsPeriodOut(BaseModel):
    sales_count: int
    revenue: Decimal
    profit: Decimal


class EarningsOverviewOut(BaseModel):
    can_see_daily: bool
    can_see_monthly: bool
    today: EarningsPeriodOut | None = None
    month: EarningsPeriodOut | None = None


class DailySeriesPoint(BaseModel):
    date: str
    label: str
    revenue: Decimal
    profit: Decimal
    sales_count: int


class PaymentBreakdownItem(BaseModel):
    method: str
    label: str
    amount: Decimal
    count: int
    percent: float


class TopProductItem(BaseModel):
    name: str
    qty: Decimal
    revenue: Decimal
    profit: Decimal


class SellerRankingItem(BaseModel):
    seller_name: str
    sales_count: int
    revenue: Decimal


class StockHealthOut(BaseModel):
    healthy: int
    low_stock: int
    out_of_stock: int


class MerchantAlertItem(BaseModel):
    severity: str  # HIGH | MEDIUM | INFO
    category: str
    title: str
    detail: str


class MerchantAnalyticsOut(BaseModel):
    total_30d_revenue: Decimal
    total_30d_profit: Decimal
    total_30d_sales_count: int
    avg_ticket: Decimal
    quote_total: int
    quote_converted: int
    quote_conversion_rate: float
    stock_health: StockHealthOut
    daily_series: list[DailySeriesPoint]
    by_payment_method: list[PaymentBreakdownItem]
    top_products: list[TopProductItem]
    seller_ranking: list[SellerRankingItem]
    alerts: list[MerchantAlertItem]


class LocalDemandItem(BaseModel):
    term: str
    searches_count: int
    merchant_offers_it: bool


class LocalDemandOut(BaseModel):
    radius_km: int
    total_local_searches: int
    opportunities: list[LocalDemandItem]
    all_terms: list[LocalDemandItem]
