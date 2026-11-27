from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import MerchantContext
from app.modules.catalog import service as catalog_service
from app.modules.catalog.global_models import CatalogRubro, GlobalCatalogProduct
from app.modules.catalog.models import Category, MasterProduct, MasterService, Rubro
from app.modules.catalog.schemas import MasterProductOut, MasterServiceOut
from app.modules.inventory.models import (
    MerchantProduct,
    MerchantService,
    PriceUpdateLog,
    StockMovement,
)
from app.modules.inventory.schemas import (
    BulkPriceUpdateRequest,
    BulkPriceUpdateResponse,
    MerchantProductOut,
    MerchantProductSelectIn,
    MerchantProductUpdate,
    MerchantServiceOut,
    MerchantServiceSelectIn,
    MerchantServiceUpdate,
    QuickCreateProductRequest,
    StockAdjustmentRequest,
    StockMovementOut,
)
from app.modules.merchants.models import MerchantRubro
from app.shared.enums import (
    CatalogStatus,
    CategoryScope,
    ItemKind,
    OperatingMode,
    PriceUpdateReason,
    StockMovementType,
    StockReferenceType,
)
from app.shared.utils import normalize_unit_type


def _to_product_out(mp: MerchantProduct) -> MerchantProductOut:
    return MerchantProductOut(
        id=mp.id,
        merchant_id=mp.merchant_id,
        master_product_id=mp.master_product_id,
        master_name=mp.master_product.name,
        master_brand=mp.master_product.brand,
        master_ean_barcode=mp.master_product.ean_barcode,
        master_unit_measure=mp.master_product.unit_measure.value,
        unit_type=mp.unit_type,
        internal_sku=mp.internal_sku,
        sale_price=mp.sale_price,
        cost_price=mp.cost_price,
        currency=mp.currency,
        stock_qty=mp.stock_qty,
        min_stock_alert=mp.min_stock_alert,
        track_stock=mp.track_stock,
        is_available=mp.is_available,
        show_price_override=mp.show_price_override,
        updated_at=mp.updated_at,
    )


def _to_service_out(ms: MerchantService) -> MerchantServiceOut:
    return MerchantServiceOut(
        id=ms.id,
        merchant_id=ms.merchant_id,
        master_service_id=ms.master_service_id,
        master_name=ms.master_service.name,
        master_billing_unit=ms.master_service.billing_unit.value,
        price=ms.price,
        price_type=ms.price_type,
        currency=ms.currency,
        duration_minutes=ms.duration_minutes,
        offers_home_service=ms.offers_home_service,
        is_available=ms.is_available,
        show_price_override=ms.show_price_override,
        merchant_notes=ms.merchant_notes,
        updated_at=ms.updated_at,
    )


async def list_merchant_products(
    db: AsyncSession,
    merchant_id: UUID,
    only_available: bool = False,
    unit_type: str | None = None,
) -> list[MerchantProductOut]:
    stmt = (
        select(MerchantProduct)
        .options(selectinload(MerchantProduct.master_product))
        .where(MerchantProduct.merchant_id == merchant_id)
    )
    if only_available:
        stmt = stmt.where(MerchantProduct.is_available.is_(True))
    if unit_type and unit_type.strip():
        try:
            norm_unit = normalize_unit_type(unit_type, default_if_empty=False)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
            ) from None
        stmt = stmt.where(MerchantProduct.unit_type == norm_unit)
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_product_out(r) for r in rows]


