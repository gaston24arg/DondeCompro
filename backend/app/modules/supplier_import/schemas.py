"""Esquemas Pydantic v2 para importación masiva de listas de proveedores (Preview + Commit)."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.modules.supplier_import.pricing import RoundingMode

StockMode = Literal["ignore", "add", "replace"]
RowMatchStatus = Literal[
    "MATCH_TENANT",
    "MATCH_GLOBAL",
    "NEW_UNCATALOGED",
    "NO_BARCODE_OR_INVALID",
]


class ImportOptionsSchema(BaseModel):
    cost_includes_iva: bool = True
    iva_rate: Decimal = Field(default=Decimal("21.0"), ge=0, le=100)
    default_margin_percent: Decimal | None = Field(default=None, ge=0, le=1000)
    rounding_mode: RoundingMode = "none"
    stock_mode: StockMode = "ignore"


class ImportTaxonomyRef(BaseModel):
    rubro_name: str | None = None
    category_name: str | None = None
    subcategory_name: str | None = None


class ImportPreviewRowOut(BaseModel):
    row_id: int
    status: RowMatchStatus
    barcode: str | None = None
    barcode_valid: bool = False
    internal_sku: str | None = None
    supplier_raw_name: str | None = None
    resolved_name: str | None = None
    brand: str | None = None
    presentation: str | None = None
    unit_type: str = "UNIDAD"
    image_url: str | None = None
    taxonomy: ImportTaxonomyRef | None = None
    merchant_product_id: UUID | None = None
    global_product_id: UUID | None = None
    previous_cost_price: Decimal | None = None
    new_cost_price: Decimal | None = None
    previous_sale_price: Decimal | None = None
    new_sale_price: Decimal | None = None
    price_variation_percent: float | None = None
    previous_stock_qty: Decimal | None = None
    stock_delta: Decimal | None = None
    new_stock_qty: Decimal | None = None
    warning: str | None = None


class ImportSummaryOut(BaseModel):
    total_rows: int
    match_tenant: int
    match_global: int
    new_uncataloged: int
    no_barcode_or_invalid: int
    errors: int = 0


class ImportPreviewResponse(BaseModel):
    batch_id: UUID
    status: str
    filename: str
    file_format: str
    expires_at: datetime
    detected_headers: list[str]
    column_mapping: dict[str, str]
    sample_raw_rows: list[dict[str, Any]] = Field(default_factory=list)
    options: ImportOptionsSchema
    summary: ImportSummaryOut
    rows: list[ImportPreviewRowOut]


class RowOverrideIn(BaseModel):
    row_id: int
    cost_price: Decimal | None = Field(default=None, ge=0)
    sale_price: Decimal | None = Field(default=None, ge=0)
    stock_delta: Decimal | None = None
    resolved_name: str | None = None


class ImportCommitRequest(BaseModel):
    excluded_row_ids: list[int] = Field(default_factory=list)
    import_invalid_as_sku: bool = False
    row_overrides: list[RowOverrideIn] = Field(default_factory=list)


class ImportCommitResponse(BaseModel):
    batch_id: UUID
    status: str
    committed_at: datetime
    updated_products: int
    created_products: int
    contributed_to_global: int
    skipped_rows: int
    stock_movements_created: int
    price_logs_created: int
    errors: list[str] = Field(default_factory=list)


class ImportHistoryItemOut(BaseModel):
    batch_id: UUID
    filename: str
    file_format: str
    status: str
    user_name: str | None = None
    summary: ImportSummaryOut
    commit_report: dict | None = None
    created_at: datetime
    committed_at: datetime | None = None
    expires_at: datetime
