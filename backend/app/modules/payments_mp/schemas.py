from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import PaymentMethod, PaymentStatus


class MpOAuthUrlOut(BaseModel):
    authorization_url: str
    state: str
    sandbox_mode: bool


class MpConfigUpdate(BaseModel):
    mp_store_id: str | None = Field(default=None, max_length=80)
    mp_pos_id: str | None = Field(default=None, max_length=80)
    mp_qr_external_id: str | None = Field(default=None, max_length=100)
    point_devices: list[dict] | None = None
    enable_dev_simulation: bool | None = Field(
        default=None,
        description="Solo en desarrollo: marca la cuenta MP como conectada en modo simulación",
    )


class MpConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    merchant_id: UUID
    mp_user_id: str | None
    mp_store_id: str | None
    mp_pos_id: str | None
    mp_qr_external_id: str | None
    point_devices: list | None
    is_connected: bool
    token_expires_at: datetime | None
    updated_at: datetime | None = None


class MpQrCreateRequest(BaseModel):
    sale_id: UUID
    amount: Decimal | None = Field(
        default=None,
        gt=0,
        description="Si se omite, cobra el saldo pendiente completo de la venta",
    )
    description: str | None = Field(default=None, max_length=200)


class MpQrCreateResponse(BaseModel):
    payment_id: UUID
    sale_id: UUID
    amount: Decimal
    mp_external_reference: str
    mp_order_id: str | None
    qr_data: str
    status: PaymentStatus
    simulated: bool


class MpPointCreateRequest(BaseModel):
    sale_id: UUID
    device_id: str = Field(min_length=2, max_length=120)
    amount: Decimal | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=200)


class MpPointCreateResponse(BaseModel):
    payment_id: UUID
    sale_id: UUID
    device_id: str
    amount: Decimal
    mp_external_reference: str
    mp_point_intent_id: str
    status: PaymentStatus
    simulated: bool


class MpCollectionItemOut(BaseModel):
    payment_id: UUID
    sale_id: UUID
    method: PaymentMethod
    amount: Decimal
    status: PaymentStatus
    mp_external_reference: str | None
    mp_payment_id: str | None
    mp_order_id: str | None
    mp_point_intent_id: str | None
    confirmed_at: datetime | None
    created_at: datetime


class MpCollectionsResponse(BaseModel):
    total_approved_amount: Decimal
    total_pending_amount: Decimal
    count: int
    items: list[MpCollectionItemOut]


class MpWebhookPayload(BaseModel):
    id: str | int | None = None
    topic: str | None = None
    type: str | None = None
    action: str | None = None
    data: dict = Field(default_factory=dict)
    external_reference: str | None = None
    status: str | None = None
