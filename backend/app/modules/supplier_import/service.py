"""Servicio transaccional de importación masiva de listas de proveedores (Preview + Commit)."""

from __future__ import annotations

import asyncio
import csv
import io
import re
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import MerchantContext
from app.modules.auth.models import User
from app.modules.catalog.barcode_utils import validate_barcode
from app.modules.catalog.global_models import GlobalCatalogProduct
from app.modules.catalog.models import Category, MasterProduct
from app.modules.inventory.models import MerchantProduct, PriceUpdateLog, StockMovement
from app.modules.merchants.models import MerchantRubro
from app.modules.subscriptions.models import MerchantSubscription, SubscriptionPlan
from app.modules.supplier_import.models import CatalogImportBatch
from app.modules.supplier_import.parser import parse_supplier_file_sync
from app.modules.supplier_import.pricing import (
    calc_variation_percent,
    compute_final_prices,
    parse_argentine_decimal,
    quantize_qty,
)
from app.modules.supplier_import.schemas import (
    ImportCommitRequest,
    ImportCommitResponse,
    ImportHistoryItemOut,
    ImportOptionsSchema,
    ImportPreviewResponse,
    ImportPreviewRowOut,
    ImportSummaryOut,
    ImportTaxonomyRef,
    RowMatchStatus,
)
from app.shared.enums import (
    CatalogStatus,
    CategoryScope,
    ItemKind,
    OperatingMode,
    PriceUpdateReason,
    StockMovementType,
    StockReferenceType,
    SubscriptionStatus,
)
from app.shared.utils import normalize_unit_type

_PRESERVE_UPPER = {"LED", "USB", "A4", "A3", "A5", "S.A.", "PVC", "HD", "UHT", "PET", "TACC"}
_LOWER_WORDS = {
    "de", "del", "la", "las", "el", "los", "y", "e", "o", "con", "sin", "en", "para", "x"
}


def _clean_title(raw: str | None) -> str | None:
    if not raw:
        return None
    txt = re.sub(r"\s+", " ", raw.strip()).upper()
    return txt[:200] if txt else None


def _extract_str(row: dict[str, Any], col: str | None) -> str | None:
    if not col:
        return None
    val = row.get(col)
    if val is None:
        return None
    s = str(val).strip()
    return s if s else None