async def bulk_select_products(
    db: AsyncSession,
    ctx: MerchantContext,
    items: list[MerchantProductSelectIn],
) -> list[MerchantProductOut]:
    master_ids = {item.master_product_id for item in items}
    master_rows = (
        (
            await db.execute(
                select(MasterProduct).where(
                    MasterProduct.id.in_(master_ids),
                    MasterProduct.status == CatalogStatus.ACTIVE,
                )
            )
        )
        .scalars()
        .all()
    )
    valid_masters = {m.id: m for m in master_rows}
    missing = master_ids - set(valid_masters.keys())
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Productos maestros inexistentes o inactivos: {[str(x) for x in missing]}",
        )

    existing_rows = (
        (
            await db.execute(
                select(MerchantProduct).where(
                    MerchantProduct.merchant_id == ctx.merchant.id,
                    MerchantProduct.master_product_id.in_(master_ids),
                )
            )
        )
        .scalars()
        .all()
    )
    existing_map = {r.master_product_id: r for r in existing_rows}

    default_track_stock = (
        ctx.merchant.operating_mode == OperatingMode.POS_FULL and ctx.merchant.en_funcionamiento
    )
    touched_ids: list[UUID] = []

    for item in items:
        track = item.track_stock if item.track_stock is not None else default_track_stock
        if not ctx.merchant.en_funcionamiento:
            track = False
        if item.master_product_id in existing_map:
            mp = existing_map[item.master_product_id]
            if item.sale_price is not None and item.sale_price != mp.sale_price:
                db.add(
                    PriceUpdateLog(
                        merchant_id=ctx.merchant.id,
                        item_kind=ItemKind.PRODUCT,
                        merchant_product_id=mp.id,
                        old_price=mp.sale_price,
                        new_price=item.sale_price,
                        reason=PriceUpdateReason.MANUAL,
                        updated_by=ctx.user.id,
                    )
                )
            mp.internal_sku = item.internal_sku
            mp.sale_price = item.sale_price
            mp.cost_price = item.cost_price
            mp.currency = item.currency.upper()
            mp.min_stock_alert = item.min_stock_alert
            mp.track_stock = track
            mp.is_available = item.is_available
            mp.show_price_override = item.show_price_override
            touched_ids.append(mp.id)
        else:
            mp = MerchantProduct(
                merchant_id=ctx.merchant.id,
                master_product_id=item.master_product_id,
                internal_sku=item.internal_sku,
                unit_type=item.unit_type,
                sale_price=item.sale_price,
                cost_price=item.cost_price,
                currency=item.currency.upper(),
                stock_qty=item.stock_qty if track else Decimal("0.000"),
                min_stock_alert=item.min_stock_alert,
                track_stock=track,
                is_available=item.is_available,
                show_price_override=item.show_price_override,
            )
            db.add(mp)
            await db.flush()
            touched_ids.append(mp.id)

            if track and item.stock_qty > 0:
                db.add(
                    StockMovement(
                        merchant_id=ctx.merchant.id,
                        merchant_product_id=mp.id,
                        movement_type=StockMovementType.IN_PURCHASE,
                        qty_delta=item.stock_qty,
                        balance_after=item.stock_qty,
                        reference_type=StockReferenceType.MANUAL,
                        notes="Stock inicial al seleccionar producto del catálogo maestro",
                        created_by=ctx.user.id,
                    )
                )

    await db.commit()

    refreshed = (
        (
            await db.execute(
                select(MerchantProduct)
                .options(selectinload(MerchantProduct.master_product))
                .where(MerchantProduct.id.in_(touched_ids))
            )
        )
        .scalars()
        .all()
    )
    return [_to_product_out(r) for r in refreshed]


async def _get_merchant_rubro_ids(db: AsyncSession, merchant_id: UUID) -> list[UUID]:
    return list(
        (
            await db.execute(
                select(MerchantRubro.rubro_id).where(MerchantRubro.merchant_id == merchant_id)
            )
        )
        .scalars()
        .all()
    )


_LEGACY_RUBRO_SLUG_ALIASES: dict[str, list[str]] = {
    "almacen-supermercado": ["almacen-y-autoservicio"],
    "ferreteria-construccion": ["ferreteria-y-corralon"],
    "gastronomia-panaderia": ["almacen-y-autoservicio"],
    "electricidad-iluminacion": ["ferreteria-y-corralon"],
    "pintureria-decoracion": ["ferreteria-y-corralon"],
}


