from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.consumer_search.schemas import (
    ConsumerMerchantMatchOut,
    ConsumerSearchRequest,
    ConsumerSearchResponse,
    MatchedOfferingOut,
    SearchSuggestionOut,
    SearchSuggestResponse,
)
from app.modules.merchants.models import Merchant
from app.shared.utils import build_whatsapp_url, compute_open_status

SEARCH_SQL = text(
    """
    WITH search_terms AS (
        SELECT
            ord::int AS term_idx,
            term::text AS raw_term,
            unaccent(lower(term::text)) AS norm_term,
            plainto_tsquery('spanish', unaccent(term::text)) AS ts_q
        FROM unnest(CAST(:terms AS text[])) WITH ORDINALITY AS u(term, ord)
    ),
    nearby_merchants AS (
        SELECT
            m.id,
            COALESCE(NULLIF(m.display_name, ''), m.business_name) AS business_name,
            m.business_activity,
            m.storefront_image_url,
            m.logo_image_url,
            m.slug,
            m.address_text,
            m.city,
            m.whatsapp_number,
            m.show_prices,
            m.rating_avg,
            m.review_count,
            ST_Y(m.location::geometry) AS lat,
            ST_X(m.location::geometry) AS lon,
            ST_Distance(
                m.location,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography
            ) AS distance_meters
        FROM merchants m
        WHERE m.is_active = TRUE
          AND m.activo = TRUE
          AND m.en_funcionamiento = TRUE
          AND m.approval_status = 'APPROVED'
          AND (
              :scope = 'ALL'
              OR (
                  :scope = 'PRODUCT'
                  AND m.business_activity IN (
                      'VENTA_ARTICULOS', 'ARTICULOS_Y_SERVICIOS',
                      'ALQUILER', 'ALQUILER_Y_SERVICIOS'
                  )
              )
              OR (
                  :scope = 'SERVICE'
                  AND m.business_activity IN (
                      'SERVICIOS', 'ARTICULOS_Y_SERVICIOS', 'ALQUILER_Y_SERVICIOS'
                  )
              )
              OR (
                  :scope = 'RENTAL'
                  AND m.business_activity IN ('ALQUILER', 'ALQUILER_Y_SERVICIOS')
              )
          )
          AND ST_DWithin(
                m.location,
                ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography,
                :radius_meters
          )
    ),
    product_matches AS (
        SELECT
            nm.id AS merchant_id,
            st.term_idx,
            st.raw_term AS query_term,
            'PRODUCT'::text AS item_kind,
            mp.id AS merchant_item_id,
            p.id AS master_id,
            p.name,
            p.brand,
            mp.sale_price AS raw_price,
            mp.currency,
            COALESCE(mp.show_price_override, nm.show_prices) AS effective_show_price,
            NULL::text AS price_type,
            (
                CASE WHEN p.ean_barcode = st.raw_term THEN 10.0 ELSE 0.0 END
                + COALESCE(ts_rank(p.search_vector, st.ts_q), 0.0) * 3.0
                + similarity(unaccent(lower(p.name)), st.norm_term)
            ) AS score
        FROM nearby_merchants nm
        JOIN merchant_products mp ON mp.merchant_id = nm.id
        JOIN master_products p ON p.id = mp.master_product_id
        CROSS JOIN search_terms st
        WHERE (:scope IN ('ALL', 'PRODUCT', 'RENTAL'))
          AND mp.is_available = TRUE
          AND (mp.track_stock = FALSE OR mp.stock_qty > 0)
          AND p.status = 'ACTIVE'
          AND (
              p.ean_barcode = st.raw_term
              OR p.search_vector @@ st.ts_q
              OR unaccent(lower(p.name)) LIKE '%' || st.norm_term || '%'
              OR unaccent(lower(COALESCE(p.brand, ''))) LIKE '%' || st.norm_term || '%'
              OR similarity(unaccent(lower(p.name)), st.norm_term) > 0.30
          )
    ),
    service_matches AS (
        SELECT
            nm.id AS merchant_id,
            st.term_idx,
            st.raw_term AS query_term,
            'SERVICE'::text AS item_kind,
            ms.id AS merchant_item_id,
            s.id AS master_id,
            s.name,
            NULL::text AS brand,
            ms.price AS raw_price,
            ms.currency,
            CASE
                WHEN ms.price_type = 'QUOTE_ONLY' THEN FALSE
                ELSE COALESCE(ms.show_price_override, nm.show_prices)
            END AS effective_show_price,
            ms.price_type::text AS price_type,
            (
                COALESCE(ts_rank(s.search_vector, st.ts_q), 0.0) * 3.0
                + similarity(unaccent(lower(s.name)), st.norm_term)
            ) AS score
        FROM nearby_merchants nm
        JOIN merchant_services ms ON ms.merchant_id = nm.id
        JOIN master_services s ON s.id = ms.master_service_id
        CROSS JOIN search_terms st
        WHERE (:scope IN ('ALL', 'SERVICE', 'RENTAL'))
          AND ms.is_available = TRUE
          AND s.status = 'ACTIVE'
          AND (
              s.search_vector @@ st.ts_q
              OR unaccent(lower(s.name)) LIKE '%' || st.norm_term || '%'
              OR similarity(unaccent(lower(s.name)), st.norm_term) > 0.30
          )
    ),
    all_matches AS (
        SELECT * FROM product_matches
        UNION ALL
        SELECT * FROM service_matches
    ),
    best_per_term AS (
        SELECT DISTINCT ON (merchant_id, term_idx)
            merchant_id,
            term_idx,
            query_term,
            item_kind,
            merchant_item_id,
            master_id,
            name,
            brand,
            raw_price,
            currency,
            effective_show_price,
            price_type,
            score
        FROM all_matches
        ORDER BY merchant_id, term_idx, score DESC
    )
    SELECT
        nm.id AS merchant_id,
        nm.business_name,
        nm.business_activity,
        nm.storefront_image_url,
        nm.logo_image_url,
        nm.slug,
        nm.address_text,
        nm.city,
        nm.lat,
        nm.lon,
        nm.distance_meters,
        nm.whatsapp_number,
        nm.show_prices,
        nm.rating_avg,
        nm.review_count,
        b.term_idx,
        b.query_term,
        b.item_kind,
        b.merchant_item_id,
        b.master_id,
        b.name,
        b.brand,
        b.raw_price,
        b.currency,
        b.effective_show_price,
        b.price_type
    FROM best_per_term b
    JOIN nearby_merchants nm ON nm.id = b.merchant_id
    ORDER BY nm.id, b.term_idx
    """
)


