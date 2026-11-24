from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import MerchantContext
from app.modules.inventory.models import MerchantProduct, MerchantService
from app.modules.quotes.models import Quote, QuoteItem
from app.modules.quotes.schemas import (
    QuoteConvertRequest,
    QuoteCreateRequest,
    QuoteItemOut,
    QuoteOut,
)
from app.modules.sales import service as sales_service
from app.modules.sales.schemas import SaleCreateRequest, SaleItemIn, SaleOut
from app.shared.enums import ItemKind, QuoteStatus
from app.shared.utils import build_whatsapp_url


def _money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def serialize_quote(quote: Quote, business_name: str) -> QuoteOut:
    wa_url: str | None = None
    if quote.customer_phone:
        lines = "\n".join(
            f"- {it.item_name_snapshot} x{it.qty}: ${it.line_total}" for it in quote.items
        )
        msg = (
            f"Hola {quote.customer_name or ''}! Te enviamos el presupuesto "
            f"{quote.quote_number} de {business_name}:\n{lines}\n"
            f"Total: ${quote.total_amount}"
        )
        wa_url = build_whatsapp_url(quote.customer_phone, msg)

    return QuoteOut(
        id=quote.id,
        merchant_id=quote.merchant_id,
        quote_number=quote.quote_number,
        customer_name=quote.customer_name,
        customer_phone=quote.customer_phone,
        subtotal=quote.subtotal,
        discount_amount=quote.discount_amount,
        total_amount=quote.total_amount,
        valid_until=quote.valid_until,
        status=quote.status,
        converted_sale_id=quote.converted_sale_id,
        notes=quote.notes,
        whatsapp_share_url=wa_url,
        created_at=quote.created_at,
        items=[QuoteItemOut.model_validate(i) for i in quote.items],
    )


async def _next_quote_number(db: AsyncSession, merchant_id: UUID) -> str:
    count = (
        await db.execute(select(func.count(Quote.id)).where(Quote.merchant_id == merchant_id))
    ).scalar_one()
    return f"PRES-{count + 1:05d}"


async def create_quote(db: AsyncSession, ctx: MerchantContext, req: QuoteCreateRequest) -> QuoteOut:
    quote_number = await _next_quote_number(db, ctx.merchant.id)
    quote = Quote(
        merchant_id=ctx.merchant.id,
        quote_number=quote_number,
        customer_name=req.customer_name,
        customer_phone=req.customer_phone,
        subtotal=Decimal("0.00"),
        discount_amount=_money(req.discount_amount),
        total_amount=Decimal("0.00"),
        valid_until=req.valid_until,
        status=QuoteStatus.DRAFT,
        notes=req.notes,
        created_by=ctx.user.id,
    )
    db.add(quote)
    await db.flush()

    subtotal = Decimal("0.00")
    for item_in in req.items:
        if item_in.item_kind == ItemKind.PRODUCT:
            mp = (
                await db.execute(
                    select(MerchantProduct)
                    .options(selectinload(MerchantProduct.master_product))
                    .where(
                        MerchantProduct.id == item_in.merchant_product_id,
                        MerchantProduct.merchant_id == ctx.merchant.id,
                    )
                )
            ).scalar_one_or_none()
            if mp is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Producto {item_in.merchant_product_id} no encontrado.",
                )
            unit_price = item_in.unit_price if item_in.unit_price is not None else mp.sale_price
            if unit_price is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El producto '{mp.master_product.name}' requiere unit_price.",
                )
            name = mp.master_product.name
            mp_id, ms_id = mp.id, None

        elif item_in.item_kind == ItemKind.SERVICE:
            ms = (
                await db.execute(
                    select(MerchantService)
                    .options(selectinload(MerchantService.master_service))
                    .where(
                        MerchantService.id == item_in.merchant_service_id,
                        MerchantService.merchant_id == ctx.merchant.id,
                    )
                )
            ).scalar_one_or_none()
            if ms is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Servicio {item_in.merchant_service_id} no encontrado.",
                )
            unit_price = item_in.unit_price if item_in.unit_price is not None else ms.price
            if unit_price is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El servicio '{ms.master_service.name}' requiere unit_price.",
                )
            name = ms.master_service.name
            mp_id, ms_id = None, ms.id

        else:
            assert item_in.custom_name is not None and item_in.unit_price is not None
            unit_price = item_in.unit_price
            name = item_in.custom_name.strip()
            mp_id, ms_id = None, None

        line_total = _money(unit_price * item_in.qty)
        subtotal += line_total
        db.add(
            QuoteItem(
                quote_id=quote.id,
                item_kind=item_in.item_kind,
                merchant_product_id=mp_id,
                merchant_service_id=ms_id,
                item_name_snapshot=name,
                qty=item_in.qty,
                unit_price=_money(unit_price),
                line_total=line_total,
            )
        )

    quote.subtotal = _money(subtotal)
    if quote.discount_amount > quote.subtotal:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El descuento no puede superar el subtotal.",
        )
    quote.total_amount = _money(quote.subtotal - quote.discount_amount)

    await db.commit()
    loaded = (
        await db.execute(
            select(Quote).options(selectinload(Quote.items)).where(Quote.id == quote.id)
        )
    ).scalar_one()
    return serialize_quote(loaded, ctx.merchant.business_name)