async def _sync_global_products_to_master_for_rubros(
    db: AsyncSession, rubro_ids: list[UUID]
) -> None:
    """Sincroniza automáticamente artículos de global_catalog_products hacia master_products
    para los rubros asignados al comercio, de modo que aparezcan en su Catálogo Maestro."""
    rubro_rows = (
        await db.execute(select(Rubro.id, Rubro.slug).where(Rubro.id.in_(rubro_ids)))
    ).all()
    if not rubro_rows:
        return

    slug_to_rubro_id: dict[str, UUID] = {}
    for rid, rslug in rubro_rows:
        slug_to_rubro_id[rslug] = rid
        for alias in _LEGACY_RUBRO_SLUG_ALIASES.get(rslug, []):
            slug_to_rubro_id.setdefault(alias, rid)

    target_slugs = list(slug_to_rubro_id.keys())
    cat_rubros = (
        await db.execute(
            select(CatalogRubro.id, CatalogRubro.slug).where(CatalogRubro.slug.in_(target_slugs))
        )
    ).all()
    if not cat_rubros:
        return

    cr_id_to_rubro_id = {cr_id: slug_to_rubro_id[cr_slug] for cr_id, cr_slug in cat_rubros}
    globals_list = (
        await db.execute(
            select(GlobalCatalogProduct).where(
                GlobalCatalogProduct.rubro_id.in_(list(cr_id_to_rubro_id.keys()))
            )
        )
    ).scalars().all()
    if not globals_list:
        return

    barcodes = [g.barcode for g in globals_list if g.barcode]
    existing_eans = set(
        (
            await db.execute(
                select(MasterProduct.ean_barcode).where(MasterProduct.ean_barcode.in_(barcodes))
            )
        )
        .scalars()
        .all()
    )

    missing = [g for g in globals_list if g.barcode not in existing_eans]
    if not missing:
        return

    default_cat_id = (
        await db.execute(
            select(Category.id)
            .where(Category.scope.in_([CategoryScope.PRODUCT, CategoryScope.BOTH]))
            .limit(1)
        )
    ).scalar_one_or_none()
    if default_cat_id is None:
        return

    for g in missing:
        mapped_rubro_id = cr_id_to_rubro_id.get(g.rubro_id) if g.rubro_id else None
        db.add(
            MasterProduct(
                category_id=default_cat_id,
                rubro_id=mapped_rubro_id,
                name=g.canonical_name[:200],
                brand=g.brand[:120] if g.brand else None,
                ean_barcode=g.barcode,
                default_image_url=g.image_url[:500] if g.image_url else None,
                status=CatalogStatus.ACTIVE,
            )
        )
    await db.commit()


async def list_available_master_products_for_merchant(
    db: AsyncSession, merchant_id: UUID, q: str | None = None, limit: int = 100
) -> list[MasterProductOut]:
    """Devuelve solo productos maestros cuyos rubros corresponden a los del comercio."""
    rubro_ids = await _get_merchant_rubro_ids(db, merchant_id)
    if not rubro_ids:
        return []
    await _sync_global_products_to_master_for_rubros(db, rubro_ids)
    rows = await catalog_service.list_master_products(
        db, q=q, rubro_ids=rubro_ids, status_filter=CatalogStatus.ACTIVE, limit=limit
    )
    return [catalog_service.serialize_master_product(r) for r in rows]


async def list_available_master_services_for_merchant(
    db: AsyncSession, merchant_id: UUID, q: str | None = None, limit: int = 100
) -> list[MasterServiceOut]:
    """Devuelve solo servicios maestros cuyos rubros corresponden a los del comercio."""
    rubro_ids = await _get_merchant_rubro_ids(db, merchant_id)
    if not rubro_ids:
        return []
    rows = await catalog_service.list_master_services(
        db, q=q, rubro_ids=rubro_ids, status_filter=CatalogStatus.ACTIVE, limit=limit
    )
    return [catalog_service.serialize_master_service(r) for r in rows]


async def quick_create_and_attach_product(
    db: AsyncSession,
    ctx: MerchantContext,
    req: QuickCreateProductRequest,
) -> MerchantProductOut:
    """Permite al Vendedor o Supervisor crear un artículo nuevo y cargarlo al local en 1 paso."""
    merchant_rubro_ids = await _get_merchant_rubro_ids(db, ctx.merchant.id)
    target_rubro_id = req.rubro_id or (merchant_rubro_ids[0] if merchant_rubro_ids else None)

    master: MasterProduct | None = None
    if req.ean_barcode:
        master = (
            await db.execute(
                select(MasterProduct).where(MasterProduct.ean_barcode == req.ean_barcode.strip())
            )
        ).scalar_one_or_none()

    if master is None:
        master = MasterProduct(
            category_id=req.category_id,
            rubro_id=target_rubro_id,
            name=req.name.strip(),
            brand=req.brand.strip() if req.brand else None,
            ean_barcode=req.ean_barcode.strip() if req.ean_barcode else None,
            unit_measure=req.unit_measure,
            synonyms=[s.strip() for s in req.synonyms if s.strip()],
            status=CatalogStatus.ACTIVE,
            suggested_by_merchant_id=ctx.merchant.id,
        )
        db.add(master)
        await db.flush()

    selected = await bulk_select_products(
        db,
        ctx,
        [
            MerchantProductSelectIn(
                master_product_id=master.id,
                internal_sku=req.internal_sku,
                unit_type=req.unit_type,
                sale_price=req.sale_price,
                cost_price=req.cost_price,
                stock_qty=req.stock_qty,
                min_stock_alert=req.min_stock_alert,
                is_available=True,
            )
        ],
    )
    return selected[0]


