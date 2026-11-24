from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import MerchantContext
from app.modules.subscriptions.models import MerchantSubscription, SubscriptionPlan
from app.modules.subscriptions.schemas import MerchantSubscriptionOut, SubscriptionPlanOut
from app.shared.enums import SubscriptionStatus


async def list_active_plans(db: AsyncSession) -> list[SubscriptionPlanOut]:
    rows = (
        (
            await db.execute(
                select(SubscriptionPlan)
                .where(SubscriptionPlan.is_active.is_(True))
                .order_by(SubscriptionPlan.monthly_price.asc())
            )
        )
        .scalars()
        .all()
    )
    return [SubscriptionPlanOut.model_validate(r) for r in rows]


async def get_current_subscription(db: AsyncSession, merchant_id: UUID) -> MerchantSubscriptionOut:
    sub = (
        await db.execute(
            select(MerchantSubscription)
            .options(selectinload(MerchantSubscription.plan))
            .where(MerchantSubscription.merchant_id == merchant_id)
            .order_by(MerchantSubscription.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if sub is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El comercio no tiene una suscripción registrada.",
        )
    return MerchantSubscriptionOut.model_validate(sub)


async def change_merchant_plan(
    db: AsyncSession, ctx: MerchantContext, plan_code: str
) -> MerchantSubscriptionOut:
    plan = (
        await db.execute(
            select(SubscriptionPlan).where(
                SubscriptionPlan.code == plan_code,
                SubscriptionPlan.is_active.is_(True),
            )
        )
    ).scalar_one_or_none()
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Plan '{plan_code}' no encontrado."
        )

    # Cancelar suscripciones previas activas/trial
    prev_rows = (
        (
            await db.execute(
                select(MerchantSubscription).where(
                    MerchantSubscription.merchant_id == ctx.merchant.id,
                    MerchantSubscription.status.in_(
                        [SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIAL]
                    ),
                )
            )
        )
        .scalars()
        .all()
    )
    for prev in prev_rows:
        prev.status = SubscriptionStatus.CANCELLED
        prev.auto_renew = False

    now = datetime.now(UTC)
    new_sub = MerchantSubscription(
        merchant_id=ctx.merchant.id,
        plan_id=plan.id,
        status=SubscriptionStatus.ACTIVE,
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
        auto_renew=True,
    )
    db.add(new_sub)

    # Sincronizar el modo operativo del comercio con el plan elegido
    ctx.merchant.operating_mode = plan.allowed_mode
    await db.commit()

    return await get_current_subscription(db, ctx.merchant.id)
