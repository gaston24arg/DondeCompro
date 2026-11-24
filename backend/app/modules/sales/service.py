import secrets
from collections import defaultdict
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import MerchantContext
from app.modules.inventory.models import MerchantProduct, MerchantService, StockMovement
from app.modules.sales.models import Sale, SaleItem, SalePayment
from app.modules.sales.schemas import (
    EarningsOverviewOut,
    EarningsPeriodOut,
    SaleCreateRequest,
    SaleItemOut,
    SaleOut,
    SalePaymentIn,
    SalePaymentOut,
    SalesSummaryOut,
)
from app.shared.enums import (
    ItemKind,
    MerchantRole,
    PaymentMethod,
    PaymentStatus,
    SaleStatus,
    StockMovementType,
    StockReferenceType,
)
from app.shared.utils import DEFAULT_TIMEZONE


def _money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def serialize_sale(sale: Sale) -> SaleOut:
    approved_paid = sum(
        (p.amount for p in sale.payments if p.status == PaymentStatus.APPROVED),
        Decimal("0.00"),
    )
    balance_due = max(Decimal("0.00"), sale.total_amount - approved_paid)
    return SaleOut(
        id=sale.id,
        merchant_id=sale.merchant_id,
        sale_number=sale.sale_number,
        cashier_id=sale.cashier_id,
        consumer_id=sale.consumer_id,
        customer_name=sale.customer_name,
        subtotal=sale.subtotal,
        discount_amount=sale.discount_amount,
        total_amount=sale.total_amount,
        paid_amount=_money(approved_paid),
        balance_due=_money(balance_due),
        status=sale.status,
        review_token=sale.review_token,
        paid_at=sale.paid_at,
        created_at=sale.created_at,
        items=[SaleItemOut.model_validate(i) for i in sale.items],
        payments=[SalePaymentOut.model_validate(p) for p in sale.payments],
    )


async def _next_sale_number(db: AsyncSession, merchant_id: UUID) -> str:
    count = (
        await db.execute(select(func.count(Sale.id)).where(Sale.merchant_id == merchant_id))
    ).scalar_one()
    return f"VTA-{count + 1:05d}"


async def refresh_sale_payment_status(db: AsyncSession, sale: Sale) -> None:
    """Recalcula el estado de la venta según los pagos APPROVED."""
    payments = (
        (await db.execute(select(SalePayment).where(SalePayment.sale_id == sale.id)))
        .scalars()
        .all()
    )
    approved_total = sum(
        (p.amount for p in payments if p.status == PaymentStatus.APPROVED),
        Decimal("0.00"),
    )
    if approved_total >= sale.total_amount and sale.total_amount > 0:
        sale.status = SaleStatus.PAID
        if sale.paid_at is None:
            sale.paid_at = datetime.now(UTC)
    elif approved_total > 0:
        sale.status = SaleStatus.PARTIALLY_PAID
    else:
        sale.status = SaleStatus.PENDING_PAYMENT


