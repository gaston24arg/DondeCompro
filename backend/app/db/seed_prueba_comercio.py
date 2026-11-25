"""Seed realista e idempotente del comercio 'PruebaComercio' con historial completo.

Uso:
    python -m app.db.seed_prueba_comercio
"""

import asyncio
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

import app.db.models_registry  # noqa: F401
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.modules.auth.models import MerchantUser, User
from app.modules.catalog.models import MasterProduct, MasterService, Rubro
from app.modules.inventory.models import MerchantProduct, MerchantService, StockMovement
from app.modules.memberships.models import Membresia, MerchantBillingMethod
from app.modules.merchants.models import Merchant, MerchantHour, MerchantRubro
from app.modules.payments_mp.models import MerchantMpConfig
from app.modules.quotes.models import Quote, QuoteItem
from app.modules.reviews.models import Review
from app.modules.sales.models import Sale, SaleItem, SalePayment
from app.modules.subscriptions.models import MerchantSubscription, SubscriptionPlan
from app.shared.enums import (
    AuthProvider,
    BillingMethodType,
    GlobalRole,
    ItemKind,
    MembershipBillingCycle,
    MembershipPaymentStatus,
    MerchantApprovalStatus,
    MerchantRole,
    OperatingMode,
    PaymentMethod,
    PaymentStatus,
    QuoteStatus,
    ReviewStatus,
    SaleStatus,
    ServicePriceType,
    StockMovementType,
    StockReferenceType,
    SubscriptionStatus,
)
from app.shared.geo import make_geography_point


async def _get_or_create_user(
    db: AsyncSession,
    email: str,
    full_name: str,
    password: str,
    global_role: GlobalRole,
    phone: str | None = None,
) -> User:
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            phone=phone,
            global_role=global_role,
            auth_provider=AuthProvider.LOCAL,
            email_verified=True,
            is_active=True,
            terms_accepted_at=datetime.now(UTC) - timedelta(days=90),
            terms_version="1.0",
        )
        db.add(user)
        await db.flush()
    else:
        user.password_hash = hash_password(password)
        user.full_name = full_name
        user.email_verified = True
        user.is_active = True
    return user


