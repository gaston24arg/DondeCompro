"""Esquemas Pydantic v2 para autocompletado, búsqueda híbrida y taxonomía del Catálogo Global."""

from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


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
    barcode: str
    canonical_name: str
    brand: str | None = None
    presentation: str | None = None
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
    barcode: str
    canonical_name: str
    brand: str | None = None
    rubro_id: UUID | None = None
    category_id: UUID | None = None
    subcategory_id: UUID | None = None
    presentation: str | None = None
    image_url: str | None = None
    source: str = "manual_verified"
    is_verified: bool = True


class GlobalProductUpdateIn(BaseModel):
    canonical_name: str | None = None
    brand: str | None = None
    rubro_id: UUID | None = None
    category_id: UUID | None = None
    subcategory_id: UUID | None = None
    presentation: str | None = None
    image_url: str | None = None
    is_verified: bool | None = None


class BrandSummaryOut(BaseModel):
    brand: str
    products_count: int
    verified_count: int


class BrandRenameIn(BaseModel):
    old_brand: str
    new_brand: str


class BrandRenameOut(BaseModel):
    updated_count: int
    old_brand: str
    new_brand: str


class TaxonomyRubroCreateIn(BaseModel):
    name: str
    icon: str | None = None
    sort_order: int = 100


class TaxonomyRubroUpdateIn(BaseModel):
    name: str | None = None
    icon: str | None = None
    sort_order: int | None = None
    is_active: bool | None = None


class TaxonomyCategoryCreateIn(BaseModel):
    rubro_id: UUID
    name: str
    sort_order: int = 100


class TaxonomySubcategoryCreateIn(BaseModel):
    category_id: UUID
    name: str
    sort_order: int = 100