async def create_import_preview(
    db: AsyncSession,
    ctx: MerchantContext,
    *,
    filename: str,
    content: bytes,
    explicit_mapping: dict[str, str] | None,
    options: ImportOptionsSchema,
) -> ImportPreviewResponse:
    """Etapa A: parsea el archivo sin bloquear el event loop, cruza en 3 vías y persiste preview."""
    try:
        parsed = await asyncio.to_thread(
            parse_supplier_file_sync, filename, content, explicit_mapping
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from None
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"No se pudo leer el archivo ({filename}): {exc}",
        ) from None

    if not parsed.rows:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El archivo no contiene filas de datos válidas.",
        )

    m = parsed.column_mapping
    bc_col = m.get("barcode")
    sku_col = m.get("internal_sku")
    name_col = m.get("name")
    brand_col = m.get("brand")
    pres_col = m.get("presentation")
    unit_col = m.get("unit_type")
    cost_col = m.get("cost_price")
    sale_col = m.get("sale_price")
    stock_col = m.get("stock_delta")

    # Pre-extraer todos los códigos para consultas en bloque (evita N+1)
    valid_barcodes: set[str] = set()
    all_raw_barcodes: set[str] = set()
    skus: set[str] = set()
    row_bc_checks = []
    for raw_row in parsed.rows:
        raw_bc = _extract_str(raw_row, bc_col) or ""
        check = validate_barcode(raw_bc) if raw_bc else None
        row_bc_checks.append(check)
        if check and check.normalized:
            all_raw_barcodes.add(check.normalized)
            if check.is_valid:
                valid_barcodes.add(check.normalized)
        sku = _extract_str(raw_row, sku_col)
        if sku:
            skus.add(sku)

    # 1) Inventario del comercio (por ean_barcode o internal_sku, incluso códigos legacy locales)
    tenant_by_bc: dict[str, MerchantProduct] = {}
    tenant_by_sku: dict[str, MerchantProduct] = {}
    if all_raw_barcodes or skus:
        conds = []
        if all_raw_barcodes:
            conds.append(MasterProduct.ean_barcode.in_(all_raw_barcodes))
        if skus:
            conds.append(MerchantProduct.internal_sku.in_(skus))
        t_stmt = (
            select(MerchantProduct)
            .join(MasterProduct, MasterProduct.id == MerchantProduct.master_product_id)
            .options(selectinload(MerchantProduct.master_product))
            .where(MerchantProduct.merchant_id == ctx.merchant.id, or_(*conds))
        )
        for mp in (await db.execute(t_stmt)).scalars().all():
            if mp.master_product and mp.master_product.ean_barcode:
                tenant_by_bc[mp.master_product.ean_barcode] = mp
            if mp.internal_sku:
                tenant_by_sku[mp.internal_sku] = mp

    # 2) Catálogo Maestro Global (por barcode)
    global_by_bc: dict[str, GlobalCatalogProduct] = {}
    if valid_barcodes:
        g_stmt = (
            select(GlobalCatalogProduct)
            .options(
                selectinload(GlobalCatalogProduct.rubro),
                selectinload(GlobalCatalogProduct.category),
                selectinload(GlobalCatalogProduct.subcategory),
            )
            .where(GlobalCatalogProduct.barcode.in_(valid_barcodes))
        )
        for gp in (await db.execute(g_stmt)).scalars().all():
            global_by_bc[gp.barcode] = gp

    # 3) Clasificación de 3 vías por fila
    preview_rows: list[ImportPreviewRowOut] = []
    counts = {
        "match_tenant": 0,
        "match_global": 0,
        "new_uncataloged": 0,
        "no_barcode_or_invalid": 0,
        "errors": 0,
    }

    for idx, (raw_row, check) in enumerate(zip(parsed.rows, row_bc_checks, strict=True), start=1):
        raw_name = _extract_str(raw_row, name_col)
        raw_brand = _extract_str(raw_row, brand_col)
        raw_pres = _extract_str(raw_row, pres_col)
        raw_unit = _extract_str(raw_row, unit_col)
        raw_sku = _extract_str(raw_row, sku_col)

        try:
            resolved_unit = normalize_unit_type(raw_unit) if raw_unit else "UNIDAD"
        except ValueError:
            resolved_unit = "UNIDAD"

        raw_cost = parse_argentine_decimal(raw_row.get(cost_col)) if cost_col else None
        raw_sale = parse_argentine_decimal(raw_row.get(sale_col)) if sale_col else None
        raw_stock = parse_argentine_decimal(raw_row.get(stock_col)) if stock_col else None

        final_cost, final_sale = compute_final_prices(
            raw_cost=raw_cost,
            raw_sale=raw_sale,
            cost_includes_iva=options.cost_includes_iva,
            iva_rate=options.iva_rate,
            default_margin_percent=options.default_margin_percent,
            rounding_mode=options.rounding_mode,
        )

        bc_norm = check.normalized if check else None
        bc_valid = bool(check and check.is_valid)

        existing_mp = (
            tenant_by_bc.get(bc_norm) if bc_norm else None
        ) or (tenant_by_sku.get(raw_sku) if raw_sku else None)

        warning: str | None = None
        row_status: RowMatchStatus
        resolved_name = _clean_title(raw_name)
        brand = _clean_title(raw_brand)
        presentation = raw_pres
        image_url: str | None = None
        taxonomy: ImportTaxonomyRef | None = None
        mp_id: UUID | None = None
        gp_id: UUID | None = None
        prev_cost: Decimal | None = None
        prev_sale: Decimal | None = None
        prev_stock: Decimal | None = None

        if existing_mp is not None:
            row_status = "MATCH_TENANT"
            counts["match_tenant"] += 1
            mp_id = existing_mp.id
            resolved_name = existing_mp.master_product.name
            brand = existing_mp.master_product.brand or brand
            prev_cost = existing_mp.cost_price
            prev_sale = existing_mp.sale_price
            prev_stock = existing_mp.stock_qty
        elif bc_valid and bc_norm and bc_norm in global_by_bc:
            gp = global_by_bc[bc_norm]
            row_status = "MATCH_GLOBAL"
            counts["match_global"] += 1
            gp_id = gp.id
            resolved_name = gp.canonical_name
            brand = gp.brand or brand
            presentation = gp.presentation or presentation
            if not raw_unit and gp.unit_type:
                resolved_unit = gp.unit_type
            image_url = gp.image_url
            if gp.rubro or gp.category or gp.subcategory:
                taxonomy = ImportTaxonomyRef(
                    rubro_name=gp.rubro.name if gp.rubro else None,
                    category_name=gp.category.name if gp.category else None,
                    subcategory_name=gp.subcategory.name if gp.subcategory else None,
                )
        elif bc_valid and bc_norm:
            row_status = "NEW_UNCATALOGED"
            counts["new_uncataloged"] += 1
            if not resolved_name:
                warning = "Falta descripción del producto para darlo de alta."
                counts["errors"] += 1
        else:
            row_status = "NO_BARCODE_OR_INVALID"
            counts["no_barcode_or_invalid"] += 1
            warning = (
                check.reason
                if check and check.reason
                else "Sin código de barras válido (se puede omitir o importar con SKU interno)."
            )

        # Stock proyectado según stock_mode
        stock_delta: Decimal | None = quantize_qty(raw_stock) if raw_stock is not None else None
        new_stock: Decimal | None = prev_stock
        if options.stock_mode == "add" and stock_delta is not None:
            new_stock = quantize_qty((prev_stock or Decimal("0")) + stock_delta)
        elif options.stock_mode == "replace" and stock_delta is not None:
            new_stock = quantize_qty(max(Decimal("0"), stock_delta))

        variation = calc_variation_percent(prev_sale, final_sale)

        preview_rows.append(
            ImportPreviewRowOut(
                row_id=idx,
                status=row_status,
                barcode=bc_norm,
                barcode_valid=bc_valid,
                internal_sku=raw_sku,
                supplier_raw_name=raw_name,
                resolved_name=resolved_name,
                brand=brand,
                presentation=presentation,
                unit_type=resolved_unit,
                image_url=image_url,
                taxonomy=taxonomy,
                merchant_product_id=mp_id,
                global_product_id=gp_id,
                previous_cost_price=prev_cost,
                new_cost_price=final_cost,
                previous_sale_price=prev_sale,
                new_sale_price=final_sale,
                price_variation_percent=variation,
                previous_stock_qty=prev_stock,
                stock_delta=stock_delta,
                new_stock_qty=new_stock,
                warning=warning,
            )
        )

    summary = ImportSummaryOut(
        total_rows=len(preview_rows),
        match_tenant=counts["match_tenant"],
        match_global=counts["match_global"],
        new_uncataloged=counts["new_uncataloged"],
        no_barcode_or_invalid=counts["no_barcode_or_invalid"],
        errors=counts["errors"],
    )

    expires_at = datetime.now(UTC) + timedelta(hours=24)
    batch = CatalogImportBatch(
        merchant_id=ctx.merchant.id,
        created_by=ctx.user.id,
        filename=filename[:255],
        file_format=parsed.file_format,
        status="PENDING",
        detected_headers=parsed.headers,
        column_mapping=parsed.column_mapping,
        options=options.model_dump(mode="json"),
        summary=summary.model_dump(mode="json"),
        rows_payload=[r.model_dump(mode="json") for r in preview_rows],
        expires_at=expires_at,
    )
    db.add(batch)
    await db.commit()
    await db.refresh(batch)

    sample_raw = [
        {k: ("" if v is None else str(v)) for k, v in raw.items()}
        for raw in parsed.rows[:3]
    ]

    return ImportPreviewResponse(
        batch_id=batch.id,
        status=batch.status,
        filename=batch.filename,
        file_format=batch.file_format,
        expires_at=batch.expires_at,
        detected_headers=batch.detected_headers,
        column_mapping=batch.column_mapping,
        sample_raw_rows=sample_raw,
        options=options,
        summary=summary,
        rows=preview_rows,
    )


