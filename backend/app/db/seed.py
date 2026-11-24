"""Seed idempotente de desarrollo: planes, Admin, catálogo maestro y comercios en Neuquén."""

import asyncio
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import select

import app.db.models_registry  # noqa: F401
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.modules.auth.models import MerchantUser, User
from app.modules.catalog.models import Category, MasterProduct, MasterService
from app.modules.inventory.models import MerchantProduct, MerchantService
from app.modules.merchants.models import Merchant, MerchantHour
from app.modules.reviews.models import Review
from app.modules.subscriptions.models import MerchantSubscription, SubscriptionPlan
from app.shared.enums import (
    CatalogStatus,
    CategoryScope,
    GlobalRole,
    MerchantApprovalStatus,
    MerchantRole,
    OperatingMode,
    ReviewStatus,
    ServiceBillingUnit,
    ServicePriceType,
    SubscriptionStatus,
    UnitMeasure,
)
from app.shared.geo import make_geography_point


async def seed() -> None:
    async with AsyncSessionLocal() as db:
        # 1. Planes SaaS
        plans_data = [
            {
                "code": "FREE_DIRECTORY",
                "name": "Directorio Inicial",
                "monthly_price": Decimal("0.00"),
                "allowed_mode": OperatingMode.DIRECTORY,
                "features": {
                    "max_products": 50,
                    "max_services": 20,
                    "enable_pos": False,
                    "enable_quotes": False,
                    "enable_mp": False,
                    "max_staff": 1,
                },
            },
            {
                "code": "PRO_DIRECTORY",
                "name": "Directorio Pro",
                "monthly_price": Decimal("14990.00"),
                "allowed_mode": OperatingMode.DIRECTORY,
                "features": {
                    "max_products": 1000,
                    "max_services": 200,
                    "enable_pos": False,
                    "enable_quotes": True,
                    "enable_mp": False,
                    "max_staff": 3,
                },
            },
            {
                "code": "POS_FULL",
                "name": "Stock, Ventas y Mercado Pago",
                "monthly_price": Decimal("34990.00"),
                "allowed_mode": OperatingMode.POS_FULL,
                "features": {
                    "max_products": 10000,
                    "max_services": 1000,
                    "enable_pos": True,
                    "enable_quotes": True,
                    "enable_mp": True,
                    "max_staff": 10,
                },
            },
        ]
        plan_map: dict[str, SubscriptionPlan] = {}
        for plan_cfg in plans_data:
            plan = (
                await db.execute(
                    select(SubscriptionPlan).where(SubscriptionPlan.code == plan_cfg["code"])
                )
            ).scalar_one_or_none()
            if plan is None:
                plan = SubscriptionPlan(**plan_cfg)
                db.add(plan)
                await db.flush()
            plan_map[plan.code] = plan

        # 2. Usuarios base (Admin Global + Comercio Demo Neuquén + Consumidor Demo Neuquén)
        admin = (
            await db.execute(select(User).where(User.email == settings.SEED_ADMIN_EMAIL.lower()))
        ).scalar_one_or_none()
        if admin is None:
            admin = User(
                email=settings.SEED_ADMIN_EMAIL.lower(),
                password_hash=hash_password(settings.SEED_ADMIN_PASSWORD),
                full_name="Administrador Global",
                global_role=GlobalRole.GLOBAL_ADMIN,
                email_verified=True,
                is_active=True,
            )
            db.add(admin)

        demo_owner = (
            await db.execute(select(User).where(User.email == "comercio.nqn@dondecompro.app"))
        ).scalar_one_or_none()
        if demo_owner is None:
            demo_owner = User(
                email="comercio.nqn@dondecompro.app",
                password_hash=hash_password("Neuquen1234!"),
                full_name="Roberto Patagonia",
                phone="+5492994551000",
                global_role=GlobalRole.MERCHANT,
                email_verified=True,
                is_active=True,
            )
            db.add(demo_owner)
            await db.flush()

        demo_consumer = (
            await db.execute(select(User).where(User.email == "vecino.nqn@dondecompro.app"))
        ).scalar_one_or_none()
        if demo_consumer is None:
            demo_consumer = User(
                email="vecino.nqn@dondecompro.app",
                password_hash=hash_password("Neuquen1234!"),
                full_name="Lucía Neuquén",
                phone="+5492995123456",
                global_role=GlobalRole.CONSUMER,
                email_verified=True,
                is_active=True,
            )
            db.add(demo_consumer)
            await db.flush()

        # 3. Categorías iniciales (separadas por scope PRODUCT / SERVICE)
        cat_ferreteria = (
            await db.execute(select(Category).where(Category.slug == "ferreteria-construccion"))
        ).scalar_one_or_none()
        if cat_ferreteria is None:
            cat_ferreteria = Category(
                scope=CategoryScope.PRODUCT,
                name="Ferretería y Construcción",
                slug="ferreteria-construccion",
                icon="hammer",
            )
            db.add(cat_ferreteria)
            await db.flush()

        cat_servicios_hogar = (
            await db.execute(select(Category).where(Category.slug == "servicios-hogar"))
        ).scalar_one_or_none()
        if cat_servicios_hogar is None:
            cat_servicios_hogar = Category(
                scope=CategoryScope.SERVICE,
                name="Servicios para el Hogar",
                slug="servicios-hogar",
                icon="wrench",
            )
            db.add(cat_servicios_hogar)
            await db.flush()

        # 4. Productos Maestros de ejemplo
        sample_products = [
            {
                "name": "Cemento Portland 50kg",
                "brand": "Loma Negra",
                "unit_measure": UnitMeasure.UNIT,
                "synonyms": ["bolsa de cemento", "cemento 50 kg", "portland"],
                "ean_barcode": "7790001000011",
            },
            {
                "name": "Cal Hidratada 25kg",
                "brand": "El Milagro",
                "unit_measure": UnitMeasure.UNIT,
                "synonyms": ["bolsa de cal", "cal comun", "cal albanileria"],
                "ean_barcode": "7790001000028",
            },
            {
                "name": "Pintura Látex Interior 20L Blanco",
                "brand": "Alba",
                "unit_measure": UnitMeasure.UNIT,
                "synonyms": ["latex blanco", "pintura pared", "balde pintura 20 litros"],
                "ean_barcode": "7790001000035",
            },
            {
                "name": "Taladro Percutor 13mm 750W",
                "brand": "Bosch",
                "unit_measure": UnitMeasure.UNIT,
                "synonyms": ["taladro", "agujereadora", "percutor"],
                "ean_barcode": "7790001000042",
            },
        ]
        prod_map: dict[str, MasterProduct] = {}
        for prod in sample_products:
            obj = (
                await db.execute(
                    select(MasterProduct).where(MasterProduct.ean_barcode == prod["ean_barcode"])
                )
            ).scalar_one_or_none()
            if obj is None:
                obj = MasterProduct(
                    category_id=cat_ferreteria.id,
                    status=CatalogStatus.ACTIVE,
                    **prod,
                )
                db.add(obj)
                await db.flush()
            prod_map[prod["ean_barcode"]] = obj

        # 5. Servicios Maestros de ejemplo
        sample_services = [
            {
                "name": "Instalación de Aire Acondicionado Split",
                "description": "Colocación y puesta en marcha de equipo split.",
                "billing_unit": ServiceBillingUnit.FIXED,
                "default_duration_minutes": 180,
                "is_home_service_eligible": True,
                "synonyms": ["colocacion aire acondicionado", "instalar split", "tecnico aire"],
            },
            {
                "name": "Reparación Eléctrica Domiciliaria",
                "description": "Diagnóstico y reparación de tableros, tomas y circuitos.",
                "billing_unit": ServiceBillingUnit.VISIT,
                "default_duration_minutes": 60,
                "is_home_service_eligible": True,
                "synonyms": ["electricista", "cortocircuito", "tablero electrico"],
            },
            {
                "name": "Plomería y Destapaciones",
                "description": "Reparación de pérdidas, grifería y cañerías domiciliarias.",
                "billing_unit": ServiceBillingUnit.VISIT,
                "default_duration_minutes": 60,
                "is_home_service_eligible": True,
                "synonyms": ["plomero", "canerias", "destapacion", "perdida de agua"],
            },
        ]
        svc_map: dict[str, MasterService] = {}
        for svc in sample_services:
            obj = (
                await db.execute(select(MasterService).where(MasterService.name == svc["name"]))
            ).scalar_one_or_none()
            if obj is None:
                obj = MasterService(
                    category_id=cat_servicios_hogar.id,
                    status=CatalogStatus.ACTIVE,
                    **svc,
                )
                db.add(obj)
                await db.flush()
            svc_map[svc["name"]] = obj

        # 6. Comercios de prueba en Neuquén Capital (CP 8300)
        nqn_merchants = [
            {
                "slug": "corralon-alto-valle-nqn",
                "business_name": "Corralón Alto Valle",
                "address_text": "Av. Argentina 480 (CP 8300)",
                "city": "Neuquén",
                "province": "Neuquén",
                "lat": -38.9502,
                "lon": -68.0595,
                "whatsapp_number": "+5492994551001",
                "operating_mode": OperatingMode.POS_FULL,
                "show_prices": True,
                "rating_avg": Decimal("4.80"),
                "review_count": 1,
                "products": [
                    ("7790001000011", Decimal("13500.00"), Decimal("80.000")),
                    ("7790001000028", Decimal("8200.00"), Decimal("45.000")),
                    ("7790001000035", Decimal("68500.00"), Decimal("18.000")),
                ],
                "services": [
                    (
                        "Instalación de Aire Acondicionado Split",
                        Decimal("95000.00"),
                        ServicePriceType.FROM,
                    ),
                ],
                "review": (
                    5,
                    "Excelente atención en el centro de Neuquén, tenían cemento y cal en stock.",
                ),
            },
            {
                "slug": "ferreteria-olascoaga-nqn",
                "business_name": "Ferretería y Servicios Olascoaga",
                "address_text": "Av. Olascoaga 720 (CP 8300)",
                "city": "Neuquén",
                "province": "Neuquén",
                "lat": -38.9585,
                "lon": -68.0608,
                "whatsapp_number": "+5492994551002",
                "operating_mode": OperatingMode.DIRECTORY,
                "show_prices": False,  # Muestra disponibilidad y WhatsApp para consultar precio
                "rating_avg": Decimal("4.60"),
                "review_count": 1,
                "products": [
                    ("7790001000011", Decimal("13100.00"), Decimal("0.000")),
                    ("7790001000028", Decimal("7900.00"), Decimal("0.000")),
                    ("7790001000042", Decimal("115000.00"), Decimal("0.000")),
                ],
                "services": [
                    ("Reparación Eléctrica Domiciliaria", None, ServicePriceType.QUOTE_ONLY),
                    ("Plomería y Destapaciones", None, ServicePriceType.QUOTE_ONLY),
                ],
                "review": (
                    5,
                    "Respondieron rapidísimo por WhatsApp y el electricista vino el mismo día.",
                ),
            },
            {
                "slug": "pintureria-santa-genoveva-nqn",
                "business_name": "Pinturería y Obra Santa Genoveva",
                "address_text": "Alberdi 1150, Santa Genoveva (CP 8300)",
                "city": "Neuquén",
                "province": "Neuquén",
                "lat": -38.9445,
                "lon": -68.0468,
                "whatsapp_number": "+5492994551003",
                "operating_mode": OperatingMode.POS_FULL,
                "show_prices": True,
                "rating_avg": Decimal("4.30"),
                "review_count": 1,
                "products": [
                    ("7790001000035", Decimal("64900.00"), Decimal("30.000")),
                    ("7790001000042", Decimal("112000.00"), Decimal("10.000")),
                ],
                "services": [
                    (
                        "Instalación de Aire Acondicionado Split",
                        Decimal("92000.00"),
                        ServicePriceType.FIXED,
                    ),
                    (
                        "Reparación Eléctrica Domiciliaria",
                        Decimal("28000.00"),
                        ServicePriceType.FROM,
                    ),
                ],
                "review": (4, "Buenos precios en pintura látex y aceptan QR de Mercado Pago."),
            },
        ]

        now = datetime.now(UTC)
        for cfg in nqn_merchants:
            existing_m = (
                await db.execute(select(Merchant).where(Merchant.slug == cfg["slug"]))
            ).scalar_one_or_none()
            if existing_m is not None:
                continue

            m = Merchant(
                business_name=cfg["business_name"],
                slug=cfg["slug"],
                address_text=cfg["address_text"],
                city=cfg["city"],
                province=cfg["province"],
                location=make_geography_point(cfg["lat"], cfg["lon"]),
                whatsapp_number=cfg["whatsapp_number"],
                operating_mode=cfg["operating_mode"],
                show_prices=cfg["show_prices"],
                rating_avg=cfg["rating_avg"],
                review_count=cfg["review_count"],
                is_verified=True,
                is_active=True,
                activo=True,
                en_funcionamiento=True,
                approval_status=MerchantApprovalStatus.APPROVED,
            )
            db.add(m)
            await db.flush()

            db.add(
                MerchantUser(
                    merchant_id=m.id,
                    user_id=demo_owner.id,
                    role=MerchantRole.OWNER,
                    is_active=True,
                )
            )

            # Horario cortado típico de Neuquén (Lun-Vie 08:30-13 y 16-20:30, Sáb 09-13:30)
            for dow in range(0, 5):
                db.add(
                    MerchantHour(
                        merchant_id=m.id,
                        day_of_week=dow,
                        open_time=time(8, 30),
                        close_time=time(13, 0),
                    )
                )
                db.add(
                    MerchantHour(
                        merchant_id=m.id,
                        day_of_week=dow,
                        open_time=time(16, 0),
                        close_time=time(20, 30),
                    )
                )
            db.add(
                MerchantHour(
                    merchant_id=m.id,
                    day_of_week=5,
                    open_time=time(9, 0),
                    close_time=time(13, 30),
                )
            )

            plan_code = (
                "POS_FULL" if cfg["operating_mode"] == OperatingMode.POS_FULL else "FREE_DIRECTORY"
            )
            db.add(
                MerchantSubscription(
                    merchant_id=m.id,
                    plan_id=plan_map[plan_code].id,
                    status=SubscriptionStatus.ACTIVE,
                    current_period_start=now,
                    current_period_end=now + timedelta(days=30),
                    auto_renew=True,
                )
            )

            track_stock = cfg["operating_mode"] == OperatingMode.POS_FULL
            for ean, price, qty in cfg["products"]:
                db.add(
                    MerchantProduct(
                        merchant_id=m.id,
                        master_product_id=prod_map[ean].id,
                        sale_price=price,
                        stock_qty=qty,
                        track_stock=track_stock,
                        is_available=True,
                    )
                )

            for svc_name, price, p_type in cfg["services"]:
                db.add(
                    MerchantService(
                        merchant_id=m.id,
                        master_service_id=svc_map[svc_name].id,
                        price=price,
                        price_type=p_type,
                        offers_home_service=True,
                        is_available=True,
                    )
                )

            rating, comment = cfg["review"]
            db.add(
                Review(
                    merchant_id=m.id,
                    consumer_id=demo_consumer.id,
                    rating=rating,
                    comment=comment,
                    is_verified_purchase=True,
                    status=ReviewStatus.PUBLISHED,
                )
            )

        await db.commit()
        print("Seed inicial (Neuquén Capital CP 8300) completado correctamente.")


if __name__ == "__main__":
    asyncio.run(seed())