async def search_nearby_merchants(
    db: AsyncSession, req: ConsumerSearchRequest
) -> ConsumerSearchResponse:
    result = await db.execute(
        SEARCH_SQL,
        {
            "terms": req.queries,
            "lat": req.latitude,
            "lon": req.longitude,
            "radius_meters": req.radius_meters,
            "scope": req.scope,
        },
    )
    rows = result.mappings().all()

    if not rows:
        return ConsumerSearchResponse(
            queries=req.queries,
            total_merchants=0,
            sort_by=req.sort_by,
            results=[],
        )

    grouped_meta: dict[UUID, dict] = {}
    grouped_items: dict[UUID, list[MatchedOfferingOut]] = defaultdict(list)

    for row in rows:
        mid: UUID = row["merchant_id"]
        if mid not in grouped_meta:
            grouped_meta[mid] = dict(row)

        can_show_price = bool(row["effective_show_price"]) and (row["raw_price"] is not None)
        grouped_items[mid].append(
            MatchedOfferingOut(
                query_term=row["query_term"],
                item_kind=row["item_kind"],
                merchant_item_id=row["merchant_item_id"],
                master_id=row["master_id"],
                name=row["name"],
                brand=row["brand"],
                visible_price=Decimal(row["raw_price"]) if can_show_price else None,
                currency=row["currency"],
                price_on_request=not can_show_price,
                price_type=row["price_type"],
            )
        )

    # Cargar horarios en lote para calcular is_open_now y franjas del día
    merchant_ids = list(grouped_meta.keys())
    merchants_with_hours = (
        (
            await db.execute(
                select(Merchant)
                .options(selectinload(Merchant.hours), selectinload(Merchant.special_hours))
                .where(Merchant.id.in_(merchant_ids))
            )
        )
        .scalars()
        .all()
    )
    hours_map = {m.id: m for m in merchants_with_hours}

    output: list[ConsumerMerchantMatchOut] = []
    total_queries = len(req.queries)

    for mid, meta in grouped_meta.items():
        m_obj = hours_map[mid]
        is_open, today_slots = compute_open_status(
            m_obj.hours, m_obj.special_hours, tz_name=req.timezone
        )
        if req.only_open and not is_open:
            continue

        items = grouped_items[mid]
        matched_count = len(items)
        dist_m = int(round(float(meta["distance_meters"])))
        item_names = ", ".join(it.name for it in items)
        wa_msg = (
            f"Hola {meta['business_name']}! Busqué en DondeCompro y vi que tienen: "
            f"{item_names}. ¿Podrías confirmarme precio y disponibilidad?"
        )

        output.append(
            ConsumerMerchantMatchOut(
                merchant_id=mid,
                business_name=meta["business_name"],
                business_activity=str(meta.get("business_activity") or "ARTICULOS_Y_SERVICIOS"),
                storefront_image_url=meta.get("storefront_image_url"),
                logo_image_url=meta.get("logo_image_url"),
                slug=meta["slug"],
                address_text=meta["address_text"],
                city=meta["city"],
                latitude=float(meta["lat"]),
                longitude=float(meta["lon"]),
                distance_meters=dist_m,
                distance_km=round(dist_m / 1000.0, 2),
                matched_count=matched_count,
                total_queries=total_queries,
                marker_color="orange",
                marker_badge_count=matched_count,
                rating_avg=Decimal(meta["rating_avg"]),
                review_count=int(meta["review_count"]),
                show_prices=bool(meta["show_prices"]),
                whatsapp_number=meta["whatsapp_number"],
                whatsapp_inquiry_url=build_whatsapp_url(meta["whatsapp_number"], wa_msg),
                is_open_now=is_open,
                today_hours=today_slots,
                matched_items=items,
            )
        )

    # Ordenamiento solicitado por el consumidor
    if req.sort_by == "distance":
        output.sort(key=lambda x: (x.distance_meters, -x.matched_count, -x.rating_avg))
    elif req.sort_by == "rating":
        output.sort(key=lambda x: (-x.rating_avg, -x.review_count, x.distance_meters))
    else:  # "matches"
        output.sort(key=lambda x: (-x.matched_count, x.distance_meters, -x.rating_avg))

    trimmed = output[: req.limit]

    # Registrar demanda anónima geolocalizada (Radar de Demanda Insatisfecha)
    try:
        import unicodedata

        from app.modules.geo.models import SearchDemandLog
        from app.shared.geo import make_geography_point

        pt = make_geography_point(req.latitude, req.longitude)
        for q_raw in req.queries:
            q_clean = q_raw.strip()
            if len(q_clean) < 2:
                continue
            nfkd = unicodedata.normalize("NFKD", q_clean.lower())
            norm = "".join(c for c in nfkd if not unicodedata.combining(c))
            db.add(
                SearchDemandLog(
                    query_term=q_clean[:120],
                    norm_term=norm[:120],
                    location=pt,
                    results_count=len(trimmed),
                )
            )
        await db.commit()
    except Exception:
        await db.rollback()

    return ConsumerSearchResponse(
        queries=req.queries,
        total_merchants=len(trimmed),
        sort_by=req.sort_by,
        results=trimmed,
    )