async def _get_default_product_category_and_rubro(
    db: AsyncSession, merchant_id: UUID
) -> tuple[UUID, UUID | None]:
    cat_id = (
        await db.execute(
            select(Category.id)
            .where(Category.scope.in_([CategoryScope.PRODUCT, CategoryScope.BOTH]))
            .limit(1)
        )
    ).scalar_one_or_none()
    if cat_id is None:
        cat_id = (await db.execute(select(Category.id).limit(1))).scalar_one_or_none()
    if cat_id is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No existe ninguna categoría base de productos en el sistema.",
        )
    rubro_id = (
        await db.execute(
            select(MerchantRubro.rubro_id)
            .where(MerchantRubro.merchant_id == merchant_id)
            .limit(1)
        )
    ).scalar_one_or_none()
    return cat_id, rubro_id


async def _check_plan_product_limit(
    db: AsyncSession, merchant_id: UUID, to_create_count: int
) -> None:
    if to_create_count <= 0:
        return
    sub_row = (
        await db.execute(
            select(SubscriptionPlan.features)
            .join(MerchantSubscription, MerchantSubscription.plan_id == SubscriptionPlan.id)
            .where(
                MerchantSubscription.merchant_id == merchant_id,
                MerchantSubscription.status.in_(
                    [SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIAL]
                ),
            )
            .order_by(MerchantSubscription.created_at.desc())
            .limit(1)
        )
    ).first()
    if sub_row is None or not isinstance(sub_row[0], dict):
        return
    raw_limit = sub_row[0].get("max_products")
    if raw_limit is None:
        return
    max_products = int(raw_limit)
    current_count = int(
        (
            await db.execute(
                select(func.count(MerchantProduct.id)).where(
                    MerchantProduct.merchant_id == merchant_id
                )
            )
        ).scalar_one()
        or 0
    )
    if current_count + to_create_count > max_products:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"El lote supera el límite de {max_products} productos de tu plan "
                f"(actuales: {current_count}, nuevos: {to_create_count})."
            ),
        )


