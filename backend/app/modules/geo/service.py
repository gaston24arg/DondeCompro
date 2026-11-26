"""Servicio híbrido de geolocalización con prioridad Google hasta límite gratuito:
1. Caché propia en PostgreSQL (TTL 30 días) — evita gastar cuota en direcciones repetidas.
2. Google Maps Geocoding — se usa primero mientras haya API Key y no se alcance el límite gratis
   mensual/diario en Redis.
3. Fallback automático gratuito al llegar al límite: Georef Argentina (IGN) -> OSM Nominatim.
Además resuelve distancias con fórmula Haversine local sin red.
"""

import json
import math
import re
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.rate_limit import _get_redis
from app.modules.geo.models import GeocodingCache, SearchDemandLog
from app.modules.geo.schemas import (
    AdminDemandSummaryOut,
    DemandTermOut,
    DistanceResponse,
    GeocodeCandidateOut,
    GeocodeRequest,
    GeocodeResponse,
    GeoQuotaStatusOut,
    RouteRequest,
    RouteResponse,
)

KNOWN_CP_META: dict[str, dict[str, str]] = {
    "8300": {"city": "Neuquén", "province": "Neuquén"},
    "8309": {"city": "Centenario", "province": "Neuquén"},
    "8316": {"city": "Plottier", "province": "Neuquén"},
    "8324": {"city": "Cipolletti", "province": "Río Negro"},
    "8332": {"city": "General Roca", "province": "Río Negro"},
    "8322": {"city": "Cutral Co", "province": "Neuquén"},
    "8318": {"city": "Plaza Huincul", "province": "Neuquén"},
    "8340": {"city": "Zapala", "province": "Neuquén"},
    "8370": {"city": "San Martín de los Andes", "province": "Neuquén"},
    "8407": {"city": "Villa La Angostura", "province": "Neuquén"},
    "8400": {"city": "San Carlos de Bariloche", "province": "Río Negro"},
}

# Contador en memoria como respaldo si Redis no responde
_memory_google_quota: dict[str, int] = {}


def _normalize_text(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.strip().lower())
    no_accents = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", no_accents)


def _build_query_key(street: str, cp_or_city: str) -> str:
    return f"{_normalize_text(street)}|{_normalize_text(cp_or_city)}"


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> DistanceResponse:
    """Calcula distancia geodésica exacta en el servidor (fórmula Haversine, 0 llamadas API)."""
    earth_radius_m = 6_371_000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    meters = int(round(earth_radius_m * c))
    return DistanceResponse(distance_meters=meters, distance_km=round(meters / 1000.0, 2))


async def _consume_google_quota() -> bool:
    """Control estricto de cuota mensual y diaria para Google Maps (Redis + fallback memoria)."""
    if (
        not settings.GOOGLE_MAPS_API_KEY
        or settings.GOOGLE_MAPS_MONTHLY_LIMIT <= 0
        or settings.GOOGLE_MAPS_DAILY_LIMIT <= 0
    ):
        return False

    now = datetime.now(UTC)
    month_key = f"geo:google:quota:m:{now.strftime('%Y-%m')}"
    today_key = f"geo:google:quota:d:{now.strftime('%Y-%m-%d')}"
    try:
        redis = _get_redis()
        month_used = int(await redis.get(month_key) or 0)
        day_used = int(await redis.get(today_key) or 0)
        if (
            month_used >= settings.GOOGLE_MAPS_MONTHLY_LIMIT
            or day_used >= settings.GOOGLE_MAPS_DAILY_LIMIT
        ):
            return False
        new_month = int(await redis.incr(month_key))
        if new_month == 1:
            await redis.expire(month_key, 35 * 86_400)
        new_day = int(await redis.incr(today_key))
        if new_day == 1:
            await redis.expire(today_key, 90_000)
        return (
            new_month <= settings.GOOGLE_MAPS_MONTHLY_LIMIT
            and new_day <= settings.GOOGLE_MAPS_DAILY_LIMIT
        )
    except Exception:
        month_used = _memory_google_quota.get(month_key, 0)
        day_used = _memory_google_quota.get(today_key, 0)
        if (
            month_used >= settings.GOOGLE_MAPS_MONTHLY_LIMIT
            or day_used >= settings.GOOGLE_MAPS_DAILY_LIMIT
        ):
            return False
        _memory_google_quota[month_key] = month_used + 1
        _memory_google_quota[today_key] = day_used + 1
        return True


async def _get_google_usage() -> tuple[int, int]:
    now = datetime.now(UTC)
    month_key = f"geo:google:quota:m:{now.strftime('%Y-%m')}"
    today_key = f"geo:google:quota:d:{now.strftime('%Y-%m-%d')}"
    try:
        redis = _get_redis()
        m_val = await redis.get(month_key)
        d_val = await redis.get(today_key)
        return (int(m_val) if m_val else 0, int(d_val) if d_val else 0)
    except Exception:
        return (
            _memory_google_quota.get(month_key, 0),
            _memory_google_quota.get(today_key, 0),
        )