async def update_merchant_product(
    db: AsyncSession,
    ctx: MerchantContext,
    merchant_product_id: UUID,
    data: MerchantProductUpdate,
) -> MerchantProductOut:
    mp = (
        await db.execute(
            select(MerchantProduct)
            .options(selectinload(MerchantProduct.master_product))
            .where(
                MerchantProduct.id == merchant_product_id,
                MerchantProduct.merchant_id == ctx.merchant.id,
            )
        )
    ).scalar_one_or_none()
    if mp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto del comercio no encontrado."
        )

    updates = data.model_dump(exclude_unset=True)
    if "sale_price" in updates and updates["sale_price"] != mp.sale_price:
        db.add(
            PriceUpdateLog(
                merchant_id=ctx.merchant.id,
                item_kind=ItemKind.PRODUCT,
                merchant_product_id=mp.id,
                old_price=mp.sale_price,
                new_price=updates["sale_price"],
                reason=PriceUpdateReason.MANUAL,
                updated_by=ctx.user.id,
            )
        )

    for field, value in updates.items():
        setattr(mp, field, value)

    await db.commit()
    await db.refresh(mp)
    return _to_product_out(mp)


async def delete_merchant_product(
    db: AsyncSession, ctx: MerchantContext, merchant_product_id: UUID
) -> None:
    mp = (
        await db.execute(
            select(MerchantProduct).where(
                MerchantProduct.id == merchant_product_id,
                MerchantProduct.merchant_id == ctx.merchant.id,
            )
        )
    ).scalar_one_or_none()
    if mp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto del comercio no encontrado."
        )
    await db.delete(mp)
    await db.commit()


async def list_merchant_services(
    db: AsyncSession, merchant_id: UUID, only_available: bool = False
) -> list[MerchantServiceOut]:
    stmt = (
        select(MerchantService)
        .options(selectinload(MerchantService.master_service))
        .where(MerchantService.merchant_id == merchant_id)
    )
    if only_available:
        stmt = stmt.where(MerchantService.is_available.is_(True))
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_service_out(r) for r in rows]


async def bulk_select_services(
    db: AsyncSession,
    ctx: MerchantContext,
    items: list[MerchantServiceSelectIn],
) -> list[MerchantServiceOut]:
    master_ids = {item.master_service_id for item in items}
    master_rows = (
        (
            await db.execute(
                select(MasterService).where(
                    MasterService.id.in_(master_ids),
                    MasterService.status == CatalogStatus.ACTIVE,
                )
            )
        )
        .scalars()
        .all()
    )
    valid_masters = {m.id: m for m in master_rows}
    missing = master_ids - set(valid_masters.keys())
    if missing:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Servicios maestros inexistentes o inactivos: {[str(x) for x in missing]}",
        )

    existing_rows = (
        (
            await db.execute(
                select(MerchantService).where(
                    MerchantService.merchant_id == ctx.merchant.id,
                    MerchantService.master_service_id.in_(master_ids),
                )
            )
        )
        .scalars()
        .all()
    )
    existing_map = {r.master_service_id: r for r in existing_rows}

    touched_ids: list[UUID] = []
    for item in items:
        if item.master_service_id in existing_map:
            ms = existing_map[item.master_service_id]
            if item.price is not None and item.price != ms.price:
                db.add(
                    PriceUpdateLog(
                        merchant_id=ctx.merchant.id,
                        item_kind=ItemKind.SERVICE,
                        merchant_service_id=ms.id,
                        old_price=ms.price,
                        new_price=item.price,
                        reason=PriceUpdateReason.MANUAL,
                        updated_by=ctx.user.id,
                    )
                )
            ms.price = item.price
            ms.price_type = item.price_type
            ms.currency = item.currency.upper()
            ms.duration_minutes = item.duration_minutes
            ms.offers_home_service = item.offers_home_service
            ms.is_available = item.is_available
            ms.show_price_override = item.show_price_override
            ms.merchant_notes = item.merchant_notes
            touched_ids.append(ms.id)
        else:
            ms = MerchantService(
                merchant_id=ctx.merchant.id,
                master_service_id=item.master_service_id,
                price=item.price,
                price_type=item.price_type,
                currency=item.currency.upper(),
                duration_minutes=item.duration_minutes,
                offers_home_service=item.offers_home_service,
                is_available=item.is_available,
                show_price_override=item.show_price_override,
                merchant_notes=item.merchant_notes,
            )
            db.add(ms)
            await db.flush()
            touched_ids.append(ms.id)

    await db.commit()

    refreshed = (
        (
            await db.execute(
                select(MerchantService)
                .options(selectinload(MerchantService.master_service))
                .where(MerchantService.id.in_(touched_ids))
            )
        )
        .scalars()
        .all()
    )
    return [_to_service_out(r) for r in refreshed]


