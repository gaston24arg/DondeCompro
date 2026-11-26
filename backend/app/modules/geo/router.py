from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_global_admin
from app.core.rate_limit import enforce_rate_limit
from app.modules.auth.models import User
from app.modules.geo import service
from app.modules.geo.schemas import (
    AdminDemandSummaryOut,
    DistanceRequest,
    DistanceResponse,
    GeocodeRequest,
    GeocodeResponse,
    GeoQuotaStatusOut,
    RouteRequest,
    RouteResponse,
)

router = APIRouter(prefix="/geo", tags=["Geolocalización y Caché"])


@router.post("/geocode", response_model=GeocodeResponse)
async def geocode_address(
    request: Request,
    payload: GeocodeRequest,
    db: AsyncSession = Depends(get_db),
) -> GeocodeResponse:
    """Geocodifica con cascada de costo mínimo: Caché DB -> Georef IGN -> Nominatim -> Google."""
    await enforce_rate_limit(request, scope="geo_geocode", max_requests=30, window_seconds=60)
    return await service.geocode_address_hybrid(db, payload)


@router.post("/distance", response_model=DistanceResponse)
async def compute_distance(payload: DistanceRequest) -> DistanceResponse:
    """Calcula distancia exacta entre dos puntos con Haversine en el servidor (sin API externa)."""
    return service.haversine_distance(payload.lat1, payload.lon1, payload.lat2, payload.lon2)


@router.post("/route", response_model=RouteResponse)
async def compute_route(request: Request, payload: RouteRequest) -> RouteResponse:
    """Calcula ruta real por calles (caminando o en auto respetando sentidos de circulación)."""
    await enforce_rate_limit(request, scope="geo_route", max_requests=60, window_seconds=60)
    return await service.compute_street_route(payload)


@router.get("/quota-status", response_model=GeoQuotaStatusOut)
async def geo_quota_status(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> GeoQuotaStatusOut:
    """Consulta el ahorro por caché y el consumo diario de cuota Google Maps (solo Admin)."""
    return await service.get_geo_quota_status(db)


@router.get("/admin/demand-summary", response_model=AdminDemandSummaryOut)
async def admin_demand_summary(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminDemandSummaryOut:
    """Resumen de términos más buscados y demanda insatisfecha en los últimos 30 días."""
    return await service.get_admin_demand_summary(db)
