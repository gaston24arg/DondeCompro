"""Servicio de remarcación masiva de precios por porcentaje (Preview, Commit, History, Revert).

Todas las operaciones monetarias se realizan con `Decimal` y `ROUND_HALF_UP` (nunca `float`).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import MerchantContext
from app.modules.auth.models import User
from app.modules.catalog.global_models import CatalogRubro, GlobalCatalogProduct
from app.modules.catalog.models import MasterProduct, Rubro
from app.modules.inventory.models import MerchantProduct, PriceUpdateLog
from app.modules.inventory.price_adjustment_models import (
    PriceAdjustmentBatch,
    PriceAdjustmentItem,
)
from app.modules.inventory.price_adjustment_schemas import (
    ApplyToTarget,
    BulkPriceCommitResponse,
    BulkPriceHistoryItemOut,
    BulkPriceHistoryResponse,
    BulkPricePreviewItemOut,
    BulkPricePreviewRequest,
    BulkPricePreviewResponse,
    BulkPriceRevertResponse,
    RoundingMode,
)
from app.shared.enums import ItemKind, PriceUpdateReason

_TWO_DEC = Decimal("0.01")
_HUNDRED = Decimal("100")


def apply_rounding(amount: Decimal, rounding_mode: RoundingMode) -> Decimal:
    """Redondea un precio en Decimal con ROUND_HALF_UP al múltiplo elegido."""
    if amount < Decimal("0"):
        amount = Decimal("0")
    if rounding_mode == "none":
        return amount.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)

    step_map: dict[RoundingMode, Decimal] = {
        "none": Decimal("0.01"),
        "round_10": Decimal("10"),
        "round_50": Decimal("50"),
        "round_100": Decimal("100"),
    }
    step = step_map[rounding_mode]
    rounded = (amount / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
    return rounded.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


def calculate_adjusted_prices(
    *,
    previous_cost: Decimal | None,
    previous_sale: Decimal | None,
    percentage: Decimal,
    apply_to: ApplyToTarget,
    target_margin_percent: Decimal | None = None,
    rounding_mode: RoundingMode = "none",
) -> tuple[Decimal | None, Decimal | None, bool]:
    """Calcula `(new_cost, new_sale, was_calculated)` usando Decimal y ROUND_HALF_UP.

    Retorna `was_calculated = False` si el producto no posee el precio base necesario.
    """
    factor = Decimal("1") + (percentage / _HUNDRED)

    if apply_to == "sale_price":
        if previous_sale is None or previous_sale <= Decimal("0"):
            return previous_cost, previous_sale, False
        raw_sale = previous_sale * factor
        new_sale = apply_rounding(raw_sale, rounding_mode)
        return previous_cost, new_sale, True

    # apply_to == "cost_price"
    if previous_cost is None or previous_cost <= Decimal("0"):
        return previous_cost, previous_sale, False

    new_cost = (previous_cost * factor).quantize(_TWO_DEC, rounding=ROUND_HALF_UP)
    if new_cost < Decimal("0"):
        new_cost = Decimal("0.00")

    new_sale: Decimal | None
    if target_margin_percent is not None:
        margin_factor = Decimal("1") + (target_margin_percent / _HUNDRED)
        new_sale = apply_rounding(new_cost * margin_factor, rounding_mode)
    elif previous_sale is not None and previous_sale > Decimal("0"):
        # Mantener exactamente el margen actual del artículo
        current_ratio = previous_sale / previous_cost
        new_sale = apply_rounding(new_cost * current_ratio, rounding_mode)
    else:
        new_sale = previous_sale

    return new_cost, new_sale, True


def compute_sale_diff(
    previous_sale: Decimal | None, new_sale: Decimal | None
) -> tuple[Decimal | None, Decimal | None]:
    """Retorna `(diferencia_en_pesos, porcentaje_real_tras_redondeo)` en Decimal."""
    if previous_sale is None or new_sale is None:
        return None, None
    diff_amount = (new_sale - previous_sale).quantize(_TWO_DEC, rounding=ROUND_HALF_UP)
    if previous_sale <= Decimal("0"):
        return diff_amount, None
    diff_pct = ((diff_amount / previous_sale) * _HUNDRED).quantize(_TWO_DEC, rounding=ROUND_HALF_UP)
    return diff_amount, diff_pct


async def _resolve_rubro_filter_ids(
    db: AsyncSession, rubro_id: UUID
) -> tuple[list[UUID], list[UUID]]:
    """Resuelve equivalencias entre `catalog_rubros.id` y `rubros.id` por slug."""
    cat_ids: set[UUID] = set()
    leg_ids: set[UUID] = set()
    slugs: set[str] = set()

    cr = (
        await db.execute(select(CatalogRubro).where(CatalogRubro.id == rubro_id))
    ).scalar_one_or_none()
    if cr is not None:
        cat_ids.add(cr.id)
        slugs.add(cr.slug)

    lr = (await db.execute(select(Rubro).where(Rubro.id == rubro_id))).scalar_one_or_none()
    if lr is not None:
        leg_ids.add(lr.id)
        slugs.add(lr.slug)

    if slugs:
        for cid in (
            await db.execute(select(CatalogRubro.id).where(CatalogRubro.slug.in_(slugs)))
        ).scalars():
            cat_ids.add(cid)
        for lid in (await db.execute(select(Rubro.id).where(Rubro.slug.in_(slugs)))).scalars():
            leg_ids.add(lid)

    return list(cat_ids), list(leg_ids)


async def create_bulk_price_preview(
    db: AsyncSession,
    ctx: MerchantContext,
    payload: BulkPricePreviewRequest,
) -> BulkPricePreviewResponse:
    """Calcula y persiste un borrador PREVIEW (TTL 24 hs) sin modificar precios reales."""
    stmt = (
        select(MerchantProduct, MasterProduct, GlobalCatalogProduct)
        .join(MasterProduct, MasterProduct.id == MerchantProduct.master_product_id)
        .outerjoin(
            GlobalCatalogProduct,
            GlobalCatalogProduct.barcode == MasterProduct.ean_barcode,
        )
        .where(MerchantProduct.merchant_id == ctx.merchant.id)
    )

    if payload.only_active:
        stmt = stmt.where(MerchantProduct.is_available.is_(True))

    if payload.excluded_product_ids:
        stmt = stmt.where(MerchantProduct.id.not_in(payload.excluded_product_ids))

    if payload.rubro_id is not None:
        cat_rubro_ids, legacy_rubro_ids = await _resolve_rubro_filter_ids(db, payload.rubro_id)
        rubro_conds = []
        if cat_rubro_ids:
            rubro_conds.append(GlobalCatalogProduct.rubro_id.in_(cat_rubro_ids))
        if legacy_rubro_ids:
            rubro_conds.append(MasterProduct.rubro_id.in_(legacy_rubro_ids))
        if not rubro_conds:
            # ID inexistente -> ningún artículo coincide
            stmt = stmt.where(MerchantProduct.id.is_(None))
        else:
            stmt = stmt.where(or_(*rubro_conds))

    if payload.category_id is not None:
        stmt = stmt.where(
            or_(
                GlobalCatalogProduct.category_id == payload.category_id,
                MasterProduct.category_id == payload.category_id,
            )
        )

    if payload.subcategory_id is not None:
        stmt = stmt.where(GlobalCatalogProduct.subcategory_id == payload.subcategory_id)

    if payload.brand and payload.brand.strip():
        brand_clean = payload.brand.strip()
        eff_brand = func.coalesce(GlobalCatalogProduct.brand, MasterProduct.brand)
        stmt = stmt.where(
            func.unaccent(func.lower(eff_brand)) == func.unaccent(func.lower(brand_clean))
        )

    stmt = stmt.order_by(MasterProduct.name.asc())
    rows = (await db.execute(stmt)).all()

    preview_items: list[BulkPricePreviewItemOut] = []
    batch_items: list[PriceAdjustmentItem] = []
    skipped_without_base = 0

    for mp, master, gp in rows:
        new_cost, new_sale, ok = calculate_adjusted_prices(
            previous_cost=mp.cost_price,
            previous_sale=mp.sale_price,
            percentage=payload.percentage,
            apply_to=payload.apply_to,
            target_margin_percent=payload.target_margin_percent,
            rounding_mode=payload.rounding_mode,
        )
        if not ok:
            skipped_without_base += 1
            continue

        brand_name = (gp.brand if gp and gp.brand else master.brand) or None
        diff_amt, diff_pct = compute_sale_diff(mp.sale_price, new_sale)

        batch_items.append(
            PriceAdjustmentItem(
                product_id=mp.id,
                product_name_snapshot=master.name[:255],
                brand_snapshot=brand_name[:120] if brand_name else None,
                previous_cost_price=mp.cost_price,
                new_cost_price=new_cost,
                previous_sale_price=mp.sale_price,
                new_sale_price=new_sale,
            )
        )
        preview_items.append(
            BulkPricePreviewItemOut(
                product_id=mp.id,
                barcode=master.ean_barcode or mp.internal_sku,
                product_name=master.name,
                brand=brand_name,
                previous_cost_price=mp.cost_price,
                new_cost_price=new_cost,
                previous_sale_price=mp.sale_price,
                new_sale_price=new_sale,
                sale_diff_amount=diff_amt,
                sale_diff_percent=diff_pct,
            )
        )

    filters_json: dict[str, Any] = {
        "rubro_id": str(payload.rubro_id) if payload.rubro_id else None,
        "category_id": str(payload.category_id) if payload.category_id else None,
        "subcategory_id": str(payload.subcategory_id) if payload.subcategory_id else None,
        "brand": payload.brand.strip() if payload.brand else None,
        "only_active": payload.only_active,
        "excluded_product_ids": [str(x) for x in payload.excluded_product_ids],
    }

    expires_at = datetime.now(UTC) + timedelta(hours=24)
    batch = PriceAdjustmentBatch(
        tenant_id=ctx.merchant.id,
        user_id=ctx.user.id,
        status="PREVIEW",
        filters_json=filters_json,
        percentage=payload.percentage.quantize(_TWO_DEC, rounding=ROUND_HALF_UP),
        apply_to=payload.apply_to,
        target_margin_percent=(
            payload.target_margin_percent.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)
            if payload.target_margin_percent is not None
            else None
        ),
        rounding_mode=payload.rounding_mode,
        affected_count=len(batch_items),
        expires_at=expires_at,
        items=batch_items,
    )
    db.add(batch)
    await db.commit()
    await db.refresh(batch)

    return BulkPricePreviewResponse(
        batch_id=batch.id,
        status=batch.status,
        percentage=batch.percentage,
        apply_to=payload.apply_to,
        target_margin_percent=batch.target_margin_percent,
        rounding_mode=payload.rounding_mode,
        affected_count=batch.affected_count,
        skipped_without_base_price=skipped_without_base,
        expires_at=batch.expires_at,
        filters=filters_json,
        items=preview_items,
    )


async def commit_bulk_price_batch(
    db: AsyncSession,
    ctx: MerchantContext,
    batch_id: UUID,
    excluded_product_ids: list[UUID] | None = None,
) -> BulkPriceCommitResponse:
    """Confirma el lote en una transacción atómica bloqueando los artículos con FOR UPDATE."""
    batch = (
        await db.execute(
            select(PriceAdjustmentBatch)
            .options(selectinload(PriceAdjustmentBatch.items))
            .where(
                PriceAdjustmentBatch.id == batch_id,
                PriceAdjustmentBatch.tenant_id == ctx.merchant.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lote de remarcación no encontrado."
        )
    if batch.status != "PREVIEW":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El lote no puede confirmarse (estado actual: {batch.status}).",
        )

    now = datetime.now(UTC)
    if batch.expires_at < now:
        batch.status = "EXPIRED"
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=(
                "El borrador de remarcación expiró (más de 24 hs). "
                "Generá una nueva vista previa."
            ),
        )

    excluded_set = set(excluded_product_ids or [])
    if excluded_set:
        # Eliminar del batch los artículos destildados antes de confirmar
        to_remove = [it for it in batch.items if it.product_id in excluded_set]
        for rem in to_remove:
            await db.delete(rem)
        active_items = [it for it in batch.items if it.product_id not in excluded_set]
    else:
        active_items = list(batch.items)

    product_ids = [it.product_id for it in active_items]
    products_map: dict[UUID, MerchantProduct] = {}
    if product_ids:
        locked_prods = (
            await db.execute(
                select(MerchantProduct)
                .where(
                    MerchantProduct.merchant_id == ctx.merchant.id,
                    MerchantProduct.id.in_(product_ids),
                )
                .with_for_update()
            )
        ).scalars().all()
        products_map = {p.id: p for p in locked_prods}

    applied = 0
    logs_created = 0
    note = f"bulk_percentage_adjustment:{batch.id} ({batch.percentage}% sobre {batch.apply_to})"

    for it in active_items:
        mp = products_map.get(it.product_id)
        if mp is None:
            continue

        old_sale = mp.sale_price
        if it.new_cost_price is not None:
            mp.cost_price = it.new_cost_price
        if it.new_sale_price is not None:
            mp.sale_price = it.new_sale_price

        if mp.sale_price != old_sale or it.new_cost_price != it.previous_cost_price:
            db.add(
                PriceUpdateLog(
                    merchant_id=ctx.merchant.id,
                    item_kind=ItemKind.PRODUCT,
                    merchant_product_id=mp.id,
                    old_price=old_sale,
                    new_price=mp.sale_price,
                    reason=PriceUpdateReason.BULK_PERCENT,
                    reference_id=batch.id,
                    notes=note,
                    updated_by=ctx.user.id,
                )
            )
            logs_created += 1
        applied += 1

    batch.status = "COMMITTED"
    batch.affected_count = applied
    batch.committed_at = now
    await db.commit()

    return BulkPriceCommitResponse(
        batch_id=batch.id,
        status=batch.status,
        affected_count=applied,
        price_logs_created=logs_created,
        committed_at=now,
    )


async def list_bulk_price_history(
    db: AsyncSession,
    merchant_id: UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> BulkPriceHistoryResponse:
    """Devuelve historial paginado de lotes COMMITTED y REVERTED del comercio."""
    base_filter = (
        PriceAdjustmentBatch.tenant_id == merchant_id,
        PriceAdjustmentBatch.status.in_(["COMMITTED", "REVERTED"]),
    )
    total = int(
        (await db.execute(select(func.count(PriceAdjustmentBatch.id)).where(*base_filter)))
        .scalar_one()
        or 0
    )
    rows = (
        await db.execute(
            select(PriceAdjustmentBatch, User.full_name)
            .outerjoin(User, User.id == PriceAdjustmentBatch.user_id)
            .where(*base_filter)
            .order_by(PriceAdjustmentBatch.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()

    return BulkPriceHistoryResponse(
        total=total,
        limit=limit,
        offset=offset,
        items=[
            BulkPriceHistoryItemOut(
                batch_id=b.id,
                status=b.status,
                user_name=user_name,
                percentage=b.percentage,
                apply_to=b.apply_to,
                target_margin_percent=b.target_margin_percent,
                rounding_mode=b.rounding_mode,
                affected_count=b.affected_count,
                filters=b.filters_json or {},
                created_at=b.created_at,
                committed_at=b.committed_at,
                reverted_at=b.reverted_at,
            )
            for b, user_name in rows
        ],
    )


async def revert_bulk_price_batch(
    db: AsyncSession,
    ctx: MerchantContext,
    batch_id: UUID,
) -> BulkPriceRevertResponse:
    """Revierte atómicamente los precios del batch COMMITTED a sus valores anteriores."""
    batch = (
        await db.execute(
            select(PriceAdjustmentBatch)
            .options(selectinload(PriceAdjustmentBatch.items))
            .where(
                PriceAdjustmentBatch.id == batch_id,
                PriceAdjustmentBatch.tenant_id == ctx.merchant.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lote de remarcación no encontrado."
        )
    if batch.status != "COMMITTED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Solo se pueden revertir lotes COMMITTED (estado actual: {batch.status}).",
        )

    product_ids = [it.product_id for it in batch.items]
    products_map: dict[UUID, MerchantProduct] = {}
    if product_ids:
        locked_prods = (
            await db.execute(
                select(MerchantProduct)
                .where(
                    MerchantProduct.merchant_id == ctx.merchant.id,
                    MerchantProduct.id.in_(product_ids),
                )
                .with_for_update()
            )
        ).scalars().all()
        products_map = {p.id: p for p in locked_prods}

    now = datetime.now(UTC)
    reverted = 0
    logs_created = 0
    note = f"bulk_percentage_revert:{batch.id}"

    for it in batch.items:
        mp = products_map.get(it.product_id)
        if mp is None:
            continue

        current_sale = mp.sale_price
        mp.cost_price = it.previous_cost_price
        mp.sale_price = it.previous_sale_price

        db.add(
            PriceUpdateLog(
                merchant_id=ctx.merchant.id,
                item_kind=ItemKind.PRODUCT,
                merchant_product_id=mp.id,
                old_price=current_sale,
                new_price=it.previous_sale_price,
                reason=PriceUpdateReason.BULK_PERCENT,
                reference_id=batch.id,
                notes=note,
                updated_by=ctx.user.id,
            )
        )
        logs_created += 1
        reverted += 1

    batch.status = "REVERTED"
    batch.reverted_at = now
    await db.commit()

    return BulkPriceRevertResponse(
        batch_id=batch.id,
        status=batch.status,
        reverted_count=reverted,
        price_logs_created=logs_created,
        reverted_at=now,
    )