async def seed_prueba_comercio() -> None:
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        # 1. Usuario titular PruebaComercio (clave 123456)
        owner = await _get_or_create_user(
            db=db,
            email="pruebacomercio@dondecompro.app",
            full_name="PruebaComercio",
            password="123456",
            global_role=GlobalRole.MERCHANT,
            phone="+5492995123456",
        )

        # 2. Sub-usuarios del equipo (1 Supervisor + 2 Vendedores)
        supervisor = await _get_or_create_user(
            db=db,
            email="supervisor.prueba@dondecompro.app",
            full_name="Carla Morales (Supervisor)",
            password="123456",
            global_role=GlobalRole.MERCHANT,
            phone="+5492995123401",
        )
        vendedor1 = await _get_or_create_user(
            db=db,
            email="vendedor1.prueba@dondecompro.app",
            full_name="Lucas Fernández (Vendedor)",
            password="123456",
            global_role=GlobalRole.MERCHANT,
            phone="+5492995123402",
        )
        vendedor2 = await _get_or_create_user(
            db=db,
            email="vendedor2.prueba@dondecompro.app",
            full_name="Sofía Rojas (Vendedor)",
            password="123456",
            global_role=GlobalRole.MERCHANT,
            phone="+5492995123403",
        )

        # Consumidores para reseñas verificadas
        rev_c1 = await _get_or_create_user(
            db, "cliente1.nqn@dondecompro.app", "Martín Gómez", "Neuquen1234!", GlobalRole.CONSUMER
        )
        rev_c2 = await _get_or_create_user(
            db, "cliente2.nqn@dondecompro.app", "Valeria Sosa", "Neuquen1234!", GlobalRole.CONSUMER
        )
        rev_c3 = await _get_or_create_user(
            db, "cliente3.nqn@dondecompro.app", "Diego Pereyra", "Neuquen1234!", GlobalRole.CONSUMER
        )

        # 3. Comercio en Neuquén Capital (CP 8300)
        slug = "pruebacomercio-corralon-alto"
        merchant = (
            await db.execute(select(Merchant).where(Merchant.slug == slug))
        ).scalar_one_or_none()
        if merchant is None:
            merchant = Merchant(
                business_name="PruebaComercio — Corralón y Ferretería del Alto",
                slug=slug,
                tax_id="30-71548291-4",
                description=(
                    "Corralón, ferretería industrial, pinturería y servicios técnicos en "
                    "Neuquén Capital. Atención de lunes a sábado con entregas en el día."
                ),
                address_text="Av. Olascoaga 640 (CP 8300)",
                city="Neuquén",
                province="Neuquén",
                location=make_geography_point(-38.9578, -68.0593),
                whatsapp_number="+5492995123456",
                operating_mode=OperatingMode.POS_FULL,
                show_prices=True,
                activo=True,
                en_funcionamiento=True,
                approval_status=MerchantApprovalStatus.APPROVED,
                vendedor_can_see_daily_earnings=True,
                vendedor_can_see_monthly_earnings=True,
                rating_avg=Decimal("4.83"),
                review_count=3,
            )
            db.add(merchant)
            await db.flush()
        else:
            merchant.operating_mode = OperatingMode.POS_FULL
            merchant.activo = True
            merchant.en_funcionamiento = True
            merchant.approval_status = MerchantApprovalStatus.APPROVED

        # 4. Vincular titular y staff
        staff_defs = [
            (owner.id, MerchantRole.OWNER),
            (supervisor.id, MerchantRole.SUPERVISOR),
            (vendedor1.id, MerchantRole.VENDEDOR),
            (vendedor2.id, MerchantRole.VENDEDOR),
        ]
        for uid, mrole in staff_defs:
            existing_mu = (
                await db.execute(
                    select(MerchantUser).where(
                        MerchantUser.merchant_id == merchant.id,
                        MerchantUser.user_id == uid,
                    )
                )
            ).scalar_one_or_none()
            if existing_mu is None:
                db.add(
                    MerchantUser(merchant_id=merchant.id, user_id=uid, role=mrole, is_active=True)
                )

        # 5. Horarios comerciales (Lun-Vie cortado + Sáb mañana)
        existing_hours = (
            await db.execute(select(MerchantHour).where(MerchantHour.merchant_id == merchant.id))
        ).scalars().all()
        if not existing_hours:
            for d in range(5):
                db.add(
                    MerchantHour(
                        merchant_id=merchant.id,
                        day_of_week=d,
                        open_time=time(8, 30),
                        close_time=time(13, 0),
                    )
                )
                db.add(
                    MerchantHour(
                        merchant_id=merchant.id,
                        day_of_week=d,
                        open_time=time(15, 30),
                        close_time=time(20, 0),
                    )
                )
            db.add(
                MerchantHour(
                    merchant_id=merchant.id,
                    day_of_week=5,
                    open_time=time(9, 0),
                    close_time=time(14, 0),
                )
            )

        # 6. Suscripción POS_FULL activa
        pos_plan = (
            await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == "POS_FULL"))
        ).scalar_one_or_none()
        if pos_plan:
            existing_sub = (
                await db.execute(
                    select(MerchantSubscription).where(
                        MerchantSubscription.merchant_id == merchant.id
                    )
                )
            ).scalar_one_or_none()
            if existing_sub is None:
                db.add(
                    MerchantSubscription(
                        merchant_id=merchant.id,
                        plan_id=pos_plan.id,
                        status=SubscriptionStatus.ACTIVE,
                        current_period_start=now - timedelta(days=5),
                        current_period_end=now + timedelta(days=25),
                    )
                )

        # 7. Rubros asignados (primeros 4 rubros activos del sistema)
        rubros = (
            await db.execute(select(Rubro).where(Rubro.is_active.is_(True)).order_by(Rubro.name))
        ).scalars().all()
        chosen_rubros = rubros[:4]
        chosen_rubro_ids = [r.id for r in chosen_rubros]
        for r in chosen_rubros:
            exists_mr = (
                await db.execute(
                    select(MerchantRubro).where(
                        MerchantRubro.merchant_id == merchant.id,
                        MerchantRubro.rubro_id == r.id,
                    )
                )
            ).scalar_one_or_none()
            if exists_mr is None:
                db.add(MerchantRubro(merchant_id=merchant.id, rubro_id=r.id))

        # 8. Catálogo completo de productos y servicios del comercio
        master_prods = (
            await db.execute(select(MasterProduct).order_by(MasterProduct.name).limit(15))
        ).scalars().all()
        master_svcs = (
            await db.execute(select(MasterService).order_by(MasterService.name).limit(8))
        ).scalars().all()

        base_prices = [
            (Decimal("12400.00"), Decimal("8900.00"), Decimal("48.000")),
            (Decimal("6800.00"), Decimal("4600.00"), Decimal("65.000")),
            (Decimal("54900.00"), Decimal("39000.00"), Decimal("18.000")),
            (Decimal("18500.00"), Decimal("12800.00"), Decimal("32.000")),
            (Decimal("9200.00"), Decimal("6100.00"), Decimal("54.000")),
            (Decimal("29500.00"), Decimal("21000.00"), Decimal("22.000")),
            (Decimal("14900.00"), Decimal("9800.00"), Decimal("40.000")),
            (Decimal("42000.00"), Decimal("30500.00"), Decimal("14.000")),
            (Decimal("7400.00"), Decimal("5100.00"), Decimal("75.000")),
            (Decimal("33600.00"), Decimal("24000.00"), Decimal("19.000")),
        ]

        merchant_prods: list[MerchantProduct] = []
        for idx, mp in enumerate(master_prods):
            sale_p, cost_p, stock_q = base_prices[idx % len(base_prices)]
            existing_mp = (
                await db.execute(
                    select(MerchantProduct).where(
                        MerchantProduct.merchant_id == merchant.id,
                        MerchantProduct.master_product_id == mp.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_mp is None:
                existing_mp = MerchantProduct(
                    merchant_id=merchant.id,
                    master_product_id=mp.id,
                    internal_sku=f"PC-{1001 + idx}",
                    sale_price=sale_p,
                    cost_price=cost_p,
                    currency="ARS",
                    stock_qty=stock_q,
                    min_stock_alert=Decimal("8.000"),
                    track_stock=True,
                    is_available=True,
                )
                db.add(existing_mp)
                await db.flush()
                db.add(
                    StockMovement(
                        merchant_id=merchant.id,
                        merchant_product_id=existing_mp.id,
                        movement_type=StockMovementType.IN_PURCHASE,
                        qty_delta=stock_q + Decimal("15.000"),
                        balance_after=stock_q + Decimal("15.000"),
                        reference_type=StockReferenceType.MANUAL,
                        notes="Reposición inicial de proveedor mayorista Neuquén",
                        created_by=owner.id,
                    )
                )
            merchant_prods.append(existing_mp)

        merchant_svcs: list[MerchantService] = []
        for idx, ms in enumerate(master_svcs):
            existing_ms = (
                await db.execute(
                    select(MerchantService).where(
                        MerchantService.merchant_id == merchant.id,
                        MerchantService.master_service_id == ms.id,
                    )
                )
            ).scalar_one_or_none()
            if existing_ms is None:
                existing_ms = MerchantService(
                    merchant_id=merchant.id,
                    master_service_id=ms.id,
                    price=Decimal(str(25000 + idx * 7500)),
                    price_type=ServicePriceType.FIXED if idx % 2 == 0 else ServicePriceType.FROM,
                    currency="ARS",
                    duration_minutes=90,
                    offers_home_service=True,
                    is_available=True,
                    merchant_notes="Atención en Neuquén Capital, Plottier y Cipolletti.",
                )
                db.add(existing_ms)
                await db.flush()
            merchant_svcs.append(existing_ms)

        # 9. Configuración Mercado Pago conectada (QR + POSNET Point)
        mp_cfg = (
            await db.execute(
                select(MerchantMpConfig).where(MerchantMpConfig.merchant_id == merchant.id)
            )
        ).scalar_one_or_none()
        if mp_cfg is None:
            db.add(
                MerchantMpConfig(
                    merchant_id=merchant.id,
                    mp_user_id="MP-PRUEBA-8300",
                    mp_store_id="47792478",
                    mp_pos_id="90112233",
                    mp_qr_external_id="CAJA_OLASCOAGA_01",
                    point_devices=[{"id": "PAX_A910__NQN01", "name": "Point Smart Mostrador 1"}],
                    is_connected=True,
                )
            )

        # 10. Historial de Membresías (3 meses pagos) + Débito Automático Visa
        existing_mems = (
            await db.execute(select(Membresia).where(Membresia.merchant_id == merchant.id))
        ).scalars().all()
        if not existing_mems:
            for months_ago in (2, 1, 0):
                p_start = now - timedelta(days=30 * months_ago + 3)
                p_end = p_start + timedelta(days=30)
                db.add(
                    Membresia(
                        merchant_id=merchant.id,
                        billing_cycle=MembershipBillingCycle.MONTHLY,
                        amount=Decimal("25000.00"),
                        currency="ARS",
                        status=(
                            MembershipPaymentStatus.EXPIRED
                            if months_ago > 0
                            else MembershipPaymentStatus.PAID
                        ),
                        period_start=p_start,
                        period_end=p_end,
                        payment_method="DEBIT_CARD",
                        payment_reference=f"AUTODEB-PC-{3 - months_ago:03d}",
                        notes="Débito automático mensual acreditado",
                        paid_at=p_start,
                        recorded_by=owner.id,
                    )
                )

        existing_bm = (
            await db.execute(
                select(MerchantBillingMethod).where(
                    MerchantBillingMethod.merchant_id == merchant.id
                )
            )
        ).scalar_one_or_none()
        if existing_bm is None:
            db.add(
                MerchantBillingMethod(
                    merchant_id=merchant.id,
                    method_type=BillingMethodType.DEBIT_CARD,
                    auto_debit_enabled=True,
                    billing_cycle=MembershipBillingCycle.MONTHLY,
                    card_brand="Visa",
                    card_last4="4821",
                    card_holder_name="PruebaComercio SRL",
                    card_exp_month=10,
                    card_exp_year=2029,
                    provider_card_token="tok_card_pruebacomercio_4821",
                    status="ACTIVE",
                    next_billing_date=now + timedelta(days=27),
                )
            )

        # 11. Historial de 10 Ventas POS (3 hoy + 7 durante el último mes)
        existing_sales = (
            await db.execute(select(Sale).where(Sale.merchant_id == merchant.id))
        ).scalars().all()
        created_sales: list[Sale] = list(existing_sales)
        if not existing_sales and merchant_prods:
            sales_plan = [
                (0, "Carlos Méndez", PaymentMethod.CASH, vendedor1.id, [(0, 3), (1, 2)]),
                (0, "Constructora Limay", PaymentMethod.MP_QR, vendedor1.id, [(2, 1), (3, 2)]),
                (0, "Ana Belén Torres", PaymentMethod.MP_POSNET, vendedor2.id, [(4, 2), (0, 1)]),
                (
                    2,
                    "Estudio Arq. Patagonia",
                    PaymentMethod.MP_TRANSFER,
                    owner.id,
                    [(2, 2), (5, 1)],
                ),
                (4, "Jorge Villanueva", PaymentMethod.CASH, vendedor1.id, [(1, 4), (6, 2)]),
                (7, "Marcela Quiroga", PaymentMethod.MP_QR, vendedor2.id, [(7, 1), (8, 3)]),
                (
                    11,
                    "Obra Barrio Alta Barda",
                    PaymentMethod.MP_TRANSFER,
                    supervisor.id,
                    [(0, 6), (2, 2)],
                ),
                (15, "Federico Alarcón", PaymentMethod.MP_POSNET, vendedor1.id, [(3, 2), (9, 1)]),
                (19, "Sandra Giménez", PaymentMethod.CASH, vendedor2.id, [(4, 3), (6, 1)]),
                (23, "Taller Neuquén Sur", PaymentMethod.MP_QR, owner.id, [(5, 2), (7, 1)]),
            ]
            for s_idx, (days_ago, cust_name, p_method, cashier_uid, item_specs) in enumerate(
                sales_plan, start=1
            ):
                sale_dt = now - timedelta(days=days_ago, hours=s_idx % 5)
                sale = Sale(
                    merchant_id=merchant.id,
                    sale_number=f"V-2026-{1000 + s_idx}",
                    cashier_id=cashier_uid,
                    customer_name=cust_name,
                    subtotal=Decimal("0.00"),
                    discount_amount=Decimal("0.00"),
                    total_amount=Decimal("0.00"),
                    status=SaleStatus.PAID,
                    review_token=f"PC-REV-{1000 + s_idx}",
                    paid_at=sale_dt,
                    created_at=sale_dt,
                    updated_at=sale_dt,
                )
                db.add(sale)
                await db.flush()

                total = Decimal("0.00")
                for prod_i, qty_int in item_specs:
                    mp_row = merchant_prods[prod_i % len(merchant_prods)]
                    unit_p = mp_row.sale_price or Decimal("10000.00")
                    cost_p = mp_row.cost_price or (unit_p * Decimal("0.70"))
                    qty_dec = Decimal(str(qty_int))
                    line_tot = (unit_p * qty_dec).quantize(Decimal("0.01"))
                    total += line_tot
                    # Nombre del maestro
                    master_obj = master_prods[prod_i % len(master_prods)]
                    db.add(
                        SaleItem(
                            sale_id=sale.id,
                            item_kind=ItemKind.PRODUCT,
                            merchant_product_id=mp_row.id,
                            item_name_snapshot=master_obj.name,
                            qty=qty_dec,
                            unit_price=unit_p,
                            cost_snapshot=cost_p,
                            line_total=line_tot,
                        )
                    )
                    db.add(
                        StockMovement(
                            merchant_id=merchant.id,
                            merchant_product_id=mp_row.id,
                            movement_type=StockMovementType.OUT_SALE,
                            qty_delta=-qty_dec,
                            balance_after=mp_row.stock_qty,
                            reference_type=StockReferenceType.SALE,
                            reference_id=sale.id,
                            notes=f"Venta {sale.sale_number}",
                            created_by=cashier_uid,
                        )
                    )

                sale.subtotal = total
                sale.total_amount = total
                db.add(
                    SalePayment(
                        merchant_id=merchant.id,
                        sale_id=sale.id,
                        method=p_method,
                        amount=total,
                        status=PaymentStatus.APPROVED,
                        mp_external_reference=(
                            f"MP-PC-{sale.sale_number}"
                            if p_method != PaymentMethod.CASH
                            else None
                        ),
                        confirmed_at=sale_dt,
                        created_at=sale_dt,
                        updated_at=sale_dt,
                    )
                )
                created_sales.append(sale)

        # 12. Presupuestos (3 presupuestos activos)
        existing_quotes = (
            await db.execute(select(Quote).where(Quote.merchant_id == merchant.id))
        ).scalars().all()
        if not existing_quotes and merchant_prods:
            quote_defs = [
                ("P-2026-0101", "Ing. Roberto Paz", "+5492994112233", QuoteStatus.SENT, 0, 5),
                (
                    "P-2026-0102",
                    "Consorcio Edificio Belgrano",
                    "+5492994556677",
                    QuoteStatus.SENT,
                    2,
                    3,
                ),
                ("P-2026-0103", "Laura Domínguez", "+5492994889900", QuoteStatus.DRAFT, 4, 2),
            ]
            for q_num, c_name, c_phone, q_status, prod_i, qty_int in quote_defs:
                mp_row = merchant_prods[prod_i % len(merchant_prods)]
                master_obj = master_prods[prod_i % len(master_prods)]
                unit_p = mp_row.sale_price or Decimal("12000.00")
                qty_dec = Decimal(str(qty_int))
                tot = (unit_p * qty_dec).quantize(Decimal("0.01"))
                q = Quote(
                    merchant_id=merchant.id,
                    quote_number=q_num,
                    customer_name=c_name,
                    customer_phone=c_phone,
                    subtotal=tot,
                    discount_amount=Decimal("0.00"),
                    total_amount=tot,
                    valid_until=date.today() + timedelta(days=10),
                    status=q_status,
                    notes="Precios válidos por 10 días. Retiro en Av. Olascoaga 640.",
                    created_by=supervisor.id,
                )
                db.add(q)
                await db.flush()
                db.add(
                    QuoteItem(
                        quote_id=q.id,
                        item_kind=ItemKind.PRODUCT,
                        merchant_product_id=mp_row.id,
                        item_name_snapshot=master_obj.name,
                        qty=qty_dec,
                        unit_price=unit_p,
                        line_total=tot,
                    )
                )

        # 13. Reseñas verificadas
        existing_reviews = (
            await db.execute(select(Review).where(Review.merchant_id == merchant.id))
        ).scalars().all()
        if not existing_reviews and len(created_sales) >= 3:
            review_defs = [
                (
                    rev_c1.id,
                    created_sales[0].id,
                    5,
                    "Excelente atención en mostrador, tenían stock y pagué con QR al instante.",
                ),
                (
                    rev_c2.id,
                    created_sales[1].id,
                    5,
                    "Muy buenos precios en Neuquén Centro y me enviaron el ticket por WhatsApp.",
                ),
                (
                    rev_c3.id,
                    created_sales[2].id,
                    4,
                    "Rápida atención y buen surtido de ferretería y pinturería.",
                ),
            ]
            for cid, sid, rating, comment in review_defs:
                db.add(
                    Review(
                        merchant_id=merchant.id,
                        consumer_id=cid,
                        sale_id=sid,
                        rating=rating,
                        comment=comment,
                        is_verified_purchase=True,
                        status=ReviewStatus.PUBLISHED,
                    )
                )

        await db.commit()
        print(
            f"Seed PruebaComercio OK -> merchant_id={merchant.id}, "
            f"rubros={len(chosen_rubro_ids)}, productos={len(merchant_prods)}, "
            f"servicios={len(merchant_svcs)}, ventas={len(created_sales)}"
        )


if __name__ == "__main__":
    asyncio.run(seed_prueba_comercio())
