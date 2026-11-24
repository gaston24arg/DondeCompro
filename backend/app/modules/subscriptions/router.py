from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import MerchantContext, get_current_merchant_context
from app.modules.subscriptions import service
from app.modules.subscriptions.schemas import (
    ChangePlanRequest,
    MerchantSubscriptionOut,
    SubscriptionPlanOut,
)

router = APIRouter(tags=["Suscripciones SaaS"])


@router.get("/subscriptions/plans", response_model=list[SubscriptionPlanOut])
async def list_plans(db: AsyncSession = Depends(get_db)) -> list[SubscriptionPlanOut]:
    return await service.list_active_plans(db)


@router.get("/merchant/subscription", response_model=MerchantSubscriptionOut)
async def get_my_subscription(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MerchantSubscriptionOut:
    return await service.get_current_subscription(db, ctx.merchant.id)


@router.post("/merchant/subscription/change-plan", response_model=MerchantSubscriptionOut)
async def change_plan(
    payload: ChangePlanRequest,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MerchantSubscriptionOut:
    return await service.change_merchant_plan(db, ctx, payload.plan_code)
