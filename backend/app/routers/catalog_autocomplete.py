"""Endpoints FastAPI de Autocompletado, Escaneo de Código de Barras y Taxonomía Comercial."""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Select, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.rate_limit import _get_redis
from app.core.security import decode_token
from app.modules.auth.models import MerchantUser
from app.modules.catalog.autocomplete_schemas import (
    BarcodeLookupResponse,
    CatalogSearchResponse,
    GlobalProductOut,
    MerchantInventoryMatchOut,
    TaxonomyCategoryOut,
    TaxonomyNodeOut,
    TaxonomyRubroOut,
    TaxonomySubcategoryOut,
    TaxonomyTreeOut,
)
from app.modules.catalog.barcode_utils import validate_barcode
from app.modules.catalog.global_models import (
    CatalogCategory,
    CatalogRubro,
    GlobalCatalogProduct,
)
from app.modules.catalog.models import MasterProduct
from app.modules.inventory.models import MerchantProduct
from app.modules.merchants.models import Merchant

router = APIRouter(
    prefix="/catalog",
    tags=["Catálogo Maestro Global y Autocompletado POS"],
)

_optional_bearer = HTTPBearer(auto_error=False)
_TAXONOMY_CACHE_KEY = "catalog:taxonomy:tree:v1"


async def _resolve_optional_merchant_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(_optional_bearer),
    x_merchant_id: UUID | None = Header(default=None, alias="X-Merchant-ID"),
    db: AsyncSession = Depends(get_db),
) -> UUID | None:
    """Si viene JWT válido + X-Merchant-ID autorizado, retorna el UUID del comercio activo."""
    if not credentials or not x_merchant_id:
        return None
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("type") != "access" or not payload.get("sub"):
            return None
        user_id = UUID(str(payload["sub"]))
    except Exception:
        return None

    stmt = (
        select(MerchantUser.merchant_id)
        .join(Merchant, Merchant.id == MerchantUser.merchant_id)
        .where(
            MerchantUser.user_id == user_id,
            MerchantUser.merchant_id == x_merchant_id,
            MerchantUser.is_active.is_(True),
            Merchant.activo.is_(True),
        )
    )
    return (await db.execute(stmt)).scalar_one_or_none()


def _serialize_global_product(
    obj: GlobalCatalogProduct,
    similarity_score: float | None = None,
) -> GlobalProductOut:
    return GlobalProductOut(
        id=obj.id,
        barcode=obj.barcode,
        canonical_name=obj.canonical_name,
        brand=obj.brand,
        presentation=obj.presentation,
        image_url=obj.image_url,
        source=obj.source,
        is_verified=obj.is_verified,
        rubro=TaxonomyNodeOut.model_validate(obj.rubro) if obj.rubro else None,
        category=TaxonomyNodeOut.model_validate(obj.category) if obj.category else None,
        subcategory=TaxonomyNodeOut.model_validate(obj.subcategory) if obj.subcategory else None,
        similarity_score=round(similarity_score, 4) if similarity_score is not None else None,
    )


@router.get("/barcode/{barcode}", response_model=BarcodeLookupResponse)
async def lookup_by_barcode(
    barcode: str,
    merchant_id: UUID | None = Depends(_resolve_optional_merchant_id),
    db: AsyncSession = Depends(get_db),
) -> BarcodeLookupResponse:
    """Escaneo instantáneo para POS y alta rápida de productos.

    1. Valida formato y dígito verificador GS1 (EAN-13 / EAN-8 / UPC-A).
    2. Si hay comercio autenticado (JWT + X-Merchant-ID), busca primero en su inventario propio.
    3. Si el comercio aún no lo tiene, consulta `global_catalog_products` con su taxonomía.
    """
    validation = validate_barcode(barcode)
    normalized = validation.normalized

    merchant_match: MerchantInventoryMatchOut | None = None
    if merchant_id and normalized:
        inv_stmt = (
            select(MerchantProduct)
            .join(MasterProduct, MasterProduct.id == MerchantProduct.master_product_id)
            .options(selectinload(MerchantProduct.master_product))
            .where(
                MerchantProduct.merchant_id == merchant_id,
                or_(
                    MasterProduct.ean_barcode == normalized,
                    MerchantProduct.internal_sku == normalized,
                ),
            )
            .limit(1)
        )
        mp = (await db.execute(inv_stmt)).scalar_one_or_none()
        if mp is not None:
            master = mp.master_product
            merchant_match = MerchantInventoryMatchOut(
                merchant_product_id=mp.id,
                master_product_id=mp.master_product_id,
                name=master.name,
                brand=master.brand,
                ean_barcode=master.ean_barcode,
                internal_sku=mp.internal_sku,
                sale_price=mp.sale_price,
                cost_price=mp.cost_price,
                currency=mp.currency,
                stock_qty=mp.stock_qty,
                min_stock_alert=mp.min_stock_alert,
                track_stock=mp.track_stock,
                is_available=mp.is_available,
                image_url=master.default_image_url,
            )

    if merchant_match is not None:
        return BarcodeLookupResponse(
            barcode=normalized,
            barcode_valid=validation.is_valid,
            barcode_format=validation.format,
            validation_error=validation.reason,
            found=True,
            found_in_merchant=True,
            found_in_global=False,
            merchant_product=merchant_match,
            global_product=None,
        )

    global_match: GlobalProductOut | None = None
    if validation.is_valid:
        g_stmt = (
            select(GlobalCatalogProduct)
            .options(
                selectinload(GlobalCatalogProduct.rubro),
                selectinload(GlobalCatalogProduct.category),
                selectinload(GlobalCatalogProduct.subcategory),
            )
            .where(GlobalCatalogProduct.barcode == normalized)
            .limit(1)
        )
        gp = (await db.execute(g_stmt)).scalar_one_or_none()
        if gp is not None:
            global_match = _serialize_global_product(gp)

    return BarcodeLookupResponse(
        barcode=normalized,
        barcode_valid=validation.is_valid,
        barcode_format=validation.format,
        validation_error=validation.reason,
        found=global_match is not None,
        found_in_merchant=False,
        found_in_global=global_match is not None,
        merchant_product=None,
        global_product=global_match,
    )