async def commit_import_batch(
    db: AsyncSession,
    ctx: MerchantContext,
    batch_id: UUID,
    payload: ImportCommitRequest,
) -> ImportCommitResponse:
    """Etapa B: aplica en una transacción atómica precios, altas, stock y Kardex."""
    batch = (
        await db.execute(
            select(CatalogImportBatch).where(
                CatalogImportBatch.id == batch_id,
                CatalogImportBatch.merchant_id == ctx.merchant.id,
            )
        )
    ).scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lote de importación no encontrado."
        )
    if batch.status != "PENDING":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"El lote ya fue procesado (estado actual: {batch.status}).",
        )
    now = datetime.now(UTC)
    if batch.expires_at < now:
        batch.status = "EXPIRED"
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="El lote expiró (más de 24 horas). Subí el archivo nuevamente.",
        )

    excluded = set(payload.excluded_row_ids)
    overrides = {ov.row_id: ov for ov in payload.row_overrides}
    options = ImportOptionsSchema(**(batch.options or {}))

    rows = [ImportPreviewRowOut(**r) for r in (batch.rows_payload or [])]
    active_rows = [r for r in rows if r.row_id not in excluded]

    # Verificar límite de artículos del plan antes de escribir
    est_new = sum(
        1
        for r in active_rows
        if r.status in ("MATCH_GLOBAL", "NEW_UNCATALOGED")
        or (r.status == "NO_BARCODE_OR_INVALID" and payload.import_invalid_as_sku)
    )
    await _check_plan_product_limit(db, ctx.merchant.id, est_new)

    default_cat_id, default_rubro_id = await _get_default_product_category_and_rubro(
        db, ctx.merchant.id
    )
    can_track_stock = (
        ctx.merchant.operating_mode == OperatingMode.POS_FULL and ctx.merchant.en_funcionamiento
    )
    kardex_note = f"Importación lista proveedor #{batch.id}"

    updated_count = 0
    created_count = 0
    contributed_count = 0
    skipped_count = len(excluded)
    stock_moves_count = 0
    price_logs_count = 0
    errors: list[str] = []

    for r in rows:
        if r.row_id in excluded:
            continue

        ov = overrides.get(r.row_id)
        cost_price = ov.cost_price if (ov and ov.cost_price is not None) else r.new_cost_price
        sale_price = ov.sale_price if (ov and ov.sale_price is not None) else r.new_sale_price
        stock_delta = ov.stock_delta if (ov and ov.stock_delta is not None) else r.stock_delta
        resolved_name = (
            ov.resolved_name.strip()
            if (ov and ov.resolved_name and ov.resolved_name.strip())
            else r.resolved_name
        )

        if r.status == "NO_BARCODE_OR_INVALID" and not payload.import_invalid_as_sku:
            skipped_count += 1
            continue

        if r.status == "MATCH_TENANT" and r.merchant_product_id is not None:
            mp = (
                await db.execute(
                    select(MerchantProduct).where(
                        MerchantProduct.id == r.merchant_product_id,
                        MerchantProduct.merchant_id == ctx.merchant.id,
                    )
                )
            ).scalar_one_or_none()
            if mp is None:
                skipped_count += 1
                errors.append(f"Fila {r.row_id}: producto del comercio no encontrado.")
                continue

            if sale_price is not None and sale_price != mp.sale_price:
                db.add(
                    PriceUpdateLog(
                        merchant_id=ctx.merchant.id,
                        item_kind=ItemKind.PRODUCT,
                        merchant_product_id=mp.id,
                        old_price=mp.sale_price,
                        new_price=sale_price,
                        reason=PriceUpdateReason.IMPORT,
                        updated_by=ctx.user.id,
                    )
                )
                mp.sale_price = sale_price
                price_logs_count += 1

            if cost_price is not None:
                mp.cost_price = cost_price

            if options.stock_mode != "ignore" and stock_delta is not None:
                old_qty = mp.stock_qty
                if options.stock_mode == "add":
                    delta = quantize_qty(stock_delta)
                    new_qty = quantize_qty(old_qty + delta)
                    mv_type = (
                        StockMovementType.IN_PURCHASE
                        if delta >= 0
                        else StockMovementType.ADJUSTMENT_OUT
                    )
                else:
                    new_qty = quantize_qty(max(Decimal("0"), stock_delta))
                    delta = quantize_qty(new_qty - old_qty)
                    mv_type = (
                        StockMovementType.ADJUSTMENT_IN
                        if delta >= 0
                        else StockMovementType.ADJUSTMENT_OUT
                    )
                if delta != 0:
                    mp.stock_qty = new_qty
                    db.add(
                        StockMovement(
                            merchant_id=ctx.merchant.id,
                            merchant_product_id=mp.id,
                            movement_type=mv_type,
                            qty_delta=delta,
                            balance_after=new_qty,
                            reference_type=StockReferenceType.IMPORT,
                            reference_id=batch.id,
                            notes=kardex_note,
                            created_by=ctx.user.id,
                        )
                    )
                    stock_moves_count += 1

            updated_count += 1
            continue

        # Alta nueva (MATCH_GLOBAL, NEW_UNCATALOGED o NO_BARCODE_OR_INVALID con SKU interno)
        if not resolved_name:
            skipped_count += 1
            errors.append(f"Fila {r.row_id}: omitida por falta de nombre.")
            continue

        master: MasterProduct | None = None
        if r.barcode_valid and r.barcode:
            master = (
                await db.execute(
                    select(MasterProduct).where(MasterProduct.ean_barcode == r.barcode)
                )
            ).scalar_one_or_none()

        if master is None:
            master = MasterProduct(
                category_id=default_cat_id,
                rubro_id=default_rubro_id,
                name=resolved_name[:200],
                brand=r.brand[:120] if r.brand else None,
                ean_barcode=r.barcode if (r.barcode_valid and r.barcode) else None,
                default_image_url=r.image_url[:500] if r.image_url else None,
                status=CatalogStatus.ACTIVE,
                suggested_by_merchant_id=ctx.merchant.id,
            )
            db.add(master)
            await db.flush()

        # Verificar que no exista ya en el comercio (ej. filas duplicadas dentro del mismo Excel)
        dup_mp = (
            await db.execute(
                select(MerchantProduct).where(
                    MerchantProduct.merchant_id == ctx.merchant.id,
                    MerchantProduct.master_product_id == master.id,
                )
            )
        ).scalar_one_or_none()
        if dup_mp is not None:
            skipped_count += 1
            continue

        init_qty = Decimal("0.000")
        if options.stock_mode in ("add", "replace") and stock_delta is not None and stock_delta > 0:
            init_qty = quantize_qty(stock_delta)

        sku_val = r.internal_sku
        if not sku_val and r.status == "NO_BARCODE_OR_INVALID":
            sku_val = r.barcode or f"IMP-{str(batch.id)[:6].upper()}-{r.row_id}"

        new_mp = MerchantProduct(
            merchant_id=ctx.merchant.id,
            master_product_id=master.id,
            internal_sku=sku_val[:80] if sku_val else None,
            unit_type=r.unit_type or "UNIDAD",
            sale_price=sale_price,
            cost_price=cost_price,
            currency="ARS",
            stock_qty=init_qty,
            min_stock_alert=Decimal("0.000"),
            track_stock=can_track_stock,
            is_available=True,
        )
        db.add(new_mp)
        await db.flush()

        if sale_price is not None:
            db.add(
                PriceUpdateLog(
                    merchant_id=ctx.merchant.id,
                    item_kind=ItemKind.PRODUCT,
                    merchant_product_id=new_mp.id,
                    old_price=None,
                    new_price=sale_price,
                    reason=PriceUpdateReason.IMPORT,
                    updated_by=ctx.user.id,
                )
            )
            price_logs_count += 1

        if init_qty > 0:
            db.add(
                StockMovement(
                    merchant_id=ctx.merchant.id,
                    merchant_product_id=new_mp.id,
                    movement_type=StockMovementType.IN_PURCHASE,
                    qty_delta=init_qty,
                    balance_after=init_qty,
                    reference_type=StockReferenceType.IMPORT,
                    reference_id=batch.id,
                    notes=kardex_note,
                    created_by=ctx.user.id,
                )
            )
            stock_moves_count += 1

        # Si es código válido nuevo (NEW_UNCATALOGED), encolar como candidato en catálogo global
        if r.status == "NEW_UNCATALOGED" and r.barcode_valid and r.barcode:
            ins_stmt = (
                pg_insert(GlobalCatalogProduct)
                .values(
                    id=uuid4(),
                    barcode=r.barcode,
                    canonical_name=resolved_name[:255],
                    brand=r.brand[:100] if r.brand else None,
                    presentation=r.presentation[:50] if r.presentation else None,
                    unit_type=r.unit_type or "UNIDAD",
                    image_url=r.image_url,
                    source="tenant_contributed",
                    is_verified=False,
                )
                .on_conflict_do_nothing(index_elements=["barcode"])
            )
            res_ins = await db.execute(ins_stmt)
            if res_ins.rowcount and res_ins.rowcount > 0:
                contributed_count += 1

        created_count += 1

    commit_report = {
        "updated_products": updated_count,
        "created_products": created_count,
        "contributed_to_global": contributed_count,
        "skipped_rows": skipped_count,
        "stock_movements_created": stock_moves_count,
        "price_logs_created": price_logs_count,
        "errors": errors,
    }
    batch.status = "COMMITTED"
    batch.committed_by = ctx.user.id
    batch.committed_at = now
    batch.commit_report = commit_report

    await db.commit()

    return ImportCommitResponse(
        batch_id=batch.id,
        status=batch.status,
        committed_at=now,
        updated_products=updated_count,
        created_products=created_count,
        contributed_to_global=contributed_count,
        skipped_rows=skipped_count,
        stock_movements_created=stock_moves_count,
        price_logs_created=price_logs_count,
        errors=errors,
    )


