from typing import Literal

from pydantic import BaseModel, Field


class GeocodeRequest(BaseModel):
    street_address: str = Field(
        min_length=4,
        max_length=200,
        description="Calle y altura (ej: Av. Argentina 480). Mínimo 4 caracteres.",
    )
    postal_code_or_city: str = Field(
        default="8300",
        max_length=80,
        description="Código postal argentino o localidad (por defecto Neuquén CP 8300).",
    )


class GeocodeCandidateOut(BaseModel):
    latitude: float
    longitude: float
    label: str
    street_address: str
    postal_code: str | None = None


class GeocodeResponse(BaseModel):
    source: Literal["CACHE", "GEOREF", "NOMINATIM", "GOOGLE"]
    cached: bool
    candidates: list[GeocodeCandidateOut]


class DistanceRequest(BaseModel):
    lat1: float = Field(ge=-90, le=90)
    lon1: float = Field(ge=-180, le=180)
    lat2: float = Field(ge=-90, le=90)
    lon2: float = Field(ge=-180, le=180)


class DistanceResponse(BaseModel):
    distance_meters: int
    distance_km: float


class GeoQuotaStatusOut(BaseModel):
    google_configured: bool
    google_monthly_limit: int
    google_used_this_month: int
    google_daily_limit: int
    google_used_today: int
    free_fallback_active: bool
    cache_entries: int
    cache_total_hits: int


class DemandTermOut(BaseModel):
    term: str
    searches_count: int
    zero_result_searches: int
    merchant_offers_it: bool | None = None


class AdminDemandSummaryOut(BaseModel):
    total_searches_30d: int
    top_terms: list[DemandTermOut]
    unmet_terms: list[DemandTermOut]


class RouteRequest(BaseModel):
    origin_lat: float = Field(ge=-90, le=90)
    origin_lon: float = Field(ge=-180, le=180)
    dest_lat: float = Field(ge=-90, le=90)
    dest_lon: float = Field(ge=-180, le=180)
    mode: Literal["walking", "driving"] = "walking"


class RouteResponse(BaseModel):
    mode: Literal["walking", "driving"]
    source: Literal["OSRM_DE", "OSRM_PUBLIC", "FALLBACK_DIRECT"]
    distance_meters: int
    duration_seconds: int
    coordinates: list[list[float]]