async def create_sale(
    db: AsyncSession,
    ctx: MerchantContext,
    req: SaleCreateRequest,
    commit: bool = True,
) -> Sale:
    sale_number = await _next_sale_number(db, ctx.merchant.id)
    review_token = f"REV-{secrets.token_urlsafe(12)}"

    sale = Sale(
        merchant_id=ctx.merchant.id,
        sale_number=sale_number,
        cashier_id=ctx.user.id,
        consumer_id=req.consumer_id,
        customer_name=req.customer_name,
        subtotal=Decimal("0.00"),
        discount_amount=_money(req.discount_amount),
        total_amount=Decimal("0.00"),
        status=SaleStatus.PENDING_PAYMENT,
        review_token=review_token,
    )
    db.add(sale)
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
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if mp is None:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Producto {item_in.merchant_product_id} no encontrado en el comercio.",
                )

            unit_price = item_in.unit_price if item_in.unit_price is not None else mp.sale_price
            if unit_price is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El producto '{mp.master_product.name}' no tiene precio configurado.",
                )

            if mp.track_stock:
                new_balance = mp.stock_qty - item_in.qty
                if new_balance < 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=(
                            f"Stock insuficiente para '{mp.master_product.name}'. "
                            f"Disponible: {mp.stock_qty}, solicitado: {item_in.qty}."
                        ),
                    )
                mp.stock_qty = new_balance
                db.add(
                    StockMovement(
                        merchant_id=ctx.merchant.id,
                        merchant_product_id=mp.id,
                        movement_type=StockMovementType.OUT_SALE,
                        qty_delta=-item_in.qty,
                        balance_after=new_balance,
                        reference_type=StockReferenceType.SALE,
                        reference_id=sale.id,
                        notes=f"Venta POS {sale_number}",
                        created_by=ctx.user.id,
                    )
                )

            line_total = _money(unit_price * item_in.qty)
            subtotal += line_total
            db.add(
                SaleItem(
                    sale_id=sale.id,
                    item_kind=ItemKind.PRODUCT,
                    merchant_product_id=mp.id,
                    item_name_snapshot=mp.master_product.name,
                    qty=item_in.qty,
                    unit_price=_money(unit_price),
                    cost_snapshot=mp.cost_price,
                    line_total=line_total,
                )
            )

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
                    detail=f"Servicio {item_in.merchant_service_id} no encontrado en el comercio.",
                )
            unit_price = item_in.unit_price if item_in.unit_price is not None else ms.price
            if unit_price is None:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"El servicio '{ms.master_service.name}' requiere unit_price.",
                )
            line_total = _money(unit_price * item_in.qty)
            subtotal += line_total
            db.add(
                SaleItem(
                    sale_id=sale.id,
                    item_kind=ItemKind.SERVICE,
                    merchant_service_id=ms.id,
                    item_name_snapshot=ms.master_service.name,
                    qty=item_in.qty,
                    unit_price=_money(unit_price),
                    cost_snapshot=None,
                    line_total=line_total,
                )
            )

        else:  # CUSTOM
            assert item_in.unit_price is not None and item_in.custom_name is not None
            line_total = _money(item_in.unit_price * item_in.qty)
            subtotal += line_total
            db.add(
                SaleItem(
                    sale_id=sale.id,
                    item_kind=ItemKind.CUSTOM,
                    item_name_snapshot=item_in.custom_name.strip(),
                    qty=item_in.qty,
                    unit_price=_money(item_in.unit_price),
                    cost_snapshot=None,
                    line_total=line_total,
                )
            )

    sale.subtotal = _money(subtotal)
    if sale.discount_amount > sale.subtotal:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El descuento no puede superar el subtotal de la venta.",
        )
    sale.total_amount = _money(sale.subtotal - sale.discount_amount)

    now = datetime.now(UTC)
    for pay in req.payments:
        # Los cobros manuales (CASH, MP_TRANSFER, CARD_OTHER) se aprueban al instante;
        # MP_QR y MP_POSNET se crean en PENDING (o vía endpoints dedicados de payments_mp).
        is_instant = pay.method in (
            PaymentMethod.CASH,
            PaymentMethod.MP_TRANSFER,
            PaymentMethod.CARD_OTHER,
        )
        db.add(
            SalePayment(
                merchant_id=ctx.merchant.id,
                sale_id=sale.id,
                method=pay.method,
                amount=_money(pay.amount),
                status=PaymentStatus.APPROVED if is_instant else PaymentStatus.PENDING,
                confirmed_at=now if is_instant else None,
            )
        )

    await db.flush()
    await refresh_sale_payment_status(db, sale)

    if commit:
        await db.commit()

    loaded = (
        await db.execute(
            select(Sale)
            .options(selectinload(Sale.items), selectinload(Sale.payments))
            .where(Sale.id == sale.id)
        )
    ).scalar_one()
    return loaded


