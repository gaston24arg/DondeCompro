from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from geoalchemy2 import Geometry
from sqlalchemy import cast, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import hash_password
from app.modules.auth.models import MerchantUser, User
from app.modules.catalog.models import Rubro
from app.modules.catalog.schemas import RubroOut
from app.modules.inventory.models import MerchantProduct, MerchantService
from app.modules.merchants.models import Merchant, MerchantHour, MerchantRubro
from app.modules.merchants.schemas import (
    MerchantCreate,
    MerchantHourIn,
    MerchantHourOut,
    MerchantOut,
    MerchantPublicProfileOut,
    MerchantUpdate,
    PublicProductOfferingOut,
    PublicServiceOfferingOut,
    StaffCreateRequest,
    StaffListResponse,
    StaffMemberOut,
    StaffUpdateRequest,
)
from app.modules.subscriptions.models import MerchantSubscription, SubscriptionPlan
from app.shared.enums import (
    AuthProvider,
    GlobalRole,
    MerchantApprovalStatus,
    MerchantRole,
    OperatingMode,
    ServicePriceType,
    SubscriptionStatus,
)
from app.shared.geo import make_geography_point
from app.shared.utils import build_whatsapp_url, compute_open_status, slugify


async def _extract_lat_lon(db: AsyncSession, merchant_id: UUID) -> tuple[float, float]:
    geom = cast(Merchant.location, Geometry)
    row = (
        await db.execute(select(func.ST_Y(geom), func.ST_X(geom)).where(Merchant.id == merchant_id))
    ).one()
    return float(row[0]), float(row[1])


async def serialize_merchant(
    db: AsyncSession, merchant: Merchant, my_role: MerchantRole | None = None
) -> MerchantOut:
    lat, lon = await _extract_lat_lon(db, merchant.id)
    stmt = (
        select(Merchant)
        .options(
            selectinload(Merchant.hours),
            selectinload(Merchant.special_hours),
            selectinload(Merchant.rubro_links).selectinload(MerchantRubro.rubro),
        )
        .where(Merchant.id == merchant.id)
    )
    loaded = (await db.execute(stmt)).scalar_one()
    is_open, today_slots = compute_open_status(loaded.hours, loaded.special_hours)
    rubros_out = [
        RubroOut.model_validate(link.rubro)
        for link in loaded.rubro_links
        if link.rubro is not None and link.rubro.is_active
    ]
    rubros_out.sort(key=lambda r: r.name)

    return MerchantOut(
        id=loaded.id,
        business_name=loaded.business_name,
        display_name=loaded.display_name,
        invoice_business_name=loaded.invoice_business_name,
        storefront_image_url=loaded.storefront_image_url,
        logo_image_url=loaded.logo_image_url,
        slug=loaded.slug,
        tax_id=loaded.tax_id,
        description=loaded.description,
        address_text=loaded.address_text,
        city=loaded.city,
        province=loaded.province,
        latitude=lat,
        longitude=lon,
        whatsapp_number=loaded.whatsapp_number,
        whatsapp_url=build_whatsapp_url(
            loaded.whatsapp_number,
            f"Hola {loaded.business_name}, los contacto desde DondeCompro.",
        ),
        operating_mode=loaded.operating_mode,
        business_activity=loaded.business_activity,
        show_prices=loaded.show_prices,
        rating_avg=loaded.rating_avg,
        review_count=loaded.review_count,
        is_verified=loaded.is_verified,
        is_active=loaded.is_active,
        activo=loaded.activo,
        en_funcionamiento=loaded.en_funcionamiento,
        approval_status=loaded.approval_status,
        vendedor_can_see_daily_earnings=loaded.vendedor_can_see_daily_earnings,
        vendedor_can_see_monthly_earnings=loaded.vendedor_can_see_monthly_earnings,
        my_role=my_role,
        is_open_now=is_open,
        today_hours=today_slots,
        rubros=rubros_out,
        hours=[
            MerchantHourOut.model_validate(h)
            for h in sorted(loaded.hours, key=lambda x: (x.day_of_week, str(x.open_time or "")))
        ],
    )