async def _query_georef(
    street: str, cp_raw: str, cp_digits: str, cp_meta: dict[str, str] | None
) -> list[GeocodeCandidateOut]:
    params: dict[str, str] = {"direccion": street, "max": "6"}
    if cp_meta:
        params["provincia"] = cp_meta["province"]
        params["localidad"] = cp_meta["city"]
    elif cp_raw and not cp_raw.isdigit():
        params["localidad"] = cp_raw

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://apis.datos.gob.ar/georef/api/direcciones",
                params=params,
                headers={"Accept": "application/json"},
            )
            if resp.status_code != 200:
                return []
            data = resp.json()
    except Exception:
        return []

    candidates: list[GeocodeCandidateOut] = []
    seen: set[str] = set()
    for d in data.get("direcciones", []):
        ubic = d.get("ubicacion") or {}
        lat = ubic.get("lat")
        lon = ubic.get("lon")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            continue
        calle_nom = (d.get("calle") or {}).get("nombre")
        altura_val = (d.get("altura") or {}).get("valor")
        street_part = " ".join(str(x) for x in [calle_nom, altura_val] if x).strip()
        city_part = (d.get("localidad_censal") or {}).get("nombre") or (
            cp_meta["city"] if cp_meta else ""
        )
        parts = [street_part or d.get("nomenclatura") or street, city_part]
        if cp_digits:
            parts.append(f"CP {cp_digits}")
        label = ", ".join(p for p in parts if p)
        key = label.lower()
        if key in seen:
            continue
        seen.add(key)
        candidates.append(
            GeocodeCandidateOut(
                latitude=float(lat),
                longitude=float(lon),
                label=label,
                street_address=street_part or street,
                postal_code=cp_digits or None,
            )
        )
    return candidates