@router.get("/search", response_model=CatalogSearchResponse)
async def search_global_catalog(
    q: str = Query(..., min_length=2, max_length=120, description="Nombre, marca o prefijo EAN"),
    rubro_id: UUID | None = Query(default=None),
    category_id: UUID | None = Query(default=None),
    subcategory_id: UUID | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> CatalogSearchResponse:
    """Búsqueda híbrida: prefijo exacto de código de barras o similitud trigram (pg_trgm)."""
    term = q.strip()
    is_numeric = term.isdigit()

    name_sim = func.similarity(GlobalCatalogProduct.canonical_name, term)
    brand_sim = func.coalesce(func.similarity(GlobalCatalogProduct.brand, term), literal(0.0))
    best_sim = func.greatest(name_sim, brand_sim)

    exact_rank = case(
        (GlobalCatalogProduct.barcode == term, 3),
        (GlobalCatalogProduct.barcode.startswith(term), 2),
        (GlobalCatalogProduct.canonical_name.ilike(f"%{term}%"), 1),
        else_=0,
    )

    stmt: Select[tuple[GlobalCatalogProduct, float]] = (
        select(GlobalCatalogProduct, best_sim.label("sim"))
        .options(
            selectinload(GlobalCatalogProduct.rubro),
            selectinload(GlobalCatalogProduct.category),
            selectinload(GlobalCatalogProduct.subcategory),
        )
    )

    if rubro_id is not None:
        stmt = stmt.where(GlobalCatalogProduct.rubro_id == rubro_id)
    if category_id is not None:
        stmt = stmt.where(GlobalCatalogProduct.category_id == category_id)
    if subcategory_id is not None:
        stmt = stmt.where(GlobalCatalogProduct.subcategory_id == subcategory_id)

    if is_numeric:
        stmt = stmt.where(
            or_(
                GlobalCatalogProduct.barcode.startswith(term),
                GlobalCatalogProduct.canonical_name.ilike(f"%{term}%"),
            )
        )
    else:
        stmt = stmt.where(
            or_(
                GlobalCatalogProduct.canonical_name.ilike(f"%{term}%"),
                GlobalCatalogProduct.brand.ilike(f"%{term}%"),
                name_sim >= 0.18,
                brand_sim >= 0.25,
            )
        )

    stmt = stmt.order_by(
        exact_rank.desc(),
        GlobalCatalogProduct.is_verified.desc(),
        best_sim.desc(),
        GlobalCatalogProduct.canonical_name.asc(),
    ).limit(limit)

    rows = (await db.execute(stmt)).all()
    items = [_serialize_global_product(prod, float(sim or 0.0)) for prod, sim in rows]
    return CatalogSearchResponse(query=term, total=len(items), items=items)


@router.get("/taxonomy", response_model=TaxonomyTreeOut)
async def get_catalog_taxonomy(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> TaxonomyTreeOut:
    """Devuelve el árbol completo Rubros -> Categorías -> Subcategorías (con caché Redis/HTTP)."""
    response.headers["Cache-Control"] = "public, max-age=300"

    try:
        redis = _get_redis()
        cached = await redis.get(_TAXONOMY_CACHE_KEY)
        if cached:
            return TaxonomyTreeOut(**json.loads(cached))
    except Exception:
        pass

    stmt = (
        select(CatalogRubro)
        .where(CatalogRubro.is_active.is_(True))
        .options(selectinload(CatalogRubro.categories).selectinload(CatalogCategory.subcategories))
        .order_by(CatalogRubro.sort_order.asc(), CatalogRubro.name.asc())
    )
    rubros = (await db.execute(stmt)).scalars().unique().all()

    total_cats = 0
    total_subs = 0
    rubro_nodes: list[TaxonomyRubroOut] = []
    for r in rubros:
        cat_nodes: list[TaxonomyCategoryOut] = []
        for c in r.categories:
            sub_nodes = [
                TaxonomySubcategoryOut(
                    id=s.id, slug=s.slug, name=s.name, sort_order=s.sort_order
                )
                for s in c.subcategories
            ]
            total_subs += len(sub_nodes)
            cat_nodes.append(
                TaxonomyCategoryOut(
                    id=c.id,
                    slug=c.slug,
                    name=c.name,
                    sort_order=c.sort_order,
                    subcategories=sub_nodes,
                )
            )
        total_cats += len(cat_nodes)
        rubro_nodes.append(
            TaxonomyRubroOut(
                id=r.id,
                slug=r.slug,
                name=r.name,
                icon=r.icon,
                sort_order=r.sort_order,
                is_active=r.is_active,
                categories=cat_nodes,
            )
        )

    tree = TaxonomyTreeOut(
        rubros=rubro_nodes,
        total_rubros=len(rubro_nodes),
        total_categories=total_cats,
        total_subcategories=total_subs,
    )

    try:
        redis = _get_redis()
        await redis.set(_TAXONOMY_CACHE_KEY, tree.model_dump_json(), ex=300)
    except Exception:
        pass

    return tree