async def create_merchant(db: AsyncSession, user: User, data: MerchantCreate) -> MerchantOut:
    if user.global_role not in (GlobalRole.MERCHANT, GlobalRole.GLOBAL_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo usuarios con rol MERCHANT o GLOBAL_ADMIN pueden registrar comercios.",
        )

    base_slug = slugify(data.business_name)
    slug = base_slug
    exists = (await db.execute(select(Merchant).where(Merchant.slug == slug))).scalar_one_or_none()
    if exists is not None:
        slug = f"{base_slug}-{str(uuid4())[:6]}"

    merchant = Merchant(
        business_name=data.business_name.strip(),
        display_name=data.display_name.strip().upper() if data.display_name else None,
        invoice_business_name=(
            data.invoice_business_name.strip().upper() if data.invoice_business_name else None
        ),
        slug=slug,
        tax_id=data.tax_id,
        description=data.description,
        address_text=data.address_text.strip(),
        city=data.city.strip(),
        province=data.province.strip(),
        location=make_geography_point(data.latitude, data.longitude),
        whatsapp_number=data.whatsapp_number.strip(),
        operating_mode=data.operating_mode,
        business_activity=data.business_activity,
        show_prices=data.show_prices,
        is_active=True,
        activo=True,
        en_funcionamiento=False,
        approval_status=MerchantApprovalStatus.PENDING_APPROVAL,
    )
    db.add(merchant)
    await db.flush()

    db.add(
        MerchantUser(
            merchant_id=merchant.id,
            user_id=user.id,
            role=MerchantRole.OWNER,
            is_active=True,
        )
    )

    for h in data.hours:
        db.add(
            MerchantHour(
                merchant_id=merchant.id,
                day_of_week=h.day_of_week,
                open_time=None if h.is_closed else h.open_time,
                close_time=None if h.is_closed else h.close_time,
                is_closed=h.is_closed,
            )
        )

    if data.rubro_ids:
        valid_rubro_ids = set(
            (await db.execute(select(Rubro.id).where(Rubro.id.in_(set(data.rubro_ids)))))
            .scalars()
            .all()
        )
        for rid in valid_rubro_ids:
            db.add(MerchantRubro(merchant_id=merchant.id, rubro_id=rid))

    # Asignar suscripción inicial (TRIAL 30 días en el plan acorde al modo)
    target_plan_code = (
        "POS_FULL" if data.operating_mode == OperatingMode.POS_FULL else "FREE_DIRECTORY"
    )
    plan = (
        await db.execute(select(SubscriptionPlan).where(SubscriptionPlan.code == target_plan_code))
    ).scalar_one_or_none()
    if plan is not None:
        now = datetime.now(UTC)
        db.add(
            MerchantSubscription(
                merchant_id=merchant.id,
                plan_id=plan.id,
                status=SubscriptionStatus.TRIAL
                if data.operating_mode == OperatingMode.POS_FULL
                else SubscriptionStatus.ACTIVE,
                current_period_start=now,
                current_period_end=now + timedelta(days=30),
                auto_renew=True,
            )
        )

    await db.commit()
    return await serialize_merchant(db, merchant)


async def list_user_merchants(db: AsyncSession, user_id: UUID) -> list[MerchantOut]:
    stmt = (
        select(Merchant, MerchantUser.role)
        .join(MerchantUser, MerchantUser.merchant_id == Merchant.id)
        .where(
            MerchantUser.user_id == user_id,
            MerchantUser.is_active.is_(True),
            Merchant.activo.is_(True),
        )
        .order_by(Merchant.business_name.asc())
    )
    rows = (await db.execute(stmt)).all()
    return [await serialize_merchant(db, m, my_role=role) for m, role in rows]


async def update_merchant(
    db: AsyncSession, merchant: Merchant, data: MerchantUpdate
) -> MerchantOut:
    updates = data.model_dump(exclude_unset=True)
    rubro_ids = updates.pop("rubro_ids", None)
    lat = updates.pop("latitude", None)
    lon = updates.pop("longitude", None)
    if (lat is None) != (lon is None):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Para actualizar ubicación debés enviar latitude y longitude juntos.",
        )
    if lat is not None and lon is not None:
        merchant.location = make_geography_point(lat, lon)

    for field, value in updates.items():
        setattr(merchant, field, value)

    if rubro_ids is not None:
        await db.execute(delete(MerchantRubro).where(MerchantRubro.merchant_id == merchant.id))
        if rubro_ids:
            valid_ids = set(
                (await db.execute(select(Rubro.id).where(Rubro.id.in_(set(rubro_ids)))))
                .scalars()
                .all()
            )
            for rid in valid_ids:
                db.add(MerchantRubro(merchant_id=merchant.id, rubro_id=rid))

    await db.commit()
    return await serialize_merchant(db, merchant)