async def list_sales(
    db: AsyncSession,
    merchant_id: UUID,
    status_filter: SaleStatus | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[SaleOut]:
    stmt = (
        select(Sale)
        .options(selectinload(Sale.items), selectinload(Sale.payments))
        .where(Sale.merchant_id == merchant_id)
    )
    if status_filter is not None:
        stmt = stmt.where(Sale.status == status_filter)
    stmt = stmt.order_by(Sale.created_at.desc()).limit(limit).offset(offset)
    rows = (await db.execute(stmt)).scalars().all()
    return [serialize_sale(s) for s in rows]


async def get_sale(db: AsyncSession, merchant_id: UUID, sale_id: UUID) -> SaleOut:
    sale = (
        await db.execute(
            select(Sale)
            .options(selectinload(Sale.items), selectinload(Sale.payments))
            .where(Sale.id == sale_id, Sale.merchant_id == merchant_id)
        )
    ).scalar_one_or_none()
    if sale is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venta no encontrada.")
    return serialize_sale(sale)


async def add_manual_payment(
    db: AsyncSession,
    ctx: MerchantContext,
    sale_id: UUID,
    pay: SalePaymentIn,
) -> SaleOut:
    sale = (
        await db.execute(
            select(Sale)
            .options(selectinload(Sale.items), selectinload(Sale.payments))
            .where(Sale.id == sale_id, Sale.merchant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if sale is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venta no encontrada.")
    if sale.status in (SaleStatus.CANCELLED, SaleStatus.REFUNDED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No se pueden registrar pagos en una venta anulada o reembolsada.",
        )

    now = datetime.now(UTC)
    db.add(
        SalePayment(
            merchant_id=ctx.merchant.id,
            sale_id=sale.id,
            method=pay.method,
            amount=_money(pay.amount),
            status=PaymentStatus.APPROVED,
            confirmed_at=now,
        )
    )
    await db.flush()
    await refresh_sale_payment_status(db, sale)
    await db.commit()
    return await get_sale(db, ctx.merchant.id, sale.id)


async def cancel_sale(
    db: AsyncSession,
    ctx: MerchantContext,
    sale_id: UUID,
) -> SaleOut:
    sale = (
        await db.execute(
            select(Sale)
            .options(selectinload(Sale.items), selectinload(Sale.payments))
            .where(Sale.id == sale_id, Sale.merchant_id == ctx.merchant.id)
        )
    ).scalar_one_or_none()
    if sale is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venta no encontrada.")
    if sale.status == SaleStatus.CANCELLED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="La venta ya está anulada."
        )

    # Revertir stock de los productos vendidos
    for item in sale.items:
        if item.item_kind == ItemKind.PRODUCT and item.merchant_product_id is not None:
            mp = (
                await db.execute(
                    select(MerchantProduct)
                    .where(MerchantProduct.id == item.merchant_product_id)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if mp is not None and mp.track_stock:
                mp.stock_qty = mp.stock_qty + item.qty
                db.add(
                    StockMovement(
                        merchant_id=ctx.merchant.id,
                        merchant_product_id=mp.id,
                        movement_type=StockMovementType.RETURN,
                        qty_delta=item.qty,
                        balance_after=mp.stock_qty,
                        reference_type=StockReferenceType.SALE,
                        reference_id=sale.id,
                        notes=f"Reversión por anulación de venta {sale.sale_number}",
                        created_by=ctx.user.id,
                    )
                )

    sale.status = SaleStatus.CANCELLED
    for p in sale.payments:
        if p.status == PaymentStatus.PENDING:
            p.status = PaymentStatus.CANCELLED

    await db.commit()
    return await get_sale(db, ctx.merchant.id, sale.id)


async def get_sales_summary(
    db: AsyncSession,
    merchant_id: UUID,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> SalesSummaryOut:
    stmt = (
        select(Sale)
        .options(selectinload(Sale.payments))
        .where(Sale.merchant_id == merchant_id, Sale.status != SaleStatus.CANCELLED)
    )
    if date_from is not None:
        stmt = stmt.where(Sale.created_at >= date_from)
    if date_to is not None:
        stmt = stmt.where(Sale.created_at <= date_to)

    sales = (await db.execute(stmt)).scalars().all()
    by_method: dict[str, Decimal] = defaultdict(lambda: Decimal("0.00"))
    total_revenue = Decimal("0.00")
    paid_count = 0

    for s in sales:
        if s.status == SaleStatus.PAID:
            paid_count += 1
        for p in s.payments:
            if p.status == PaymentStatus.APPROVED:
                by_method[p.method.value] = _money(by_method[p.method.value] + p.amount)
                total_revenue += p.amount

    return SalesSummaryOut(
        total_sales_count=len(sales),
        paid_sales_count=paid_count,
        total_revenue=_money(total_revenue),
        by_payment_method=dict(by_method),
    )


async def get_earnings_overview(
    db: AsyncSession,
    ctx: MerchantContext,
) -> EarningsOverviewOut:
    """Calcula ganancias del día y del mes respetando los permisos del perfil Vendedor."""
    is_supervisor = ctx.merchant_role in (
        MerchantRole.OWNER,
        MerchantRole.SUPERVISOR,
        MerchantRole.MANAGER,
    )
    can_see_daily = True if is_supervisor else ctx.merchant.vendedor_can_see_daily_earnings
    can_see_monthly = True if is_supervisor else ctx.merchant.vendedor_can_see_monthly_earnings

    if not can_see_daily and not can_see_monthly:
        return EarningsOverviewOut(
            can_see_daily=False,
            can_see_monthly=False,
            today=None,
            month=None,
        )

    tz = ZoneInfo(DEFAULT_TIMEZONE)
    now_local = datetime.now(tz)
    start_of_day_utc = now_local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)
    start_of_month_utc = now_local.replace(
        day=1, hour=0, minute=0, second=0, microsecond=0
    ).astimezone(UTC)

    stmt = (
        select(Sale)
        .options(selectinload(Sale.items), selectinload(Sale.payments))
        .where(
            Sale.merchant_id == ctx.merchant.id,
            Sale.status.in_([SaleStatus.PAID, SaleStatus.PARTIALLY_PAID]),
            Sale.created_at >= start_of_month_utc,
        )
    )
    month_sales = (await db.execute(stmt)).scalars().all()

    def _compute(sale_subset: list[Sale]) -> EarningsPeriodOut:
        rev = Decimal("0.00")
        prof = Decimal("0.00")
        for s in sale_subset:
            paid = sum(
                (p.amount for p in s.payments if p.status == PaymentStatus.APPROVED),
                Decimal("0.00"),
            )
            rev += paid
            # Si los ítems tienen costo cargado, ganancia = recaudado - costo; si no, = recaudado
            total_cost = sum(
                ((it.cost_snapshot or Decimal("0.00")) * it.qty for it in s.items),
                Decimal("0.00"),
            )
            prof += max(Decimal("0.00"), paid - total_cost)
        return EarningsPeriodOut(
            sales_count=len(sale_subset),
            revenue=_money(rev),
            profit=_money(prof),
        )

    today_out = (
        _compute([s for s in month_sales if s.created_at >= start_of_day_utc])
        if can_see_daily
        else None
    )
    month_out = _compute(month_sales) if can_see_monthly else None

    return EarningsOverviewOut(
        can_see_daily=can_see_daily,
        can_see_monthly=can_see_monthly,
        today=today_out,
        month=month_out,
    )