async def update_merchant_service(
    db: AsyncSession,
    ctx: MerchantContext,
    merchant_service_id: UUID,
    data: MerchantServiceUpdate,
) -> MerchantServiceOut:
    ms = (
        await db.execute(
            select(MerchantService)
            .options(selectinload(MerchantService.master_service))
            .where(
                MerchantService.id == merchant_service_id,
                MerchantService.merchant_id == ctx.merchant.id,
            )
        )
    ).scalar_one_or_none()
    if ms is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Servicio del comercio no encontrado."
        )

    updates = data.model_dump(exclude_unset=True)
    if "price" in updates and updates["price"] != ms.price:
        db.add(
            PriceUpdateLog(
                merchant_id=ctx.merchant.id,
                item_kind=ItemKind.SERVICE,
                merchant_service_id=ms.id,
                old_price=ms.price,
                new_price=updates["price"],
                reason=PriceUpdateReason.MANUAL,
                updated_by=ctx.user.id,
            )
        )

    for field, value in updates.items():
        setattr(ms, field, value)

    await db.commit()
    await db.refresh(ms)
    return _to_service_out(ms)


async def delete_merchant_service(
    db: AsyncSession, ctx: MerchantContext, merchant_service_id: UUID
) -> None:
    ms = (
        await db.execute(
            select(MerchantService).where(
                MerchantService.id == merchant_service_id,
                MerchantService.merchant_id == ctx.merchant.id,
            )
        )
    ).scalar_one_or_none()
    if ms is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Servicio del comercio no encontrado."
        )
    await db.delete(ms)
    await db.commit()


# --- Etapa 2: Kardex de Stock y Actualización Masiva de Precios ---
async def adjust_stock(
    db: AsyncSession,
    ctx: MerchantContext,
    req: StockAdjustmentRequest,
) -> StockMovementOut:
    stmt = (
        select(MerchantProduct)
        .where(
            MerchantProduct.id == req.merchant_product_id,
            MerchantProduct.merchant_id == ctx.merchant.id,
        )
        .with_for_update()
    )
    mp = (await db.execute(stmt)).scalar_one_or_none()
    if mp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto del comercio no encontrado."
        )
    if not mp.track_stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Este producto tiene track_stock desactivado.",
        )

    delta = -req.qty if req.movement_type == StockMovementType.ADJUSTMENT_OUT else req.qty
    new_balance = mp.stock_qty + delta
    if new_balance < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Stock insuficiente. Disponible: {mp.stock_qty}, solicitado: {req.qty}.",
        )

    mp.stock_qty = new_balance
    movement = StockMovement(
        merchant_id=ctx.merchant.id,
        merchant_product_id=mp.id,
        movement_type=req.movement_type,
        qty_delta=delta,
        balance_after=new_balance,
        reference_type=StockReferenceType.MANUAL,
        notes=req.notes,
        created_by=ctx.user.id,
    )
    db.add(movement)
    await db.commit()
    await db.refresh(movement)
    return StockMovementOut.model_validate(movement)


