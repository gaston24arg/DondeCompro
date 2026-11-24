from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.shared.enums import OperatingMode, SubscriptionStatus


class SubscriptionPlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code: str
    name: str
    monthly_price: Decimal
    currency: str
    allowed_mode: OperatingMode
    features: dict
    is_active: bool


class MerchantSubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    status: SubscriptionStatus
    current_period_start: datetime
    current_period_end: datetime
    mp_preapproval_id: str | None
    auto_renew: bool
    plan: SubscriptionPlanOut


class ChangePlanRequest(BaseModel):
    plan_code: str
