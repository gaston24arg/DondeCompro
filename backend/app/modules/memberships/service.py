from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from geoalchemy2 import Geometry
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import encrypt_secret
from app.modules.auth.models import MerchantUser, User
from app.modules.memberships.models import (
    MembershipPricing,
    Membresia,
    MerchantBillingMethod,
    PlatformPayoutConfig,
)
from app.modules.memberships.schemas import (
    AdminConsumerOut,
    AdminMerchantStatusUpdate,
    AdminMerchantSummaryOut,
    AdminRecordMembershipRequest,
    MembershipPricingOut,
    MembershipPricingUpdate,
    MembresiaOut,
    MerchantBillingMethodOut,
    MerchantBillingMethodUpsert,
    MerchantPayMembershipRequest,
    PlatformPayoutAdminOut,
    PlatformPayoutPublicOut,
    PlatformPayoutUpdate,
)
from app.modules.merchants.models import Merchant
from app.shared.enums import (
    BillingMethodType,
    GlobalRole,
    MembershipBillingCycle,
    MembershipPaymentStatus,
    MerchantApprovalStatus,
    MerchantRole,
)


async def get_or_create_pricing(db: AsyncSession) -> MembershipPricing:
    row = (
        await db.execute(
            select(MembershipPricing).order_by(MembershipPricing.created_at.desc()).limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        row = MembershipPricing(
            monthly_price=Decimal("25000.00"),
            annual_price=Decimal("240000.00"),
            currency="ARS",
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    return row


async def update_pricing(
    db: AsyncSession, admin_user: User, data: MembershipPricingUpdate
) -> MembershipPricingOut:
    pricing = await get_or_create_pricing(db)
    pricing.monthly_price = data.monthly_price
    pricing.annual_price = data.annual_price
    pricing.currency = data.currency.upper()
    pricing.updated_by = admin_user.id
    await db.commit()
    await db.refresh(pricing)
    return MembershipPricingOut.model_validate(pricing)


async def _record_paid_membership(
    db: AsyncSession,
    merchant: Merchant,
    billing_cycle: MembershipBillingCycle,
    amount: Decimal,
    currency: str,
    payment_method: str,
    payment_reference: str | None,
    notes: str | None,
    recorded_by: UUID | None,
) -> MembresiaOut:
    now = datetime.now(UTC)
    days = 365 if billing_cycle == MembershipBillingCycle.ANNUAL else 30

    mem = Membresia(
        merchant_id=merchant.id,
        billing_cycle=billing_cycle,
        amount=amount,
        currency=currency,
        status=MembershipPaymentStatus.PAID,
        period_start=now,
        period_end=now + timedelta(days=days),
        payment_method=payment_method,
        payment_reference=payment_reference,
        notes=notes,
        paid_at=now,
        recorded_by=recorded_by,
    )
    db.add(mem)
    merchant.en_funcionamiento = True
    await db.commit()
    await db.refresh(mem)

    out = MembresiaOut.model_validate(mem)
    out.merchant_name = merchant.business_name
    return out


async def merchant_pay_membership(
    db: AsyncSession,
    merchant: Merchant,
    user: User,
    data: MerchantPayMembershipRequest,
) -> MembresiaOut:
    from app.core.config import settings

    pricing = await get_or_create_pricing(db)
    amount = (
        pricing.annual_price
        if data.billing_cycle == MembershipBillingCycle.ANNUAL
        else pricing.monthly_price
    )
    ref = data.payment_reference or f"MEM-{str(merchant.id)[:8].upper()}"

    # Solo en desarrollo se acredita al instante; en staging/producción queda PENDING
    # hasta que la pasarela (webhook) o el Administrador Global confirmen el cobro.
    if settings.ENVIRONMENT == "development":
        return await _record_paid_membership(
            db=db,
            merchant=merchant,
            billing_cycle=data.billing_cycle,
            amount=amount,
            currency=pricing.currency,
            payment_method=data.payment_method,
            payment_reference=ref,
            notes="Pago de membresía registrado desde Portal Comercio (dev)",
            recorded_by=user.id,
        )

    now = datetime.now(UTC)
    days = 365 if data.billing_cycle == MembershipBillingCycle.ANNUAL else 30
    mem = Membresia(
        merchant_id=merchant.id,
        billing_cycle=data.billing_cycle,
        amount=amount,
        currency=pricing.currency,
        status=MembershipPaymentStatus.PENDING,
        period_start=now,
        period_end=now + timedelta(days=days),
        payment_method=data.payment_method,
        payment_reference=ref,
        notes="Solicitud de pago pendiente de confirmación de pasarela/administrador",
        paid_at=None,
        recorded_by=user.id,
    )
    db.add(mem)
    await db.commit()
    await db.refresh(mem)

    out = MembresiaOut.model_validate(mem)
    out.merchant_name = merchant.business_name
    return out


async def list_merchant_memberships(db: AsyncSession, merchant_id: UUID) -> list[MembresiaOut]:
    stmt = (
        select(Membresia, Merchant.business_name)
        .join(Merchant, Merchant.id == Membresia.merchant_id)
        .where(Membresia.merchant_id == merchant_id)
        .order_by(Membresia.created_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    result: list[MembresiaOut] = []
    for mem, biz_name in rows:
        item = MembresiaOut.model_validate(mem)
        item.merchant_name = biz_name
        result.append(item)
    return result


# --- Servicios de Administrador Global ---
async def admin_list_merchants(
    db: AsyncSession, approval_filter: MerchantApprovalStatus | None = None
) -> list[AdminMerchantSummaryOut]:
    geom = cast(Merchant.location, Geometry)
    stmt = select(
        Merchant,
        func.ST_Y(geom).label("lat"),
        func.ST_X(geom).label("lon"),
    ).order_by(Merchant.created_at.desc())
    if approval_filter is not None:
        stmt = stmt.where(Merchant.approval_status == approval_filter)
    merchant_rows = (await db.execute(stmt)).all()

    owner_rows = (
        await db.execute(
            select(MerchantUser.merchant_id, User.full_name, User.email)
            .join(User, User.id == MerchantUser.user_id)
            .where(MerchantUser.role == MerchantRole.OWNER)
        )
    ).all()
    owner_map = {m_id: (name, email) for m_id, name, email in owner_rows}

    output: list[AdminMerchantSummaryOut] = []
    for m, lat, lon in merchant_rows:
        o_name, o_email = owner_map.get(m.id, (None, None))
        output.append(
            AdminMerchantSummaryOut(
                id=m.id,
                business_name=m.business_name,
                address_text=m.address_text,
                city=m.city,
                province=m.province,
                latitude=float(lat),
                longitude=float(lon),
                whatsapp_number=m.whatsapp_number,
                operating_mode=m.operating_mode,
                show_prices=m.show_prices,
                activo=m.activo,
                en_funcionamiento=m.en_funcionamiento,
                approval_status=m.approval_status,
                rating_avg=m.rating_avg,
                review_count=m.review_count,
                owner_name=o_name,
                owner_email=o_email,
                created_at=m.created_at,
            )
        )
    return output


async def admin_update_merchant_status(
    db: AsyncSession, merchant_id: UUID, data: AdminMerchantStatusUpdate
) -> AdminMerchantSummaryOut:
    m = (await db.execute(select(Merchant).where(Merchant.id == merchant_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comercio no encontrado.")

    if data.activo is not None:
        m.activo = data.activo
        m.is_active = data.activo
    if data.en_funcionamiento is not None:
        m.en_funcionamiento = data.en_funcionamiento
    if data.approval_status is not None:
        m.approval_status = data.approval_status
        m.is_verified = data.approval_status == MerchantApprovalStatus.APPROVED

    await db.commit()
    all_rows = await admin_list_merchants(db)
    return next(r for r in all_rows if r.id == merchant_id)


async def admin_list_consumers(db: AsyncSession) -> list[AdminConsumerOut]:
    rows = (
        (
            await db.execute(
                select(User)
                .where(User.global_role == GlobalRole.CONSUMER)
                .order_by(User.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return [AdminConsumerOut.model_validate(u) for u in rows]


async def admin_list_memberships(db: AsyncSession, limit: int = 200) -> list[MembresiaOut]:
    stmt = (
        select(Membresia, Merchant.business_name)
        .join(Merchant, Merchant.id == Membresia.merchant_id)
        .order_by(Membresia.created_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    result: list[MembresiaOut] = []
    for mem, biz_name in rows:
        item = MembresiaOut.model_validate(mem)
        item.merchant_name = biz_name
        result.append(item)
    return result


async def admin_record_membership_payment(
    db: AsyncSession, admin_user: User, req: AdminRecordMembershipRequest
) -> MembresiaOut:
    m = (
        await db.execute(select(Merchant).where(Merchant.id == req.merchant_id))
    ).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comercio no encontrado.")

    pricing = await get_or_create_pricing(db)
    amount = (
        req.amount
        if req.amount is not None
        else (
            pricing.annual_price
            if req.billing_cycle == MembershipBillingCycle.ANNUAL
            else pricing.monthly_price
        )
    )
    return await _record_paid_membership(
        db=db,
        merchant=m,
        billing_cycle=req.billing_cycle,
        amount=amount,
        currency=pricing.currency,
        payment_method=req.payment_method,
        payment_reference=req.payment_reference,
        notes=req.notes or "Pago registrado por Administrador Global",
        recorded_by=admin_user.id,
    )


# --- Cuenta Receptora del Administrador Global (PlatformPayoutConfig) ---
async def get_or_create_payout_config(db: AsyncSession) -> PlatformPayoutConfig:
    row = (
        await db.execute(
            select(PlatformPayoutConfig)
            .order_by(PlatformPayoutConfig.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        row = PlatformPayoutConfig(
            account_holder_name="DondeCompro SaaS",
            bank_name="Mercado Pago",
            alias="DONDECOMPRO.NQN",
            mp_collector_email="pagos@dondecompro.app",
            support_email="soporte@dondecompro.app",
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
    return row


async def get_payout_config_admin(db: AsyncSession) -> PlatformPayoutAdminOut:
    cfg = await get_or_create_payout_config(db)
    return PlatformPayoutAdminOut(
        id=cfg.id,
        account_holder_name=cfg.account_holder_name,
        tax_id=cfg.tax_id,
        bank_name=cfg.bank_name,
        cbu_cvu=cfg.cbu_cvu,
        alias=cfg.alias,
        mp_collector_email=cfg.mp_collector_email,
        mp_public_key=cfg.mp_public_key,
        has_mp_access_token=bool(cfg.mp_access_token_enc),
        support_email=cfg.support_email,
        updated_at=cfg.updated_at,
    )


async def get_payout_info_public(db: AsyncSession) -> PlatformPayoutPublicOut:
    cfg = await get_or_create_payout_config(db)
    return PlatformPayoutPublicOut(
        account_holder_name=cfg.account_holder_name,
        tax_id=cfg.tax_id,
        bank_name=cfg.bank_name,
        cbu_cvu=cfg.cbu_cvu,
        alias=cfg.alias,
        mp_collector_email=cfg.mp_collector_email,
        support_email=cfg.support_email,
    )


async def update_payout_config(
    db: AsyncSession, admin_user: User, data: PlatformPayoutUpdate
) -> PlatformPayoutAdminOut:
    cfg = await get_or_create_payout_config(db)
    cfg.account_holder_name = data.account_holder_name.strip()
    cfg.tax_id = data.tax_id.strip() if data.tax_id else None
    cfg.bank_name = data.bank_name.strip() if data.bank_name else None
    cfg.cbu_cvu = data.cbu_cvu.strip() if data.cbu_cvu else None
    cfg.alias = data.alias.strip() if data.alias else None
    cfg.mp_collector_email = data.mp_collector_email.strip() if data.mp_collector_email else None
    cfg.mp_public_key = data.mp_public_key.strip() if data.mp_public_key else None
    cfg.support_email = data.support_email.strip() if data.support_email else None
    if data.mp_access_token and data.mp_access_token.strip():
        cfg.mp_access_token_enc = encrypt_secret(data.mp_access_token.strip())
    cfg.updated_by = admin_user.id
    await db.commit()
    await db.refresh(cfg)
    return await get_payout_config_admin(db)


# --- Forma de Pago y Débito Automático de Membresía del Comercio ---
async def get_merchant_billing_method(
    db: AsyncSession, merchant_id: UUID
) -> MerchantBillingMethodOut | None:
    row = (
        await db.execute(
            select(MerchantBillingMethod).where(MerchantBillingMethod.merchant_id == merchant_id)
        )
    ).scalar_one_or_none()
    if row is None:
        return None
    return MerchantBillingMethodOut.model_validate(row)


async def upsert_merchant_billing_method(
    db: AsyncSession, merchant_id: UUID, data: MerchantBillingMethodUpsert
) -> MerchantBillingMethodOut:
    if data.method_type in (BillingMethodType.DEBIT_CARD, BillingMethodType.CREDIT_CARD):
        missing_card_fields = (
            not data.card_last4
            or not data.card_holder_name
            or not data.card_exp_month
            or not data.card_exp_year
        )
        if missing_card_fields:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Para tarjeta de débito o crédito debés indicar titular, "
                    "últimos 4 dígitos y vencimiento."
                ),
            )
    elif data.method_type == BillingMethodType.MERCADOPAGO_ACCOUNT:
        if not data.mp_payer_email:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Debés ingresar el email de tu cuenta de Mercado Pago "
                    "para débito automático."
                ),
            )

    row = (
        await db.execute(
            select(MerchantBillingMethod).where(MerchantBillingMethod.merchant_id == merchant_id)
        )
    ).scalar_one_or_none()

    days = 365 if data.billing_cycle == MembershipBillingCycle.ANNUAL else 30
    next_date = datetime.now(UTC) + timedelta(days=days) if data.auto_debit_enabled else None

    if row is None:
        row = MerchantBillingMethod(merchant_id=merchant_id)
        db.add(row)

    row.method_type = data.method_type
    row.auto_debit_enabled = data.auto_debit_enabled
    row.billing_cycle = data.billing_cycle
    row.status = "ACTIVE" if data.auto_debit_enabled else "PAUSED"
    row.next_billing_date = next_date

    if data.method_type in (BillingMethodType.DEBIT_CARD, BillingMethodType.CREDIT_CARD):
        row.card_brand = (data.card_brand or "Visa").strip()
        row.card_last4 = data.card_last4
        row.card_holder_name = data.card_holder_name.strip() if data.card_holder_name else None
        row.card_exp_month = data.card_exp_month
        row.card_exp_year = data.card_exp_year
        row.provider_card_token = f"tok_card_{str(merchant_id)[:8]}_{data.card_last4}"
        row.mp_payer_email = None
    else:
        row.mp_payer_email = data.mp_payer_email.strip().lower() if data.mp_payer_email else None
        row.mp_preapproval_id = f"MP-PREAPP-{str(merchant_id)[:8].upper()}"
        row.card_brand = None
        row.card_last4 = None
        row.card_holder_name = None
        row.card_exp_month = None
        row.card_exp_year = None

    await db.commit()
    await db.refresh(row)
    return MerchantBillingMethodOut.model_validate(row)


async def expire_overdue_memberships(db: AsyncSession) -> dict[str, int]:
    """Marca como EXPIRED las membresías vencidas y desactiva EnFuncionamiento si no hay otra."""
    now = datetime.now(UTC)
    overdue_rows = (
        await db.execute(
            select(Membresia).where(
                Membresia.status == MembershipPaymentStatus.PAID,
                Membresia.period_end < now,
            )
        )
    ).scalars().all()

    affected_merchant_ids: set[UUID] = set()
    for mem in overdue_rows:
        mem.status = MembershipPaymentStatus.EXPIRED
        affected_merchant_ids.add(mem.merchant_id)

    deactivated = 0
    for merchant_id in affected_merchant_ids:
        still_valid = (
            await db.execute(
                select(Membresia.id).where(
                    Membresia.merchant_id == merchant_id,
                    Membresia.status == MembershipPaymentStatus.PAID,
                    Membresia.period_end >= now,
                )
            )
        ).first()
        if still_valid is None:
            merchant = (
                await db.execute(select(Merchant).where(Merchant.id == merchant_id))
            ).scalar_one_or_none()
            if merchant is not None and merchant.en_funcionamiento:
                merchant.en_funcionamiento = False
                deactivated += 1

    await db.commit()
    return {
        "expired_memberships": len(overdue_rows),
        "deactivated_merchants": deactivated,
    }