SUGGEST_SQL = text(
    """
    WITH raw_suggestions AS (
        SELECT
            r.name AS label,
            'RUBRO'::text AS belongs_to,
            'RUBRO'::text AS kind,
            CASE
                WHEN unaccent(lower(r.name)) LIKE unaccent(lower(:prefix)) THEN 1
                ELSE 2
            END AS prio
        FROM rubros r
        WHERE r.is_active = TRUE
          AND unaccent(lower(r.name)) LIKE unaccent(lower(:contains))

        UNION ALL

        SELECT
            p.name AS label,
            COALESCE(c.name, r.name, 'ARTICULO') AS belongs_to,
            'PRODUCT'::text AS kind,
            CASE
                WHEN unaccent(lower(p.name)) LIKE unaccent(lower(:prefix)) THEN 1
                ELSE 2
            END AS prio
        FROM master_products p
        LEFT JOIN categories c ON c.id = p.category_id
        LEFT JOIN rubros r ON r.id = p.rubro_id
        WHERE :scope IN ('ALL', 'PRODUCT', 'RENTAL')
          AND p.status = 'ACTIVE'
          AND unaccent(lower(p.name)) LIKE unaccent(lower(:contains))

        UNION ALL

        SELECT
            g.canonical_name AS label,
            COALESCE(cc.name, cr.name, 'ARTICULO') AS belongs_to,
            'PRODUCT'::text AS kind,
            CASE
                WHEN unaccent(lower(g.canonical_name)) LIKE unaccent(lower(:prefix)) THEN 1
                ELSE 2
            END AS prio
        FROM global_catalog_products g
        LEFT JOIN catalog_categories cc ON cc.id = g.category_id
        LEFT JOIN catalog_rubros cr ON cr.id = g.rubro_id
        WHERE :scope IN ('ALL', 'PRODUCT', 'RENTAL')
          AND unaccent(lower(g.canonical_name)) LIKE unaccent(lower(:contains))

        UNION ALL

        SELECT
            s.name AS label,
            'SERVICIO'::text AS belongs_to,
            'SERVICE'::text AS kind,
            CASE
                WHEN unaccent(lower(s.name)) LIKE unaccent(lower(:prefix)) THEN 1
                ELSE 2
            END AS prio
        FROM master_services s
        WHERE :scope IN ('ALL', 'SERVICE', 'RENTAL')
          AND s.status = 'ACTIVE'
          AND unaccent(lower(s.name)) LIKE unaccent(lower(:contains))

        UNION ALL

        SELECT DISTINCT
            b.brand AS label,
            'MARCA'::text AS belongs_to,
            'BRAND'::text AS kind,
            CASE
                WHEN unaccent(lower(b.brand)) LIKE unaccent(lower(:prefix)) THEN 1
                ELSE 2
            END AS prio
        FROM (
            SELECT brand FROM master_products WHERE brand IS NOT NULL AND brand <> ''
            UNION
            SELECT brand FROM global_catalog_products WHERE brand IS NOT NULL AND brand <> ''
        ) b
        WHERE :scope IN ('ALL', 'PRODUCT', 'RENTAL')
          AND unaccent(lower(b.brand)) LIKE unaccent(lower(:contains))
    )
    SELECT DISTINCT ON (upper(label), kind)
        label,
        belongs_to,
        kind,
        prio
    FROM raw_suggestions
    ORDER BY upper(label), kind, prio ASC
    LIMIT :raw_limit
    """
)


async def suggest_terms(
    db: AsyncSession,
    *,
    q: str,
    scope: str = "ALL",
    limit: int = 10,
) -> SearchSuggestResponse:
    """Autocompleta artículos, servicios, rubros y marcas mostrando 'Nombre - Pertenencia'."""
    clean = q.strip()
    if not clean:
        return SearchSuggestResponse(query="", suggestions=[])

    rows = (
        await db.execute(
            SUGGEST_SQL,
            {
                "prefix": f"{clean}%",
                "contains": f"%{clean}%",
                "scope": scope,
                "raw_limit": limit * 3,
            },
        )
    ).mappings().all()

    sorted_rows = sorted(rows, key=lambda r: (int(r["prio"]), str(r["label"]).upper()))[:limit]
    suggestions = [
        SearchSuggestionOut(
            label=str(r["label"]),
            belongs_to=str(r["belongs_to"]),
            kind=r["kind"],
            display=f"{r['label']} - {r['belongs_to']}",
        )
        for r in sorted_rows
    ]
    return SearchSuggestResponse(query=clean, suggestions=suggestions)
