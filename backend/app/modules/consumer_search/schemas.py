from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class ConsumerSearchRequest(BaseModel):
    latitude: float = Field(ge=-90.0, le=90.0, description="Latitud del consumidor")
    longitude: float = Field(ge=-180.0, le=180.0, description="Longitud del consumidor")
    radius_meters: int = Field(
        default=5000, ge=100, le=50000, description="Radio de búsqueda en metros (100m a 50km)"
    )
    queries: list[str] = Field(
        min_length=1,
        max_length=5,
        description="Lista de entre 1 y 5 productos o servicios a consultar simultáneamente",
    )
    scope: Literal["ALL", "PRODUCT", "SERVICE", "RENTAL"] = "ALL"
    sort_by: Literal["matches", "distance", "rating"] = "matches"
    only_open: bool = False
    timezone: str = "America/Argentina/Buenos_Aires"
    limit: int = Field(default=30, ge=1, le=100)

    @field_validator("queries")
    @classmethod
    def clean_queries(cls, v: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in v:
            term = raw.strip()
            if term and term.lower() not in seen:
                seen.add(term.lower())
                cleaned.append(term)
        if not cleaned:
            raise ValueError("Debés ingresar al menos un término de búsqueda no vacío.")
        if len(cleaned) > 5:
            raise ValueError("Solo se permiten hasta 5 productos o servicios por consulta.")
        return cleaned


class MatchedOfferingOut(BaseModel):
    query_term: str
    item_kind: Literal["PRODUCT", "SERVICE"]
    merchant_item_id: UUID
    master_id: UUID
    name: str
    brand: str | None = None
    visible_price: Decimal | None = None
    currency: str = "ARS"
    price_on_request: bool = False
    price_type: str | None = None


class ConsumerMerchantMatchOut(BaseModel):
    merchant_id: UUID
    business_name: str
    business_activity: str = "ARTICULOS_Y_SERVICIOS"
    storefront_image_url: str | None = None
    logo_image_url: str | None = None
    slug: str
    address_text: str
    city: str
    latitude: float
    longitude: float
    distance_meters: int
    distance_km: float
    matched_count: int = Field(description="Cantidad de productos/servicios coincidentes (1..5)")
    total_queries: int
    marker_color: Literal["orange"] = "orange"
    marker_badge_count: int
    rating_avg: Decimal
    review_count: int
    show_prices: bool
    whatsapp_number: str
    whatsapp_inquiry_url: str
    is_open_now: bool
    today_hours: list[dict[str, str]]
    matched_items: list[MatchedOfferingOut]


class ConsumerSearchResponse(BaseModel):
    queries: list[str]
    total_merchants: int
    sort_by: Literal["matches", "distance", "rating"]
    results: list[ConsumerMerchantMatchOut]


class SearchSuggestionOut(BaseModel):
    label: str
    belongs_to: str
    kind: Literal["PRODUCT", "SERVICE", "RUBRO", "BRAND"]
    display: str


class SearchSuggestResponse(BaseModel):
    query: str
    suggestions: list[SearchSuggestionOut]