async def list_import_history(
    db: AsyncSession, merchant_id: UUID, limit: int = 30
) -> list[ImportHistoryItemOut]:
    rows = (
        await db.execute(
            select(CatalogImportBatch, User.full_name)
            .outerjoin(User, User.id == CatalogImportBatch.created_by)
            .where(CatalogImportBatch.merchant_id == merchant_id)
            .order_by(CatalogImportBatch.created_at.desc())
            .limit(limit)
        )
    ).all()
    return [
        ImportHistoryItemOut(
            batch_id=b.id,
            filename=b.filename,
            file_format=b.file_format,
            status=b.status,
            user_name=user_name,
            summary=ImportSummaryOut(**b.summary),
            commit_report=b.commit_report,
            created_at=b.created_at,
            committed_at=b.committed_at,
            expires_at=b.expires_at,
        )
        for b, user_name in rows
    ]


async def build_batch_error_report_csv(
    db: AsyncSession, merchant_id: UUID, batch_id: UUID
) -> str:
    batch = (
        await db.execute(
            select(CatalogImportBatch).where(
                CatalogImportBatch.id == batch_id,
                CatalogImportBatch.merchant_id == merchant_id,
            )
        )
    ).scalar_one_or_none()
    if batch is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Lote de importación no encontrado."
        )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["row_id", "status", "barcode", "supplier_raw_name", "warning"])
    for r in batch.rows_payload or []:
        if r.get("warning") or r.get("status") == "NO_BARCODE_OR_INVALID":
            writer.writerow([
                r.get("row_id"),
                r.get("status"),
                r.get("barcode") or "",
                r.get("supplier_raw_name") or "",
                r.get("warning") or "",
            ])
    return buf.getvalue()
