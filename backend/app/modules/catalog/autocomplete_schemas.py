"""Esquemas Pydantic v2 para autocompletado, búsqueda híbrida y taxonomía del Catálogo Global."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_validator

from app.shared.utils import (
    normalize_barcode_or_none,
    normalize_unit_type,
    normalize_upper,
)


class TaxonomyNodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    slug: str
    name: str
    sort_order: int = 0


class TaxonomySubcategoryOut(TaxonomyNodeOut):
    pass


class TaxonomyCategoryOut(TaxonomyNodeOut):
    subcategories: list[TaxonomySubcategoryOut] = []


class TaxonomyRubroOut(TaxonomyNodeOut):
    icon: str | None = None
    is_active: bool = True
    categories: list[TaxonomyCategoryOut] = []


class TaxonomyTreeOut(BaseModel):
    rubros: list[TaxonomyRubroOut]
    total_rubros: int
    total_categories: int
    total_subcategories: int


class GlobalProductOut(BaseModel):
    id: UUID
    barcode: str | None = None
    canonical_name: str
    brand: str | None = None
    presentation: str | None = None
    unit_type: str = "UNIDAD"
    image_url: str | None = None
    source: str
    is_verified: bool
    rubro: TaxonomyNodeOut | None = None
    category: TaxonomyNodeOut | None = None
    subcategory: TaxonomyNodeOut | None = None
    similarity_score: float | None = None


class MerchantInventoryMatchOut(BaseModel):
    merchant_product_id: UUID
    master_product_id: UUID
    name: str
    brand: str | None = None
    ean_barcode: str | None = None
    internal_sku: str | None = None
    unit_type: str = "UNIDAD"
    sale_price: Decimal | None = None
    cost_price: Decimal | None = None
    currency: str = "ARS"
    stock_qty: Decimal
    min_stock_alert: Decimal
    track_stock: bool
    is_available: bool
    image_url: str | None = None


class BarcodeLookupResponse(BaseModel):
    barcode: str
    barcode_valid: bool
    barcode_format: str
    validation_error: str | None = None
    found: bool
    found_in_merchant: bool
    found_in_global: bool
    merchant_product: MerchantInventoryMatchOut | None = None
    global_product: GlobalProductOut | None = None


class CatalogSearchResponse(BaseModel):
    query: str
    total: int
    items: list[GlobalProductOut]


class GlobalProductListOut(BaseModel):
    total: int
    verified_total: int
    items: list[GlobalProductOut]


class GlobalProductCreateIn(BaseModel):
    barcode: str | None = None
    canonical_name: str
    brand: str | None = None
    rubro_id: UUID | None = None
    category_id: UUID | None = None
    subcategory_id: UUID | None = None
    presentation: str | None = None
    unit_type: str = "UNIDAD"
    image_url: str | None = None
    source: str = "manual_verified"
    is_verified: bool = True

    @field_validator("canonical_name", "brand", "presentation", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v

    @field_validator("barcode", mode="before")
    @classmethod
    def _norm_barcode(cls, v: object) -> object:
        return normalize_barcode_or_none(v) if isinstance(v, str) else v

    @field_validator("unit_type", mode="before")
    @classmethod
    def _norm_unit_type(cls, v: object) -> str:
        return normalize_unit_type(v if isinstance(v, str) else None)


class GlobalProductUpdateIn(BaseModel):
    barcode: str | None = None
    canonical_name: str | None = None
    brand: str | None = None
    rubro_id: UUID | None = None
    category_id: UUID | None = None
    subcategory_id: UUID | None = None
    presentation: str | None = None
    unit_type: str | None = None
    image_url: str | None = None
    is_verified: bool | None = None

    @field_validator("canonical_name", "brand", "presentation", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v

    @field_validator("barcode", mode="before")
    @classmethod
    def _norm_barcode(cls, v: object) -> object:
        return normalize_barcode_or_none(v) if isinstance(v, str) else v

    @field_validator("unit_type", mode="before")
    @classmethod
    def _norm_unit_type(cls, v: object) -> str | None:
        if v is None:
            return None
        return normalize_unit_type(v if isinstance(v, str) else str(v))


class BrandSummaryOut(BaseModel):
    brand: str
    products_count: int
    verified_count: int


class BrandRenameIn(BaseModel):
    old_brand: str
    new_brand: str

    @field_validator("new_brand", mode="before")
    @classmethod
    def _upper_new_brand(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class BrandRenameOut(BaseModel):
    updated_count: int
    old_brand: str
    new_brand: str


class TaxonomyRubroCreateIn(BaseModel):
    name: str
    icon: str | None = None
    sort_order: int = 100

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class TaxonomyRubroUpdateIn(BaseModel):
    name: str | None = None
    icon: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class TaxonomyCategoryCreateIn(BaseModel):
    rubro_id: UUID
    name: str
    sort_order: int = 100

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v


class TaxonomySubcategoryCreateIn(BaseModel):
    category_id: UUID
    name: str
    sort_order: int = 100

    @field_validator("name", mode="before")
    @classmethod
    def _upper_name(cls, v: object) -> object:
        return normalize_upper(v) if isinstance(v, str) else v