async def replace_merchant_rubros(
    db: AsyncSession, merchant: Merchant, rubro_ids: list[UUID]
) -> MerchantOut:
    await db.execute(delete(MerchantRubro).where(MerchantRubro.merchant_id == merchant.id))
    if rubro_ids:
        valid_ids = set(
            (await db.execute(select(Rubro.id).where(Rubro.id.in_(set(rubro_ids)))))
            .scalars()
            .all()
        )
        for rid in valid_ids:
            db.add(MerchantRubro(merchant_id=merchant.id, rubro_id=rid))
    await db.commit()
    return await serialize_merchant(db, merchant)


async def replace_merchant_hours(
    db: AsyncSession, merchant: Merchant, hours: list[MerchantHourIn]
) -> MerchantOut:
    await db.execute(delete(MerchantHour).where(MerchantHour.merchant_id == merchant.id))
    for h in hours:
        db.add(
            MerchantHour(
                merchant_id=merchant.id,
                day_of_week=h.day_of_week,
                open_time=None if h.is_closed else h.open_time,
                close_time=None if h.is_closed else h.close_time,
                is_closed=h.is_closed,
            )
        )
    await db.commit()
    return await serialize_merchant(db, merchant)


async def get_public_merchant_profile(
    db: AsyncSession, merchant_id: UUID
) -> MerchantPublicProfileOut:
    merchant = (
        await db.execute(
            select(Merchant).where(
                Merchant.id == merchant_id,
                Merchant.is_active.is_(True),
                Merchant.activo.is_(True),
                Merchant.en_funcionamiento.is_(True),
                Merchant.approval_status == MerchantApprovalStatus.APPROVED,
            )
        )
    ).scalar_one_or_none()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comercio no encontrado.")

    merchant_out = await serialize_merchant(db, merchant)

    prod_rows = (
        (
            await db.execute(
                select(MerchantProduct)
                .options(selectinload(MerchantProduct.master_product))
                .where(
                    MerchantProduct.merchant_id == merchant.id,
                    MerchantProduct.is_available.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )

    products: list[PublicProductOfferingOut] = []
    for mp in prod_rows:
        in_stock = (not mp.track_stock) or (mp.stock_qty > 0)
        can_show_price = (
            mp.show_price_override if mp.show_price_override is not None else merchant.show_prices
        ) and (mp.sale_price is not None)
        products.append(
            PublicProductOfferingOut(
                merchant_product_id=mp.id,
                master_product_id=mp.master_product_id,
                name=mp.master_product.name,
                brand=mp.master_product.brand,
                unit_measure=mp.master_product.unit_measure.value,
                visible_price=mp.sale_price if can_show_price else None,
                currency=mp.currency,
                price_on_request=not can_show_price,
                in_stock=in_stock,
            )
        )

    svc_rows = (
        (
            await db.execute(
                select(MerchantService)
                .options(selectinload(MerchantService.master_service))
                .where(
                    MerchantService.merchant_id == merchant.id,
                    MerchantService.is_available.is_(True),
                )
            )
        )
        .scalars()
        .all()
    )

    services: list[PublicServiceOfferingOut] = []
    for ms in svc_rows:
        can_show_price = (
            (ms.show_price_override if ms.show_price_override is not None else merchant.show_prices)
            and ms.price_type != ServicePriceType.QUOTE_ONLY
            and ms.price is not None
        )
        services.append(
            PublicServiceOfferingOut(
                merchant_service_id=ms.id,
                master_service_id=ms.master_service_id,
                name=ms.master_service.name,
                billing_unit=ms.master_service.billing_unit.value,
                price_type=ms.price_type,
                visible_price=ms.price if can_show_price else None,
                currency=ms.currency,
                price_on_request=not can_show_price,
                duration_minutes=ms.duration_minutes or ms.master_service.default_duration_minutes,
                offers_home_service=ms.offers_home_service,
                merchant_notes=ms.merchant_notes,
            )
        )

    return MerchantPublicProfileOut(
        merchant=merchant_out,
        products=products,
        services=services,
    )


# --- Gestión de Sub-usuarios del Comercio (Máx. 6 total: 1 Supervisor + hasta 5 Vendedores) ---
MAX_SUBUSERS = 6
MAX_SUPERVISORS = 1


async def list_staff_members(db: AsyncSession, merchant_id: UUID) -> StaffListResponse:
    stmt = (
        select(MerchantUser, User)
        .join(User, User.id == MerchantUser.user_id)
        .where(
            MerchantUser.merchant_id == merchant_id,
            MerchantUser.role != MerchantRole.OWNER,
        )
        .order_by(MerchantUser.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    members = [
        StaffMemberOut(
            id=mu.id,
            user_id=u.id,
            full_name=u.full_name,
            email=u.email,
            phone=u.phone,
            role=mu.role,
            is_active=mu.is_active,
            created_at=mu.created_at,
        )
        for mu, u in rows
    ]
    used_subusers = sum(1 for m in members if m.is_active)
    used_supervisors = sum(
        1
        for m in members
        if m.is_active and m.role in (MerchantRole.SUPERVISOR, MerchantRole.MANAGER)
    )
    return StaffListResponse(
        max_subusers=MAX_SUBUSERS,
        max_supervisors=MAX_SUPERVISORS,
        used_subusers=used_subusers,
        used_supervisors=used_supervisors,
        members=members,
    )


async def create_staff_member(
    db: AsyncSession, merchant_id: UUID, data: StaffCreateRequest
) -> StaffMemberOut:
    current_staff = await list_staff_members(db, merchant_id)
    if current_staff.used_subusers >= MAX_SUBUSERS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Alcanzaste el límite máximo de {MAX_SUBUSERS} sub-usuarios activos por comercio."
            ),
        )
    if data.role == MerchantRole.SUPERVISOR and current_staff.used_supervisors >= MAX_SUPERVISORS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se permite 1 sub-usuario con perfil Supervisor por comercio.",
        )

    email = data.email.lower()
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if user is None:
        user = User(
            email=email,
            password_hash=hash_password(data.password),
            full_name=data.full_name.strip(),
            phone=data.phone,
            global_role=GlobalRole.MERCHANT,
            auth_provider=AuthProvider.LOCAL,
            email_verified=True,
            is_active=True,
        )
        db.add(user)
        await db.flush()
    else:
        existing_link = (
            await db.execute(
                select(MerchantUser).where(
                    MerchantUser.merchant_id == merchant_id,
                    MerchantUser.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if existing_link is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ese usuario ya forma parte del equipo de este comercio.",
            )

    mu = MerchantUser(
        merchant_id=merchant_id,
        user_id=user.id,
        role=data.role,
        is_active=True,
    )
    db.add(mu)
    await db.commit()
    await db.refresh(mu)

    return StaffMemberOut(
        id=mu.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role=mu.role,
        is_active=mu.is_active,
        created_at=mu.created_at,
    )


async def update_staff_member(
    db: AsyncSession, merchant_id: UUID, member_id: UUID, data: StaffUpdateRequest
) -> StaffMemberOut:
    row = (
        await db.execute(
            select(MerchantUser, User)
            .join(User, User.id == MerchantUser.user_id)
            .where(
                MerchantUser.id == member_id,
                MerchantUser.merchant_id == merchant_id,
                MerchantUser.role != MerchantRole.OWNER,
            )
        )
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sub-usuario no encontrado."
        )

    mu, user = row
    current_staff = await list_staff_members(db, merchant_id)

    target_active = data.is_active if data.is_active is not None else mu.is_active
    target_role = data.role if data.role is not None else mu.role

    # Validar cupo total si se reactiva
    if target_active and not mu.is_active and current_staff.used_subusers >= MAX_SUBUSERS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Ya tenés {MAX_SUBUSERS} sub-usuarios activos.",
        )

    # Validar cupo de 1 Supervisor
    was_supervisor = mu.is_active and mu.role in (MerchantRole.SUPERVISOR, MerchantRole.MANAGER)
    becomes_supervisor = target_active and target_role == MerchantRole.SUPERVISOR
    if (
        becomes_supervisor
        and not was_supervisor
        and current_staff.used_supervisors >= MAX_SUPERVISORS
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Solo se permite 1 sub-usuario con perfil Supervisor por comercio.",
        )

    mu.role = target_role
    mu.is_active = target_active
    await db.commit()
    await db.refresh(mu)

    return StaffMemberOut(
        id=mu.id,
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        phone=user.phone,
        role=mu.role,
        is_active=mu.is_active,
        created_at=mu.created_at,
    )


async def delete_staff_member(db: AsyncSession, merchant_id: UUID, member_id: UUID) -> None:
    mu = (
        await db.execute(
            select(MerchantUser).where(
                MerchantUser.id == member_id,
                MerchantUser.merchant_id == merchant_id,
                MerchantUser.role != MerchantRole.OWNER,
            )
        )
    ).scalar_one_or_none()
    if mu is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Sub-usuario no encontrado."
        )
    await db.delete(mu)
    await db.commit()
