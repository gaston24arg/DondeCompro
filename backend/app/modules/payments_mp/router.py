from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import MerchantContext, require_pos_mode, require_pos_supervisor
from app.modules.payments_mp import service
from app.modules.payments_mp.schemas import (
    MpCollectionsResponse,
    MpConfigOut,
    MpConfigUpdate,
    MpOAuthUrlOut,
    MpPointCreateRequest,
    MpPointCreateResponse,
    MpQrCreateRequest,
    MpQrCreateResponse,
    MpWebhookPayload,
)

router = APIRouter(prefix="/merchant/payments/mp", tags=["Mercado Pago (QR, POSNET y Cobros)"])
public_mp_router = APIRouter(tags=["Mercado Pago (OAuth & Webhooks)"])


@router.get("/oauth/url", response_model=MpOAuthUrlOut)
async def get_mp_oauth_url(
    ctx: MerchantContext = Depends(require_pos_supervisor),
) -> MpOAuthUrlOut:
    return service.build_oauth_url(ctx.merchant.id)


@router.get("/config", response_model=MpConfigOut)
async def get_mp_config(
    ctx: MerchantContext = Depends(require_pos_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MpConfigOut:
    return await service.get_mp_config(db, ctx.merchant.id)


@router.patch("/config", response_model=MpConfigOut)
async def update_mp_config(
    payload: MpConfigUpdate,
    ctx: MerchantContext = Depends(require_pos_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MpConfigOut:
    return await service.update_mp_config(db, ctx.merchant.id, payload)


@router.post("/qr", response_model=MpQrCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_qr_payment(
    payload: MpQrCreateRequest,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> MpQrCreateResponse:
    """Genera un cobro por QR Dinámico de Mercado Pago vinculado a una venta POS."""
    return await service.create_mp_qr_order(db, ctx, payload)


@router.post("/point", response_model=MpPointCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_point_payment(
    payload: MpPointCreateRequest,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> MpPointCreateResponse:
    """Envía una intención de cobro al lector POSNET / Point de Mercado Pago del comercio."""
    return await service.create_mp_point_intent(db, ctx, payload)


@router.get("/collections", response_model=MpCollectionsResponse)
async def list_collections(
    limit: int = Query(default=100, ge=1, le=500),
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> MpCollectionsResponse:
    """Visualiza historial y totales de cobros Mercado Pago (QR, POSNET y Transferencia)."""
    return await service.list_mp_collections(db, ctx.merchant.id, limit=limit)


# --- Endpoints Públicos OAuth Callback y Webhooks ---
@public_mp_router.get("/payments/mp/oauth/callback", response_model=MpConfigOut)
async def mp_oauth_callback(
    code: str,
    state: str,
    db: AsyncSession = Depends(get_db),
) -> MpConfigOut:
    return await service.handle_oauth_callback(db, code=code, state=state)


@public_mp_router.post("/webhooks/mercadopago")
async def mp_webhook(
    request: Request,
    payload: MpWebhookPayload,
    x_signature: str | None = Header(default=None, alias="x-signature"),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    raw_body = await request.body()
    service.verify_mp_webhook_signature(raw_body, x_signature)
    return await service.process_mp_webhook(db, payload)