async def list_stock_movements(
    db: AsyncSession,
    merchant_id: UUID,
    merchant_product_id: UUID | None = None,
    limit: int = 100,
) -> list[StockMovementOut]:
    stmt = select(StockMovement).where(StockMovement.merchant_id == merchant_id)
    if merchant_product_id is not None:
        stmt = stmt.where(StockMovement.merchant_product_id == merchant_product_id)
    stmt = stmt.order_by(StockMovement.created_at.desc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [StockMovementOut.model_validate(r) for r in rows]


async def list_low_stock_alerts(db: AsyncSession, merchant_id: UUID) -> list[MerchantProductOut]:
    stmt = (
        select(MerchantProduct)
        .options(selectinload(MerchantProduct.master_product))
        .where(
            MerchantProduct.merchant_id == merchant_id,
            MerchantProduct.track_stock.is_(True),
            MerchantProduct.is_available.is_(True),
            MerchantProduct.stock_qty <= MerchantProduct.min_stock_alert,
        )
    )
    rows = (await db.execute(stmt)).scalars().all()
    return [_to_product_out(r) for r in rows]


def _apply_price_delta(
    old_price: Decimal,
    percent_delta: Decimal | None,
    fixed_delta: Decimal | None,
    round_to: int | None,
) -> Decimal:
    if percent_delta is not None:
        new_price = old_price * (Decimal("1") + percent_delta / Decimal("100"))
    else:
        new_price = old_price + (fixed_delta or Decimal("0"))

    if new_price < Decimal("0"):
        new_price = Decimal("0.00")

    if round_to:
        step = Decimal(round_to)
        new_price = (new_price / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step

    return new_price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def bulk_update_prices(
    db: AsyncSession,
    ctx: MerchantContext,
    req: BulkPriceUpdateRequest,
) -> BulkPriceUpdateResponse:
    updated_products = 0
    updated_services = 0

    if req.target in ("PRODUCT", "ALL"):
        stmt = (
            select(MerchantProduct)
            .join(MasterProduct, MasterProduct.id == MerchantProduct.master_product_id)
            .where(
                MerchantProduct.merchant_id == ctx.merchant.id,
                MerchantProduct.sale_price.is_not(None),
            )
        )
        if req.category_id is not None:
            stmt = stmt.where(MasterProduct.category_id == req.category_id)
        if req.item_ids:
            stmt = stmt.where(MerchantProduct.id.in_(req.item_ids))

        prods = (await db.execute(stmt)).scalars().all()
        for mp in prods:
            old_p = mp.sale_price
            assert old_p is not None
            new_p = _apply_price_delta(old_p, req.percent_delta, req.fixed_delta, req.round_to)
            if new_p != old_p:
                mp.sale_price = new_p
                db.add(
                    PriceUpdateLog(
                        merchant_id=ctx.merchant.id,
                        item_kind=ItemKind.PRODUCT,
                        merchant_product_id=mp.id,
                        old_price=old_p,
                        new_price=new_p,
                        reason=req.reason,
                        updated_by=ctx.user.id,
                    )
                )
                updated_products += 1

    if req.target in ("SERVICE", "ALL"):
        stmt_s = (
            select(MerchantService)
            .join(MasterService, MasterService.id == MerchantService.master_service_id)
            .where(
                MerchantService.merchant_id == ctx.merchant.id,
                MerchantService.price.is_not(None),
            )
        )
        if req.category_id is not None:
            stmt_s = stmt_s.where(MasterService.category_id == req.category_id)
        if req.item_ids:
            stmt_s = stmt_s.where(MerchantService.id.in_(req.item_ids))

        svcs = (await db.execute(stmt_s)).scalars().all()
        for ms in svcs:
            old_p = ms.price
            assert old_p is not None
            new_p = _apply_price_delta(old_p, req.percent_delta, req.fixed_delta, req.round_to)
            if new_p != old_p:
                ms.price = new_p
                db.add(
                    PriceUpdateLog(
                        merchant_id=ctx.merchant.id,
                        item_kind=ItemKind.SERVICE,
                        merchant_service_id=ms.id,
                        old_price=old_p,
                        new_price=new_p,
                        reason=req.reason,
                        updated_by=ctx.user.id,
                    )
                )
                updated_services += 1

    await db.commit()
    return BulkPriceUpdateResponse(
        updated_products=updated_products,
        updated_services=updated_services,
        total_updated=updated_products + updated_services,
    )
