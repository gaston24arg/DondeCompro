"""Schemas Pydantic v2 para ajustes manuales de stock y consulta de Kardex."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.shared.utils import normalize_upper

AdjustmentMode = Literal["DELTA", "SET_STOCK"]


class StockAdjustmentItemIn(BaseModel):
    """Ítem individual de ajuste manual de stock (DELTA o SET_STOCK)."""

    product_id: UUID
    mode: AdjustmentMode
    value: Decimal = Field(
        ...,
        description=(
            "Cantidad exacta con Decimal (entero para UNIDAD; hasta 4 decimales para "
            "LITROS, CENTIMETROS, METROS CUADRADOS, GRAMOS, MILIGRAMOS y MILILITROS)."
        ),
    )
    reason_code: str = Field(..., min_length=2, max_length=40)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("reason_code", mode="before")
    @classmethod
    def _upper_reason_code(cls, v: object) -> str:
        norm = normalize_upper(str(v) if v is not None else None)
        if not norm:
            raise ValueError("El código de motivo (reason_code) es obligatorio.")
        return norm

    @field_validator("notes", mode="before")
    @classmethod
    def _upper_notes(cls, v: object) -> str | None:
        if v is None:
            return None
        return normalize_upper(str(v))


class StockAdjustmentBatchIn(BaseModel):
    """Lote atómico de uno o más ajustes manuales de stock."""

    items: list[StockAdjustmentItemIn] = Field(..., min_length=1, max_length=200)


class KardexMovementOut(BaseModel):
    """Representación de un movimiento inmutable del Kardex."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    tenant_id: UUID
    product_id: UUID
    barcode: str | None
    product_name: str
    unit_type: str
    movement_type: str
    quantity_delta: Decimal
    previous_stock: Decimal
    resulting_stock: Decimal
    reason_code: str
    notes: str | None
    user_id: UUID | None
    created_at: datetime


class StockAdjustmentBatchOut(BaseModel):
    """Resultado de la ejecución atómica de ajustes manuales de stock."""

    adjusted_count: int
    movements: list[KardexMovementOut]


class KardexListOut(BaseModel):
    """Respuesta paginada de consulta de Kardex con saldo inicial y final por artículo."""

    items: list[KardexMovementOut]
    total: int
    page: int
    page_size: int
    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
