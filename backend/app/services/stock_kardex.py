"""Servicio de ajustes manuales de stock y consulta/exportación de Kardex multi-tenant."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import MerchantContext
from app.modules.inventory.kardex_models import KardexMovement
from app.modules.inventory.kardex_schemas import (
    KardexListOut,
    KardexMovementOut,
    StockAdjustmentBatchIn,
    StockAdjustmentBatchOut,
)
from app.modules.inventory.models import MerchantProduct
from app.shared.utils import (
    normalize_barcode_or_none,
    normalize_unit_type,
    normalize_upper,
)

QUANT_4 = Decimal("0.0001")
ZERO = Decimal("0.0000")
MAX_EXPORT_ROWS = 50_000


def validate_quantity_for_unit_type(value: Decimal, unit_type: str) -> Decimal:
    """
    Valida reglas numéricas estrictas con Decimal según el tipo de unidad:
    - Rechaza NaN / Infinity.
    - Máximo 4 decimales significativos.
    - Para UNIDAD, exige valor entero exacto (sin fracción).
    """
    if not value.is_finite():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La cantidad informada debe ser un número decimal finito.",
        )

    norm_unit = normalize_unit_type(unit_type)
    quantized = value.quantize(QUANT_4)
    if quantized != value:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"La cantidad '{value}' supera el máximo permitido de 4 decimales "
                f"para el tipo de unidad {norm_unit}."
            ),
        )

    if norm_unit == "UNIDAD" and quantized != quantized.to_integral_value():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Los artículos con tipo de unidad UNIDAD solo admiten cantidades enteras "
                f"(recibido: {value})."
            ),
        )

    return quantized


async def apply_manual_stock_adjustments(
    db: AsyncSession,
    ctx: MerchantContext,
    payload: StockAdjustmentBatchIn,
) -> StockAdjustmentBatchOut:
    """
    Aplica uno o varios ajustes manuales (DELTA o SET_STOCK) en transacción atómica
    bloqueando los artículos del tenant con SELECT ... FOR UPDATE (ordenados por ID).
    """
    tenant_id = ctx.merchant.id
    unique_ids = sorted({item.product_id for item in payload.items}, key=str)

    stmt = (
        select(MerchantProduct)
        .options(selectinload(MerchantProduct.master_product))
        .where(
            MerchantProduct.merchant_id == tenant_id,
            MerchantProduct.id.in_(unique_ids),
        )
        .order_by(MerchantProduct.id.asc())
        .with_for_update()
    )
    rows = list((await db.execute(stmt)).scalars().all())
    products_by_id: dict[UUID, MerchantProduct] = {p.id: p for p in rows}

    missing_ids = [str(pid) for pid in unique_ids if pid not in products_by_id]
    if missing_ids:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=(
                "No se encontraron los siguientes artículos en el inventario del comercio: "
                f"{', '.join(missing_ids)}."
            ),
        )

    created_movements: list[KardexMovement] = []
    allow_negative = bool(ctx.merchant.allow_negative_stock)

    for item in payload.items:
        product = products_by_id[item.product_id]
        unit_type = normalize_unit_type(product.unit_type)
        qty = validate_quantity_for_unit_type(item.value, unit_type)

        previous_stock = Decimal(product.stock_qty).quantize(QUANT_4)

        if item.mode == "DELTA":
            if qty == ZERO:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail="En modo DELTA el valor debe ser distinto de cero.",
                )
            quantity_delta = qty
            resulting_stock = (previous_stock + quantity_delta).quantize(QUANT_4)
            movement_type = "MANUAL_DELTA_IN" if quantity_delta > ZERO else "MANUAL_DELTA_OUT"
        else:
            # Modo SET_STOCK: fija el stock resultante exacto
            resulting_stock = qty
            quantity_delta = (resulting_stock - previous_stock).quantize(QUANT_4)
            movement_type = "MANUAL_SET_STOCK"

        if resulting_stock < ZERO and not allow_negative:
            prod_label = (
                normalize_upper(product.master_product.name)
                if product.master_product is not None
                else str(product.id)
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"Stock negativo no permitido para '{prod_label}'. "
                    f"Stock actual: {previous_stock}, resultante solicitado: {resulting_stock}."
                ),
            )

        product.stock_qty = resulting_stock

        raw_name = (
            product.master_product.name
            if product.master_product is not None and product.master_product.name
            else str(product.id)
        )
        raw_barcode = (
            product.master_product.ean_barcode if product.master_product is not None else None
        )
        norm_barcode = normalize_barcode_or_none(raw_barcode)
        if norm_barcode is not None:
            norm_barcode = norm_barcode[:20]

        movement = KardexMovement(
            tenant_id=tenant_id,
            product_id=product.id,
            barcode=norm_barcode,
            product_name=(normalize_upper(raw_name) or str(product.id))[:255],
            unit_type=unit_type,
            movement_type=movement_type,
            quantity_delta=quantity_delta,
            previous_stock=previous_stock,
            resulting_stock=resulting_stock,
            reason_code=item.reason_code,
            notes=item.notes,
            user_id=ctx.user.id,
        )
        db.add(movement)
        created_movements.append(movement)

    await db.commit()
    for mov in created_movements:
        await db.refresh(mov)

    return StockAdjustmentBatchOut(
        adjusted_count=len(created_movements),
        movements=[KardexMovementOut.model_validate(m) for m in created_movements],
    )


def _apply_kardex_filters(
    stmt: Select,
    *,
    tenant_id: UUID,
    product_id: UUID | None = None,
    barcode: str | None = None,
    movement_type: str | None = None,
    unit_type: str | None = None,
    q: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> Select:
    """Aplica filtros multi-tenant e insensibles a mayúsculas/minúsculas sobre kardex_movements."""
    stmt = stmt.where(KardexMovement.tenant_id == tenant_id)

    if product_id is not None:
        stmt = stmt.where(KardexMovement.product_id == product_id)

    clean_barcode = normalize_barcode_or_none(barcode)
    if clean_barcode is not None:
        stmt = stmt.where(KardexMovement.barcode.ilike(f"%{clean_barcode}%"))

    clean_movement_type = normalize_upper(movement_type)
    if clean_movement_type is not None:
        stmt = stmt.where(func.upper(KardexMovement.movement_type) == clean_movement_type)

    if unit_type is not None and unit_type.strip():
        try:
            norm_unit = normalize_unit_type(unit_type, default_if_empty=False)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from None
        stmt = stmt.where(KardexMovement.unit_type == norm_unit)

    if q is not None and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                func.unaccent(KardexMovement.product_name).ilike(func.unaccent(pattern)),
                func.coalesce(KardexMovement.barcode, "").ilike(pattern),
                func.unaccent(KardexMovement.reason_code).ilike(func.unaccent(pattern)),
                func.unaccent(func.coalesce(KardexMovement.notes, "")).ilike(
                    func.unaccent(pattern)
                ),
            )
        )

    if date_from is not None:
        stmt = stmt.where(KardexMovement.created_at >= date_from)

    if date_to is not None:
        stmt = stmt.where(KardexMovement.created_at <= date_to)

    return stmt


async def _compute_product_range_balances(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    product_id: UUID,
    date_from: datetime | None,
    date_to: datetime | None,
) -> tuple[Decimal | None, Decimal | None]:
    """Calcula el saldo inicial y final de un artículo dentro de un rango de fechas."""
    opening_balance: Decimal | None = None

    # 1. Último movimiento estrictamente anterior a date_from (si se informó date_from)
    if date_from is not None:
        prev_stmt = (
            select(KardexMovement.resulting_stock)
            .where(
                KardexMovement.tenant_id == tenant_id,
                KardexMovement.product_id == product_id,
                KardexMovement.created_at < date_from,
            )
            .order_by(KardexMovement.created_at.desc(), KardexMovement.id.desc())
            .limit(1)
        )
        prev_val = (await db.execute(prev_stmt)).scalar_one_or_none()
        if prev_val is not None:
            opening_balance = Decimal(prev_val).quantize(QUANT_4)

    # 2. Movimiento más antiguo y más reciente dentro del rango [date_from, date_to]
    range_base = select(KardexMovement).where(
        KardexMovement.tenant_id == tenant_id,
        KardexMovement.product_id == product_id,
    )
    if date_from is not None:
        range_base = range_base.where(KardexMovement.created_at >= date_from)
    if date_to is not None:
        range_base = range_base.where(KardexMovement.created_at <= date_to)

    oldest_in_range = (
        await db.execute(
            range_base.order_by(KardexMovement.created_at.asc(), KardexMovement.id.asc()).limit(1)
        )
    ).scalar_one_or_none()

    newest_in_range = (
        await db.execute(
            range_base.order_by(KardexMovement.created_at.desc(), KardexMovement.id.desc()).limit(1)
        )
    ).scalar_one_or_none()

    if opening_balance is None:
        if oldest_in_range is not None:
            opening_balance = Decimal(oldest_in_range.previous_stock).quantize(QUANT_4)
        else:
            current_stock = (
                await db.execute(
                    select(MerchantProduct.stock_qty).where(
                        MerchantProduct.merchant_id == tenant_id,
                        MerchantProduct.id == product_id,
                    )
                )
            ).scalar_one_or_none()
            if current_stock is not None:
                opening_balance = Decimal(current_stock).quantize(QUANT_4)

    if newest_in_range is not None:
        closing_balance: Decimal | None = Decimal(newest_in_range.resulting_stock).quantize(QUANT_4)
    else:
        closing_balance = opening_balance

    return opening_balance, closing_balance


async def list_kardex_movements(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    product_id: UUID | None = None,
    barcode: str | None = None,
    movement_type: str | None = None,
    unit_type: str | None = None,
    q: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    page: int = 1,
    page_size: int = 50,
) -> KardexListOut:
    """Consulta paginada de Kardex (más recientes primero) y saldos de rango por producto."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from no puede ser posterior a date_to.",
        )

    count_stmt = _apply_kardex_filters(
        select(func.count(KardexMovement.id)),
        tenant_id=tenant_id,
        product_id=product_id,
        barcode=barcode,
        movement_type=movement_type,
        unit_type=unit_type,
        q=q,
        date_from=date_from,
        date_to=date_to,
    )
    total = int((await db.execute(count_stmt)).scalar_one())

    offset = (page - 1) * page_size
    data_stmt = (
        _apply_kardex_filters(
            select(KardexMovement),
            tenant_id=tenant_id,
            product_id=product_id,
            barcode=barcode,
            movement_type=movement_type,
            unit_type=unit_type,
            q=q,
            date_from=date_from,
            date_to=date_to,
        )
        .order_by(KardexMovement.created_at.desc(), KardexMovement.id.desc())
        .offset(offset)
        .limit(page_size)
    )
    rows = list((await db.execute(data_stmt)).scalars().all())

    opening_balance: Decimal | None = None
    closing_balance: Decimal | None = None
    if product_id is not None:
        opening_balance, closing_balance = await _compute_product_range_balances(
            db,
            tenant_id=tenant_id,
            product_id=product_id,
            date_from=date_from,
            date_to=date_to,
        )

    return KardexListOut(
        items=[KardexMovementOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        opening_balance=opening_balance,
        closing_balance=closing_balance,
    )


async def export_kardex_csv(
    db: AsyncSession,
    *,
    tenant_id: UUID,
    product_id: UUID | None = None,
    barcode: str | None = None,
    movement_type: str | None = None,
    unit_type: str | None = None,
    q: str | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> bytes:
    """Exporta los movimientos filtrados de Kardex en formato CSV (UTF-8 con BOM)."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="date_from no puede ser posterior a date_to.",
        )

    stmt = (
        _apply_kardex_filters(
            select(KardexMovement),
            tenant_id=tenant_id,
            product_id=product_id,
            barcode=barcode,
            movement_type=movement_type,
            unit_type=unit_type,
            q=q,
            date_from=date_from,
            date_to=date_to,
        )
        .order_by(KardexMovement.created_at.desc(), KardexMovement.id.desc())
        .limit(MAX_EXPORT_ROWS)
    )
    rows = list((await db.execute(stmt)).scalars().all())

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(
        [
            "fecha_hora",
            "producto",
            "codigo_barras",
            "tipo_unidad",
            "tipo_movimiento",
            "stock_anterior",
            "delta",
            "stock_resultante",
            "motivo",
            "notas",
            "usuario_id",
        ]
    )
    for m in rows:
        writer.writerow(
            [
                m.created_at.isoformat(),
                m.product_name,
                m.barcode or "",
                m.unit_type,
                m.movement_type,
                f"{Decimal(m.previous_stock):.4f}",
                f"{Decimal(m.quantity_delta):.4f}",
                f"{Decimal(m.resulting_stock):.4f}",
                m.reason_code,
                m.notes or "",
                str(m.user_id) if m.user_id else "",
            ]
        )

    return buffer.getvalue().encode("utf-8-sig")