async def list_quotes(
    db: AsyncSession,
    ctx: MerchantContext,
    status_filter: QuoteStatus | None = None,
    limit: int = 50,
) -> list[QuoteOut]:
    stmt = (
        select(Quote).options(selectinload(Quote.items)).where(Quote.merchant_id == ctx.merchant.id)
    )
    if status_filter is not None:
        stmt = stmt.where(Quote.status == status_filter)
    stmt = stmt.order_by(Quote.created_at.desc()).limit(limit)
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_quote(q, ctx.merchant.business_name) for q in rows]


async def get_quote(db: AsyncSession, ctx: MerchantContext, quote_id: UUID) -> QuoteOut:
    quote = (
        await db.execute(
            select(Quote)
            .options(selectinload(Quote.items))
            .where(Quote.id == quote_id, Quote.merchant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if quote is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Presupuesto no encontrado."
        )
    return serialize_quote(quote, ctx.merchant.business_name)


async def update_quote_status(
    db: AsyncSession, ctx: MerchantContext, quote_id: UUID, new_status: QuoteStatus
) -> QuoteOut:
    quote = (
        await db.execute(
            select(Quote)
            .options(selectinload(Quote.items))
            .where(Quote.id == quote_id, Quote.merchant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if quote is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Presupuesto no encontrado."
        )
    if quote.status == QuoteStatus.CONVERTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Un presupuesto ya convertido a venta no puede cambiar de estado.",
        )
    quote.status = new_status
    await db.commit()
    return serialize_quote(quote, ctx.merchant.business_name)


async def convert_quote_to_sale(
    db: AsyncSession,
    ctx: MerchantContext,
    quote_id: UUID,
    req: QuoteConvertRequest,
) -> SaleOut:
    quote = (
        await db.execute(
            select(Quote)
            .options(selectinload(Quote.items))
            .where(Quote.id == quote_id, Quote.merchant_id == ctx.merchant.id)
            .with_for_update()
        )
    ).scalar_one_or_none()
    if quote is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Presupuesto no encontrado."
        )
    if quote.status == QuoteStatus.CONVERTED:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este presupuesto ya fue convertido en una venta.",
        )
    if quote.status in (QuoteStatus.CANCELLED, QuoteStatus.EXPIRED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se puede convertir un presupuesto cancelado o vencido.",
        )

    sale_items = [
        SaleItemIn(
            item_kind=it.item_kind,
            merchant_product_id=it.merchant_product_id,
            merchant_service_id=it.merchant_service_id,
            custom_name=it.item_name_snapshot if it.item_kind == ItemKind.CUSTOM else None,
            qty=it.qty,
            unit_price=it.unit_price,
        )
        for it in quote.items
    ]
    sale_req = SaleCreateRequest(
        customer_name=quote.customer_name,
        discount_amount=quote.discount_amount,
        items=sale_items,
        payments=req.payments,
    )
    sale = await sales_service.create_sale(db, ctx, sale_req, commit=False)
    quote.status = QuoteStatus.CONVERTED
    quote.converted_sale_id = sale.id
    await db.commit()

    return await sales_service.get_sale(db, ctx.merchant.id, sale.id)
