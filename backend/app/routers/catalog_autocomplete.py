"""Endpoints FastAPI de Autocompletado, Escaneo de Código de Barras y Taxonomía Comercial."""

import json
import re
import unicodedata
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Select, case, func, literal, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import require_db_admin_or_global_admin
from app.core.rate_limit import _get_redis
from app.core.security import decode_token
from app.modules.auth.models import MerchantUser, User
from app.modules.catalog.autocomplete_schemas import (
    BarcodeLookupResponse,
    BrandRenameIn,
    BrandRenameOut,
    BrandSummaryOut,
    CatalogSearchResponse,
    GlobalProductCreateIn,
    GlobalProductListOut,
    GlobalProductOut,
    GlobalProductUpdateIn,
    MerchantInventoryMatchOut,
    TaxonomyCategoryCreateIn,
    TaxonomyCategoryOut,
    TaxonomyNodeOut,
    TaxonomyRubroCreateIn,
    TaxonomyRubroOut,
    TaxonomyRubroUpdateIn,
    TaxonomySubcategoryCreateIn,
    TaxonomySubcategoryOut,
    TaxonomyTreeOut,
)
from app.modules.catalog.barcode_utils import validate_barcode
from app.modules.catalog.global_models import (
    CatalogCategory,
    CatalogRubro,
    CatalogSubcategory,
    GlobalCatalogProduct,
)
from app.modules.catalog.models import MasterProduct, Rubro
from app.modules.inventory.models import MerchantProduct
from app.modules.merchants.models import Merchant
from app.shared.utils import normalize_unit_type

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
        unit_type=obj.unit_type,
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
                unit_type=mp.unit_type,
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
    unit_type: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
) -> CatalogSearchResponse:
    """Búsqueda híbrida: prefijo EAN o similitud trigram (pg_trgm + unaccent)."""
    term = q.strip().upper()
    is_numeric = term.isdigit()

    unacc_term = func.unaccent(literal(term))
    unacc_name = func.unaccent(func.upper(GlobalCatalogProduct.canonical_name))
    unacc_brand = func.unaccent(func.upper(func.coalesce(GlobalCatalogProduct.brand, literal(""))))

    name_sim = func.similarity(unacc_name, unacc_term)
    brand_sim = func.similarity(unacc_brand, unacc_term)
    best_sim = func.greatest(name_sim, brand_sim)

    exact_rank = case(
        (GlobalCatalogProduct.barcode == term, 3),
        (GlobalCatalogProduct.barcode.startswith(term), 2),
        (unacc_name.ilike(func.concat("%", unacc_term, "%")), 1),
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
    if unit_type and unit_type.strip():
        try:
            norm_unit = normalize_unit_type(unit_type, default_if_empty=False)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from None
        stmt = stmt.where(GlobalCatalogProduct.unit_type == norm_unit)

    if is_numeric:
        stmt = stmt.where(
            or_(
                GlobalCatalogProduct.barcode.startswith(term),
                unacc_name.ilike(func.concat("%", unacc_term, "%")),
            )
        )
    else:
        stmt = stmt.where(
            or_(
                unacc_name.ilike(func.concat("%", unacc_term, "%")),
                unacc_brand.ilike(func.concat("%", unacc_term, "%")),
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


# ==============================================================================
# MANTENIMIENTO ADMIN: ARTÍCULOS GLOBALES, MARCAS, RUBROS Y SUBRUBROS
# ==============================================================================


def _slugify(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.strip().lower())
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", "-", no_accents).strip("-")


async def _invalidate_taxonomy_cache() -> None:
    try:
        redis = _get_redis()
        await redis.delete(_TAXONOMY_CACHE_KEY)
    except Exception:
        pass


@router.get("/admin/global-products", response_model=GlobalProductListOut)
async def admin_list_global_products(
    q: str | None = Query(default=None, description="Buscar por nombre, marca o código de barras"),
    rubro_id: UUID | None = Query(default=None),
    category_id: UUID | None = Query(default=None),
    subcategory_id: UUID | None = Query(default=None),
    brand: str | None = Query(default=None),
    unit_type: str | None = Query(default=None),
    verified: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> GlobalProductListOut:
    """Listado filtrable de artículos del Catálogo Maestro Global para Mantenimiento Admin."""
    filters = []
    if q and q.strip():
        term = q.strip().upper()
        unacc_term = func.unaccent(literal(term))
        filters.append(
            or_(
                GlobalCatalogProduct.barcode.ilike(f"%{term}%"),
                func.unaccent(func.upper(GlobalCatalogProduct.canonical_name)).ilike(
                    func.concat("%", unacc_term, "%")
                ),
                func.unaccent(
                    func.upper(func.coalesce(GlobalCatalogProduct.brand, literal("")))
                ).ilike(func.concat("%", unacc_term, "%")),
            )
        )
    if rubro_id is not None:
        filters.append(GlobalCatalogProduct.rubro_id == rubro_id)
    if category_id is not None:
        filters.append(GlobalCatalogProduct.category_id == category_id)
    if subcategory_id is not None:
        filters.append(GlobalCatalogProduct.subcategory_id == subcategory_id)
    if brand is not None and brand.strip():
        filters.append(
            func.unaccent(func.upper(func.coalesce(GlobalCatalogProduct.brand, literal(""))))
            == func.unaccent(literal(brand.strip().upper()))
        )
    if unit_type is not None and unit_type.strip():
        try:
            norm_unit = normalize_unit_type(unit_type, default_if_empty=False)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from None
        filters.append(GlobalCatalogProduct.unit_type == norm_unit)
    if verified is not None:
        filters.append(GlobalCatalogProduct.is_verified.is_(verified))

    total_stmt = select(func.count(GlobalCatalogProduct.id)).where(*filters)
    total = int((await db.execute(total_stmt)).scalar_one() or 0)

    verified_stmt = select(func.count(GlobalCatalogProduct.id)).where(
        *filters, GlobalCatalogProduct.is_verified.is_(True)
    )
    verified_total = int((await db.execute(verified_stmt)).scalar_one() or 0)

    items_stmt = (
        select(GlobalCatalogProduct)
        .options(
            selectinload(GlobalCatalogProduct.rubro),
            selectinload(GlobalCatalogProduct.category),
            selectinload(GlobalCatalogProduct.subcategory),
        )
        .where(*filters)
        .order_by(
            GlobalCatalogProduct.is_verified.desc(),
            GlobalCatalogProduct.canonical_name.asc(),
        )
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(items_stmt)).scalars().all()
    return GlobalProductListOut(
        total=total,
        verified_total=verified_total,
        items=[_serialize_global_product(p) for p in rows],
    )


@router.post(
    "/admin/global-products",
    response_model=GlobalProductOut,
    status_code=status.HTTP_201_CREATED,
)
async def admin_create_global_product(
    payload: GlobalProductCreateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> GlobalProductOut:
    """Da de alta un artículo global (barcode opcional, único si se informa)."""
    normalized_barcode: str | None = None
    if payload.barcode is not None:
        check = validate_barcode(payload.barcode)
        if not check.is_valid:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=check.reason or "Código de barras inválido.",
            )
        normalized_barcode = check.normalized
        dup = (
            await db.execute(
                select(GlobalCatalogProduct.canonical_name).where(
                    GlobalCatalogProduct.barcode == normalized_barcode
                )
            )
        ).scalar_one_or_none()
        if dup is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Ya existe un artículo global con el código {normalized_barcode}: {dup}."
                ),
            )

    prod = GlobalCatalogProduct(
        barcode=normalized_barcode,
        canonical_name=payload.canonical_name.strip().upper(),
        brand=payload.brand.strip().upper() if payload.brand and payload.brand.strip() else None,
        rubro_id=payload.rubro_id,
        category_id=payload.category_id,
        subcategory_id=payload.subcategory_id,
        presentation=(
            payload.presentation.strip().upper()
            if payload.presentation and payload.presentation.strip()
            else None
        ),
        unit_type=payload.unit_type,
        image_url=payload.image_url.strip() if payload.image_url else None,
        source=payload.source or "manual_verified",
        is_verified=payload.is_verified,
    )
    db.add(prod)
    await db.commit()

    loaded = (
        await db.execute(
            select(GlobalCatalogProduct)
            .options(
                selectinload(GlobalCatalogProduct.rubro),
                selectinload(GlobalCatalogProduct.category),
                selectinload(GlobalCatalogProduct.subcategory),
            )
            .where(GlobalCatalogProduct.id == prod.id)
        )
    ).scalar_one()
    return _serialize_global_product(loaded)


@router.patch("/admin/global-products/{product_id}", response_model=GlobalProductOut)
async def admin_update_global_product(
    product_id: UUID,
    payload: GlobalProductUpdateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> GlobalProductOut:
    """Edita un artículo del catálogo global (nombre, marca, taxonomía o verificación)."""
    prod = (
        await db.execute(
            select(GlobalCatalogProduct).where(GlobalCatalogProduct.id == product_id)
        )
    ).scalar_one_or_none()
    if prod is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artículo no encontrado.")

    data = payload.model_dump(exclude_unset=True)
    if "barcode" in data:
        new_bc = data["barcode"]
        if new_bc is not None:
            check = validate_barcode(new_bc)
            if not check.is_valid:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=check.reason or "Código de barras inválido.",
                )
            dup = (
                await db.execute(
                    select(GlobalCatalogProduct.canonical_name).where(
                        GlobalCatalogProduct.barcode == check.normalized,
                        GlobalCatalogProduct.id != prod.id,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=(
                        f"Ya existe otro artículo con el código {check.normalized}: {dup}."
                    ),
                )
            data["barcode"] = check.normalized
    for field, val in data.items():
        if isinstance(val, str) and field in ("canonical_name", "brand", "presentation"):
            val = val.strip().upper() or None
        elif isinstance(val, str):
            val = val.strip() or None
        setattr(prod, field, val)

    await db.commit()
    loaded = (
        await db.execute(
            select(GlobalCatalogProduct)
            .options(
                selectinload(GlobalCatalogProduct.rubro),
                selectinload(GlobalCatalogProduct.category),
                selectinload(GlobalCatalogProduct.subcategory),
            )
            .where(GlobalCatalogProduct.id == prod.id)
        )
    ).scalar_one()
    return _serialize_global_product(loaded)


@router.delete(
    "/admin/global-products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def admin_delete_global_product(
    product_id: UUID,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    prod = (
        await db.execute(
            select(GlobalCatalogProduct).where(GlobalCatalogProduct.id == product_id)
        )
    ).scalar_one_or_none()
    if prod is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artículo no encontrado.")
    await db.delete(prod)
    await db.commit()


@router.get("/admin/brands", response_model=list[BrandSummaryOut])
async def admin_list_brands(
    q: str | None = Query(default=None),
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[BrandSummaryOut]:
    """Listado consolidado de marcas en global_catalog_products con conteo de artículos."""
    stmt = (
        select(
            GlobalCatalogProduct.brand,
            func.count(GlobalCatalogProduct.id).label("cnt"),
            func.count(GlobalCatalogProduct.id)
            .filter(GlobalCatalogProduct.is_verified.is_(True))
            .label("ver_cnt"),
        )
        .where(GlobalCatalogProduct.brand.is_not(None), GlobalCatalogProduct.brand != "")
        .group_by(GlobalCatalogProduct.brand)
        .order_by(func.count(GlobalCatalogProduct.id).desc(), GlobalCatalogProduct.brand.asc())
    )
    if q and q.strip():
        unacc_q = func.unaccent(literal(q.strip().upper()))
        stmt = stmt.where(
            func.unaccent(func.upper(GlobalCatalogProduct.brand)).ilike(
                func.concat("%", unacc_q, "%")
            )
        )

    rows = (await db.execute(stmt)).all()
    return [
        BrandSummaryOut(
            brand=str(r.brand),
            products_count=int(r.cnt),
            verified_count=int(r.ver_cnt or 0),
        )
        for r in rows
    ]


@router.post("/admin/brands/rename", response_model=BrandRenameOut)
async def admin_rename_brand(
    payload: BrandRenameIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> BrandRenameOut:
    """Renombra o unifica una marca en todos los artículos del catálogo global."""
    old_b = payload.old_brand.strip()
    new_b = payload.new_brand.strip()
    if not old_b or not new_b:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Debés indicar marca origen y marca destino.",
        )
    res = await db.execute(
        update(GlobalCatalogProduct)
        .where(func.lower(GlobalCatalogProduct.brand) == old_b.lower())
        .values(brand=new_b)
    )
    await db.commit()
    return BrandRenameOut(
        updated_count=int(res.rowcount or 0),
        old_brand=old_b,
        new_brand=new_b,
    )


@router.post(
    "/admin/taxonomy/rubros",
    response_model=TaxonomyRubroOut,
    status_code=status.HTTP_201_CREATED,
)
async def admin_create_taxonomy_rubro(
    payload: TaxonomyRubroCreateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> TaxonomyRubroOut:
    slug = _slugify(payload.name)
    exists = (
        await db.execute(select(CatalogRubro.id).where(CatalogRubro.slug == slug))
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="Ya existe un rubro con ese nombre.")
    obj = CatalogRubro(
        slug=slug,
        name=payload.name.strip(),
        icon=payload.icon.strip() if payload.icon else None,
        sort_order=payload.sort_order,
        is_active=True,
    )
    db.add(obj)
    # Sincronizar también en la tabla `rubros` usada por los comercios
    dup_rubro = (
        await db.execute(select(Rubro.id).where(Rubro.slug == slug))
    ).scalar_one_or_none()
    if dup_rubro is None:
        db.add(
            Rubro(
                slug=slug,
                name=payload.name.strip(),
                description=f"Rubro creado desde Mantenimiento ({payload.name.strip()})",
                is_active=True,
            )
        )
    await db.commit()
    await db.refresh(obj)
    await _invalidate_taxonomy_cache()
    return TaxonomyRubroOut(
        id=obj.id,
        slug=obj.slug,
        name=obj.name,
        icon=obj.icon,
        sort_order=obj.sort_order,
        is_active=obj.is_active,
        categories=[],
    )


@router.patch("/admin/taxonomy/rubros/{rubro_id}", response_model=TaxonomyRubroOut)
async def admin_update_taxonomy_rubro(
    rubro_id: UUID,
    payload: TaxonomyRubroUpdateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> TaxonomyRubroOut:
    obj = (
        await db.execute(select(CatalogRubro).where(CatalogRubro.id == rubro_id))
    ).scalar_one_or_none()
    if obj is None:
        raise HTTPException(status_code=404, detail="Rubro no encontrado.")
    for field, val in payload.model_dump(exclude_unset=True).items():
        if field == "name" and val:
            obj.name = val.strip()
            obj.slug = _slugify(val)
        else:
            setattr(obj, field, val)
    await db.commit()
    await db.refresh(obj)
    await _invalidate_taxonomy_cache()
    return TaxonomyRubroOut(
        id=obj.id,
        slug=obj.slug,
        name=obj.name,
        icon=obj.icon,
        sort_order=obj.sort_order,
        is_active=obj.is_active,
        categories=[],
    )


@router.post(
    "/admin/taxonomy/categories",
    response_model=TaxonomyCategoryOut,
    status_code=status.HTTP_201_CREATED,
)
async def admin_create_taxonomy_category(
    payload: TaxonomyCategoryCreateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> TaxonomyCategoryOut:
    rubro = (
        await db.execute(select(CatalogRubro).where(CatalogRubro.id == payload.rubro_id))
    ).scalar_one_or_none()
    if rubro is None:
        raise HTTPException(status_code=404, detail="Rubro padre no encontrado.")
    slug = _slugify(f"{rubro.slug}-{payload.name}")
    exists = (
        await db.execute(select(CatalogCategory.id).where(CatalogCategory.slug == slug))
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="Ya existe esa categoría en el rubro.")
    obj = CatalogCategory(
        rubro_id=rubro.id,
        slug=slug,
        name=payload.name.strip(),
        sort_order=payload.sort_order,
    )
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    await _invalidate_taxonomy_cache()
    return TaxonomyCategoryOut(
        id=obj.id,
        slug=obj.slug,
        name=obj.name,
        sort_order=obj.sort_order,
        subcategories=[],
    )


@router.post(
    "/admin/taxonomy/subcategories",
    response_model=TaxonomySubcategoryOut,
    status_code=status.HTTP_201_CREATED,
)
async def admin_create_taxonomy_subcategory(
    payload: TaxonomySubcategoryCreateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> TaxonomySubcategoryOut:
    cat = (
        await db.execute(select(CatalogCategory).where(CatalogCategory.id == payload.category_id))
    ).scalar_one_or_none()
    if cat is None:
        raise HTTPException(status_code=404, detail="Categoría padre no encontrada.")
    slug = _slugify(f"{cat.slug}-{payload.name}")
    exists = (
        await db.execute(select(CatalogSubcategory.id).where(CatalogSubcategory.slug == slug))
    ).scalar_one_or_none()
    if exists:
        raise HTTPException(status_code=409, detail="Ya existe ese subrubro en la categoría.")
    obj = CatalogSubcategory(
        category_id=cat.id,
        slug=slug,
        name=payload.name.strip(),
        sort_order=payload.sort_order,
    )
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    await _invalidate_taxonomy_cache()
    return TaxonomySubcategoryOut(
        id=obj.id,
        slug=obj.slug,
        name=obj.name,
        sort_order=obj.sort_order,
    )


@router.delete(
    "/admin/taxonomy/subcategories/{subcategory_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def admin_delete_taxonomy_subcategory(
    subcategory_id: UUID,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    obj = (
        await db.execute(
            select(CatalogSubcategory).where(CatalogSubcategory.id == subcategory_id)
        )
    ).scalar_one_or_none()
    if obj is None:
        raise HTTPException(status_code=404, detail="Subrubro no encontrado.")
    await db.delete(obj)
    await db.commit()
    await _invalidate_taxonomy_cache()
