"""Esquemas Pydantic v2 para remarcación masiva de precios por porcentaje."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

ApplyToTarget = Literal["sale_price", "cost_price"]
RoundingMode = Literal["none", "round_10", "round_50", "round_100"]


class BulkPricePreviewRequest(BaseModel):
    percentage: Decimal = Field(
        ...,
        ge=Decimal("-95.00"),
        le=Decimal("1000.00"),
        description="Porcentaje de ajuste (positivo = aumento, negativo = descuento).",
    )
    apply_to: ApplyToTarget = "sale_price"
    target_margin_percent: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        le=Decimal("1000.00"),
        description="Margen objetivo sobre costo al usar apply_to='cost_price'.",
    )
    rounding_mode: RoundingMode = "none"
    rubro_id: UUID | None = None
    category_id: UUID | None = None
    subcategory_id: UUID | None = None
    brand: str | None = Field(default=None, max_length=100)
    only_active: bool = True
    excluded_product_ids: list[UUID] = Field(default_factory=list)

    @field_validator("percentage")
    @classmethod
    def percentage_non_zero(cls, v: Decimal) -> Decimal:
        if v == Decimal("0"):
            raise ValueError("El porcentaje de ajuste no puede ser 0.")
        return v


class BulkPricePreviewItemOut(BaseModel):
    product_id: UUID
    barcode: str | None = None
    product_name: str
    brand: str | None = None
    previous_cost_price: Decimal | None = None
    new_cost_price: Decimal | None = None
    previous_sale_price: Decimal | None = None
    new_sale_price: Decimal | None = None
    sale_diff_amount: Decimal | None = None
    sale_diff_percent: Decimal | None = None


class BulkPricePreviewResponse(BaseModel):
    batch_id: UUID
    status: str
    percentage: Decimal
    apply_to: ApplyToTarget
    target_margin_percent: Decimal | None = None
    rounding_mode: RoundingMode
    affected_count: int
    skipped_without_base_price: int
    expires_at: datetime
    filters: dict[str, Any]
    items: list[BulkPricePreviewItemOut]


class BulkPriceCommitRequest(BaseModel):
    excluded_product_ids: list[UUID] = Field(default_factory=list)


class BulkPriceCommitResponse(BaseModel):
    batch_id: UUID
    status: str
    affected_count: int
    price_logs_created: int
    committed_at: datetime


class BulkPriceRevertResponse(BaseModel):
    batch_id: UUID
    status: str
    reverted_count: int
    price_logs_created: int
    reverted_at: datetime


class BulkPriceHistoryItemOut(BaseModel):
    batch_id: UUID
    status: str
    user_name: str | None = None
    percentage: Decimal
    apply_to: str
    target_margin_percent: Decimal | None = None
    rounding_mode: str
    affected_count: int
    filters: dict[str, Any]
    created_at: datetime
    committed_at: datetime | None = None
    reverted_at: datetime | None = None


class BulkPriceHistoryResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[BulkPriceHistoryItemOut]