async def _query_nominatim(
    street: str, cp_raw: str, cp_digits: str, cp_meta: dict[str, str] | None
) -> list[GeocodeCandidateOut]:
    params: dict[str, str] = {
        "street": street,
        "country": "Argentina",
        "format": "json",
        "addressdetails": "1",
        "limit": "5",
    }
    if cp_meta:
        params["city"] = cp_meta["city"]
        params["state"] = cp_meta["province"]
    elif cp_raw and not cp_raw.isdigit():
        params["city"] = cp_raw
    if cp_digits:
        params["postalcode"] = cp_digits

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://nominatim.openstreetmap.org/search",
                params=params,
                headers={
                    "Accept": "application/json",
                    "User-Agent": "DondeCompro/1.0 (soporte@dondecompro.app)",
                },
            )
            if resp.status_code != 200:
                return []
            rows: list[dict[str, Any]] = resp.json()
    except Exception:
        return []

    candidates: list[GeocodeCandidateOut] = []
    for row in rows:
        try:
            lat = float(row["lat"])
            lon = float(row["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        addr = row.get("address") or {}
        road = addr.get("road") or street
        house = addr.get("house_number") or ""
        street_part = f"{road} {house}".strip()
        city_part = (
            addr.get("city")
            or addr.get("town")
            or addr.get("village")
            or (cp_meta["city"] if cp_meta else "")
        )
        pc = addr.get("postcode") or cp_digits or None
        label = ", ".join(p for p in [street_part, city_part, f"CP {pc}" if pc else ""] if p)
        candidates.append(
            GeocodeCandidateOut(
                latitude=lat,
                longitude=lon,
                label=label or row.get("display_name", street),
                street_address=street_part or street,
                postal_code=str(pc) if pc else None,
            )
        )
    return candidates


async def _query_google_geocoding(
    street: str, cp_raw: str, cp_digits: str, cp_meta: dict[str, str] | None
) -> list[GeocodeCandidateOut]:
    """Consulta Google Maps Geocoding si hay API Key y no se alcanzó el límite gratuito."""
    if not await _consume_google_quota():
        return []

    city_hint = cp_meta["city"] if cp_meta else (cp_raw if not cp_raw.isdigit() else "Neuquén")
    province_hint = cp_meta["province"] if cp_meta else "Neuquén"
    full_addr = f"{street}, {city_hint}, {province_hint}, Argentina"

    try:
        async with httpx.AsyncClient(timeout=6.0) as client:
            resp = await client.get(
                "https://maps.googleapis.com/maps/api/geocode/json",
                params={
                    "address": full_addr,
                    "region": "ar",
                    "language": "es",
                    "key": settings.GOOGLE_MAPS_API_KEY,
                },
            )
            if resp.status_code != 200:
                return []
            payload = resp.json()
    except Exception:
        return []

    if payload.get("status") != "OK":
        return []

    candidates: list[GeocodeCandidateOut] = []
    for item in payload.get("results", [])[:5]:
        loc = (item.get("geometry") or {}).get("location") or {}
        lat = loc.get("lat")
        lon = loc.get("lng")
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            continue
        candidates.append(
            GeocodeCandidateOut(
                latitude=float(lat),
                longitude=float(lon),
                label=str(item.get("formatted_address") or full_addr),
                street_address=street,
                postal_code=cp_digits or None,
            )
        )
    return candidates


async def _save_cache(
    db: AsyncSession, query_key: str, provider: str, candidates: list[GeocodeCandidateOut]
) -> None:
    ttl_days = max(1, min(settings.GEOCODING_CACHE_TTL_DAYS, 30))
    expires_at = datetime.now(UTC) + timedelta(days=ttl_days)
    serialized = [c.model_dump() for c in candidates]

    existing = (
        await db.execute(select(GeocodingCache).where(GeocodingCache.query_key == query_key))
    ).scalar_one_or_none()
    if existing is not None:
        existing.provider = provider
        existing.candidates_json = serialized
        existing.expires_at = expires_at
    else:
        db.add(
            GeocodingCache(
                query_key=query_key,
                provider=provider,
                candidates_json=serialized,
                hit_count=0,
                expires_at=expires_at,
            )
        )
    await db.commit()


async def geocode_address_hybrid(db: AsyncSession, data: GeocodeRequest) -> GeocodeResponse:
    street = data.street_address.strip()
    cp_raw = data.postal_code_or_city.strip()
    cp_digits = "".join(ch for ch in cp_raw if ch.isdigit())[:4]
    cp_meta = KNOWN_CP_META.get(cp_digits) if len(cp_digits) == 4 else None
    query_key = _build_query_key(street, cp_raw)

    # 1. Capa Caché (PostgreSQL, TTL <= 30 días)
    now = datetime.now(UTC)
    cached = (
        await db.execute(
            select(GeocodingCache).where(
                GeocodingCache.query_key == query_key,
                GeocodingCache.expires_at > now,
            )
        )
    ).scalar_one_or_none()
    if cached is not None and cached.candidates_json:
        cached.hit_count += 1
        await db.commit()
        return GeocodeResponse(
            source="CACHE",
            cached=True,
            candidates=[GeocodeCandidateOut(**c) for c in cached.candidates_json],
        )

    # 2. Capa Google Maps Platform (primera opción mientras haya cupo gratuito)
    google_results = await _query_google_geocoding(street, cp_raw, cp_digits, cp_meta)
    if google_results:
        await _save_cache(db, query_key, "GOOGLE", google_results)
        return GeocodeResponse(source="GOOGLE", cached=False, candidates=google_results)

    # 3. Fallback automático gratuito #1: Georef Argentina (IGN)
    georef_results = await _query_georef(street, cp_raw, cp_digits, cp_meta)
    if georef_results:
        await _save_cache(db, query_key, "GEOREF", georef_results)
        return GeocodeResponse(source="GEOREF", cached=False, candidates=georef_results)

    # 4. Fallback automático gratuito #2: OpenStreetMap Nominatim
    nom_results = await _query_nominatim(street, cp_raw, cp_digits, cp_meta)
    if nom_results:
        await _save_cache(db, query_key, "NOMINATIM", nom_results)
        return GeocodeResponse(source="NOMINATIM", cached=False, candidates=nom_results)

    return GeocodeResponse(source="GEOREF", cached=False, candidates=[])


async def get_geo_quota_status(db: AsyncSession) -> GeoQuotaStatusOut:
    total_entries = int(
        (await db.execute(select(func.count(GeocodingCache.id)))).scalar_one() or 0
    )
    hits_stmt = select(func.coalesce(func.sum(GeocodingCache.hit_count), 0))
    total_hits = int((await db.execute(hits_stmt)).scalar_one() or 0)
    used_month, used_today = await _get_google_usage()
    google_configured = bool(settings.GOOGLE_MAPS_API_KEY)
    fallback_active = (
        not google_configured
        or used_month >= settings.GOOGLE_MAPS_MONTHLY_LIMIT
        or used_today >= settings.GOOGLE_MAPS_DAILY_LIMIT
    )
    return GeoQuotaStatusOut(
        google_configured=google_configured,
        google_monthly_limit=settings.GOOGLE_MAPS_MONTHLY_LIMIT,
        google_used_this_month=used_month,
        google_daily_limit=settings.GOOGLE_MAPS_DAILY_LIMIT,
        google_used_today=used_today,
        free_fallback_active=fallback_active,
        cache_entries=total_entries,
        cache_total_hits=total_hits,
    )


async def get_admin_demand_summary(db: AsyncSession) -> AdminDemandSummaryOut:
    """Resumen de búsquedas de los últimos 30 días y demanda sin cobertura para el Admin."""
    since = datetime.now(UTC) - timedelta(days=30)
    total_stmt = select(func.count(SearchDemandLog.id)).where(SearchDemandLog.created_at >= since)
    total_30d = int((await db.execute(total_stmt)).scalar_one() or 0)

    agg_stmt = (
        select(
            SearchDemandLog.norm_term,
            func.min(SearchDemandLog.query_term).label("sample_term"),
            func.count(SearchDemandLog.id).label("cnt"),
            func.count(SearchDemandLog.id)
            .filter(SearchDemandLog.results_count == 0)
            .label("zero_cnt"),
        )
        .where(SearchDemandLog.created_at >= since)
        .group_by(SearchDemandLog.norm_term)
        .order_by(func.count(SearchDemandLog.id).desc())
        .limit(12)
    )
    rows = (await db.execute(agg_stmt)).all()
    top_terms = [
        DemandTermOut(
            term=str(r.sample_term),
            searches_count=int(r.cnt),
            zero_result_searches=int(r.zero_cnt or 0),
        )
        for r in rows
    ]
    unmet_terms = [t for t in top_terms if t.zero_result_searches > 0][:8]
    return AdminDemandSummaryOut(
        total_searches_30d=total_30d,
        top_terms=top_terms,
        unmet_terms=unmet_terms,
    )


async def compute_street_route(payload: RouteRequest) -> RouteResponse:
    """Calcula la ruta real siguiendo calles (OSRM OpenStreetMap).
    - mode='driving': respeta sentidos de circulación (one-way) y rotondas.
    - mode='walking': recorre calles y veredas/peatonales sin restricción de mano vehicular.
    """
    cache_key = (
        f"geo:route:{payload.mode}:"
        f"{payload.origin_lat:.4f},{payload.origin_lon:.4f}:"
        f"{payload.dest_lat:.4f},{payload.dest_lon:.4f}"
    )
    try:
        redis = _get_redis()
        cached_raw = await redis.get(cache_key)
        if cached_raw:
            return RouteResponse(**json.loads(cached_raw))
    except Exception:
        pass

    coords_str = (
        f"{payload.origin_lon},{payload.origin_lat};"
        f"{payload.dest_lon},{payload.dest_lat}"
    )

    if payload.mode == "driving":
        providers: list[tuple[str, str]] = [
            (
                "OSRM_DE",
                f"https://routing.openstreetmap.de/routed-car/route/v1/driving/{coords_str}",
            ),
            (
                "OSRM_PUBLIC",
                f"https://router.project-osrm.org/route/v1/driving/{coords_str}",
            ),
        ]
    else:
        providers = [
            (
                "OSRM_DE",
                f"https://routing.openstreetmap.de/routed-foot/route/v1/foot/{coords_str}",
            ),
            (
                "OSRM_PUBLIC",
                f"https://router.project-osrm.org/route/v1/foot/{coords_str}",
            ),
        ]

    params = {"overview": "full", "geometries": "geojson"}
    headers = {"User-Agent": "DondeCompro/1.0 (https://dondecompro.app)"}

    async with httpx.AsyncClient(timeout=7.0, headers=headers) as client:
        for source_name, url in providers:
            try:
                resp = await client.get(url, params=params)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                routes = data.get("routes") or []
                if not routes:
                    continue
                best = routes[0]
                geom = best.get("geometry") or {}
                raw_coords = geom.get("coordinates") or []
                if len(raw_coords) < 2:
                    continue

                # GeoJSON usa [lon, lat]; Leaflet usa [lat, lon]
                latlon_coords = [[float(pt[1]), float(pt[0])] for pt in raw_coords]
                dist_m = int(round(float(best.get("distance") or 0)))
                dur_s = int(round(float(best.get("duration") or 0)))

                result = RouteResponse(
                    mode=payload.mode,
                    source=source_name,  # type: ignore[arg-type]
                    distance_meters=dist_m,
                    duration_seconds=dur_s,
                    coordinates=latlon_coords,
                )
                try:
                    redis = _get_redis()
                    await redis.set(cache_key, result.model_dump_json(), ex=300)
                except Exception:
                    pass
                return result
            except Exception:
                continue

    # Respaldo de emergencia si ambos motores externos no responden
    direct = haversine_distance(
        payload.origin_lat, payload.origin_lon, payload.dest_lat, payload.dest_lon
    )
    speed_mps = 8.3 if payload.mode == "driving" else 1.35
    return RouteResponse(
        mode=payload.mode,
        source="FALLBACK_DIRECT",
        distance_meters=direct.distance_meters,
        duration_seconds=max(30, int(round(direct.distance_meters / speed_mps))),
        coordinates=[
            [payload.origin_lat, payload.origin_lon],
            [payload.dest_lat, payload.dest_lon],
        ],
    )
