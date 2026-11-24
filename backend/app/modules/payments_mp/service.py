import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlencode
from uuid import UUID, uuid4

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.dependencies import MerchantContext
from app.core.security import create_token, decode_token, decrypt_secret, encrypt_secret
from app.modules.payments_mp.models import MerchantMpConfig, MpWebhookEvent
from app.modules.payments_mp.schemas import (
    MpCollectionItemOut,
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
from app.modules.sales.models import Sale, SalePayment
from app.modules.sales.service import refresh_sale_payment_status
from app.shared.enums import PaymentMethod, PaymentStatus, SaleStatus

MP_API_BASE = "https://api.mercadopago.com"
MP_AUTH_BASE = "https://auth.mercadopago.com.ar/authorization"


def _money(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


async def _get_or_create_config(db: AsyncSession, merchant_id: UUID) -> MerchantMpConfig:
    cfg = (
        await db.execute(
            select(MerchantMpConfig).where(MerchantMpConfig.merchant_id == merchant_id)
        )
    ).scalar_one_or_none()
    if cfg is None:
        cfg = MerchantMpConfig(merchant_id=merchant_id, is_connected=False)
        db.add(cfg)
        await db.flush()
    return cfg


async def get_mp_config(db: AsyncSession, merchant_id: UUID) -> MpConfigOut:
    cfg = await _get_or_create_config(db, merchant_id)
    await db.commit()
    await db.refresh(cfg)
    return MpConfigOut.model_validate(cfg)


async def update_mp_config(
    db: AsyncSession, merchant_id: UUID, data: MpConfigUpdate
) -> MpConfigOut:
    cfg = await _get_or_create_config(db, merchant_id)
    updates = data.model_dump(exclude_unset=True)
    enable_sim = updates.pop("enable_dev_simulation", None)

    for field, value in updates.items():
        setattr(cfg, field, value)

    if enable_sim is not None and settings.ENVIRONMENT == "development":
        cfg.is_connected = enable_sim
        if enable_sim and not cfg.mp_user_id:
            cfg.mp_user_id = f"SANDBOX-{str(merchant_id)[:8]}"
        if enable_sim and not cfg.mp_qr_external_id:
            cfg.mp_qr_external_id = f"POS_{str(merchant_id)[:8]}"

    await db.commit()
    await db.refresh(cfg)
    return MpConfigOut.model_validate(cfg)


def build_oauth_url(merchant_id: UUID) -> MpOAuthUrlOut:
    state = create_token(
        subject=merchant_id,
        token_type="mp_oauth_state",
        expires_delta=timedelta(minutes=15),
    )
    sandbox = not bool(settings.MP_CLIENT_ID)
    params = urlencode(
        {
            "client_id": settings.MP_CLIENT_ID or "SANDBOX_CLIENT_ID",
            "response_type": "code",
            "platform_id": "mp",
            "state": state,
            "redirect_uri": settings.MP_REDIRECT_URI,
        }
    )
    return MpOAuthUrlOut(
        authorization_url=f"{MP_AUTH_BASE}?{params}",
        state=state,
        sandbox_mode=sandbox,
    )


async def handle_oauth_callback(db: AsyncSession, code: str, state: str) -> MpConfigOut:
    try:
        payload = decode_token(state)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Parámetro state inválido o expirado."
        ) from None

    if payload.get("type") != "mp_oauth_state" or not payload.get("sub"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="State inválido.")

    merchant_id = UUID(payload["sub"])
    cfg = await _get_or_create_config(db, merchant_id)

    if settings.MP_CLIENT_ID and settings.MP_CLIENT_SECRET:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{MP_API_BASE}/oauth/token",
                json={
                    "client_secret": settings.MP_CLIENT_SECRET,
                    "client_id": settings.MP_CLIENT_ID,
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": settings.MP_REDIRECT_URI,
                },
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Error al intercambiar token OAuth con Mercado Pago: {resp.text}",
                )
            token_data = resp.json()
            cfg.access_token_enc = encrypt_secret(token_data["access_token"])
            if token_data.get("refresh_token"):
                cfg.refresh_token_enc = encrypt_secret(token_data["refresh_token"])
            cfg.mp_user_id = str(token_data.get("user_id", ""))
            expires_in = int(token_data.get("expires_in", 21600))
            cfg.token_expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)
            cfg.is_connected = True
    else:
        # Modo desarrollo sin credenciales reales de app MP
        cfg.access_token_enc = encrypt_secret(f"DEV_MP_TOKEN_{code}")
        cfg.refresh_token_enc = encrypt_secret(f"DEV_MP_REFRESH_{code}")
        cfg.mp_user_id = f"SANDBOX-{str(merchant_id)[:8]}"
        cfg.token_expires_at = datetime.now(UTC) + timedelta(days=30)
        cfg.is_connected = True

    await db.commit()
    await db.refresh(cfg)
    return MpConfigOut.model_validate(cfg)


async def _load_sale_and_due(
    db: AsyncSession, merchant_id: UUID, sale_id: UUID, requested_amount: Decimal | None
) -> tuple[Sale, Decimal]:
    sale = (
        await db.execute(
            select(Sale)
            .options(selectinload(Sale.payments))
            .where(Sale.id == sale_id, Sale.merchant_id == merchant_id)
        )
    ).scalar_one_or_none()
    if sale is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venta no encontrada.")
    if sale.status in (SaleStatus.PAID, SaleStatus.CANCELLED, SaleStatus.REFUNDED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La venta no admite nuevos cobros (estado actual: {sale.status.value}).",
        )

    approved = sum(
        (p.amount for p in sale.payments if p.status == PaymentStatus.APPROVED),
        Decimal("0.00"),
    )
    balance_due = _money(sale.total_amount - approved)
    amount = _money(requested_amount) if requested_amount is not None else balance_due
    if amount <= 0 or amount > balance_due:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"El monto a cobrar ({amount}) debe ser mayor a 0 y <= saldo ({balance_due}).",
        )
    return sale, amount


async def create_mp_qr_order(
    db: AsyncSession, ctx: MerchantContext, req: MpQrCreateRequest
) -> MpQrCreateResponse:
    cfg = await _get_or_create_config(db, ctx.merchant.id)
    if not cfg.is_connected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El comercio todavía no conectó su cuenta de Mercado Pago.",
        )

    sale, amount = await _load_sale_and_due(db, ctx.merchant.id, req.sale_id, req.amount)
    ext_ref = f"DC-QR-{sale.sale_number}-{str(uuid4())[:8]}"
    description = req.description or f"Compra {sale.sale_number} - {ctx.merchant.business_name}"

    simulated = not bool(settings.MP_CLIENT_ID and cfg.access_token_enc and cfg.mp_qr_external_id)
    mp_order_id: str | None = None
    qr_data: str

    if not simulated and cfg.access_token_enc and cfg.mp_user_id and cfg.mp_qr_external_id:
        access_token = decrypt_secret(cfg.access_token_enc)
        url = (
            f"{MP_API_BASE}/instore/orders/qr/seller/collectors/"
            f"{cfg.mp_user_id}/pos/{cfg.mp_qr_external_id}/qrs"
        )
        payload = {
            "external_reference": ext_ref,
            "title": description,
            "description": description,
            "total_amount": float(amount),
            "items": [
                {
                    "title": description,
                    "unit_price": float(amount),
                    "quantity": 1,
                    "unit_measure": "unit",
                    "total_amount": float(amount),
                }
            ],
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Error Mercado Pago QR API: {resp.text}",
                )
            data = resp.json()
            qr_data = data["qr_data"]
            mp_order_id = str(data.get("in_store_order_id", ""))
    else:
        simulated = True
        mp_order_id = f"SIM-QR-{str(uuid4())[:10]}"
        qr_data = f"00020101021243650016COM.MERCADOLIBRE{ext_ref}540{amount}6304SIMU"

    payment = SalePayment(
        merchant_id=ctx.merchant.id,
        sale_id=sale.id,
        method=PaymentMethod.MP_QR,
        amount=amount,
        status=PaymentStatus.PENDING,
        mp_external_reference=ext_ref,
        mp_order_id=mp_order_id,
        raw_payload={"qr_data": qr_data, "simulated": simulated},
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    return MpQrCreateResponse(
        payment_id=payment.id,
        sale_id=sale.id,
        amount=amount,
        mp_external_reference=ext_ref,
        mp_order_id=mp_order_id,
        qr_data=qr_data,
        status=payment.status,
        simulated=simulated,
    )


async def create_mp_point_intent(
    db: AsyncSession, ctx: MerchantContext, req: MpPointCreateRequest
) -> MpPointCreateResponse:
    cfg = await _get_or_create_config(db, ctx.merchant.id)
    if not cfg.is_connected:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="El comercio todavía no conectó su cuenta de Mercado Pago.",
        )

    sale, amount = await _load_sale_and_due(db, ctx.merchant.id, req.sale_id, req.amount)
    ext_ref = f"DC-PT-{sale.sale_number}-{str(uuid4())[:8]}"
    description = req.description or f"POS {sale.sale_number} - {ctx.merchant.business_name}"

    simulated = not bool(settings.MP_CLIENT_ID and cfg.access_token_enc)
    intent_id: str

    if not simulated and cfg.access_token_enc:
        access_token = decrypt_secret(cfg.access_token_enc)
        url = f"{MP_API_BASE}/point/integration-api/devices/{req.device_id}/payment-intents"
        payload = {
            "amount": int((amount * 100).to_integral_value(rounding=ROUND_HALF_UP)),
            "description": description,
            "additional_info": {
                "external_reference": ext_ref,
                "print_on_terminal": True,
            },
        }
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                url,
                json=payload,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code >= 400:
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Error Mercado Pago Point API: {resp.text}",
                )
            intent_id = str(resp.json()["id"])
    else:
        simulated = True
        intent_id = f"SIM-POINT-{str(uuid4())[:10]}"

    payment = SalePayment(
        merchant_id=ctx.merchant.id,
        sale_id=sale.id,
        method=PaymentMethod.MP_POSNET,
        amount=amount,
        status=PaymentStatus.PENDING,
        mp_external_reference=ext_ref,
        mp_point_intent_id=intent_id,
        raw_payload={"device_id": req.device_id, "simulated": simulated},
    )
    db.add(payment)
    await db.commit()
    await db.refresh(payment)

    return MpPointCreateResponse(
        payment_id=payment.id,
        sale_id=sale.id,
        device_id=req.device_id,
        amount=amount,
        mp_external_reference=ext_ref,
        mp_point_intent_id=intent_id,
        status=payment.status,
        simulated=simulated,
    )


async def list_mp_collections(
    db: AsyncSession, merchant_id: UUID, limit: int = 100
) -> MpCollectionsResponse:
    mp_methods = [PaymentMethod.MP_QR, PaymentMethod.MP_POSNET, PaymentMethod.MP_TRANSFER]
    stmt = (
        select(SalePayment)
        .where(
            SalePayment.merchant_id == merchant_id,
            SalePayment.method.in_(mp_methods),
        )
        .order_by(SalePayment.created_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(stmt)).scalars().all()

    approved = sum((r.amount for r in rows if r.status == PaymentStatus.APPROVED), Decimal("0.00"))
    pending = sum((r.amount for r in rows if r.status == PaymentStatus.PENDING), Decimal("0.00"))
    items = [
        MpCollectionItemOut(
            payment_id=r.id,
            sale_id=r.sale_id,
            method=r.method,
            amount=r.amount,
            status=r.status,
            mp_external_reference=r.mp_external_reference,
            mp_payment_id=r.mp_payment_id,
            mp_order_id=r.mp_order_id,
            mp_point_intent_id=r.mp_point_intent_id,
            confirmed_at=r.confirmed_at,
            created_at=r.created_at,
        )
        for r in rows
    ]
    return MpCollectionsResponse(
        total_approved_amount=_money(approved),
        total_pending_amount=_money(pending),
        count=len(items),
        items=items,
    )


def verify_mp_webhook_signature(raw_body: bytes, x_signature: str | None) -> None:
    """Valida firma HMAC-SHA256. En staging/producción exige MP_WEBHOOK_SECRET configurado."""
    if not settings.MP_WEBHOOK_SECRET:
        if settings.ENVIRONMENT == "development":
            return
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="MP_WEBHOOK_SECRET no está configurado en el servidor.",
        )
    if not x_signature:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Falta cabecera x-signature."
        )
    expected = hmac.new(
        settings.MP_WEBHOOK_SECRET.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    # Soporta formato directo o "ts=...,v1=<hash>"
    provided = x_signature
    for part in x_signature.split(","):
        if part.strip().startswith("v1="):
            provided = part.strip()[3:]
            break
    if not hmac.compare_digest(expected, provided):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Firma de webhook inválida."
        )


async def process_mp_webhook(db: AsyncSession, payload: MpWebhookPayload) -> dict[str, str]:
    event_id = str(payload.id or payload.data.get("id") or uuid4())
    topic = str(payload.topic or payload.type or "payment")

    existing = (
        await db.execute(select(MpWebhookEvent).where(MpWebhookEvent.mp_event_id == event_id))
    ).scalar_one_or_none()
    if existing is not None and existing.processed:
        return {"status": "already_processed", "event_id": event_id}

    event = existing or MpWebhookEvent(
        mp_event_id=event_id,
        topic=topic,
        payload=payload.model_dump(mode="json"),
        processed=False,
    )
    if existing is None:
        db.add(event)
        await db.flush()

    ext_ref = payload.external_reference or payload.data.get("external_reference")
    mp_payment_id = str(payload.data.get("payment_id") or payload.data.get("id") or "")
    mp_status = (payload.status or payload.data.get("status") or "approved").lower()

    if ext_ref:
        payment = (
            await db.execute(
                select(SalePayment).where(SalePayment.mp_external_reference == ext_ref)
            )
        ).scalar_one_or_none()
        if payment is not None:
            event.merchant_id = payment.merchant_id
            if mp_payment_id:
                payment.mp_payment_id = mp_payment_id
            if mp_status == "approved":
                payment.status = PaymentStatus.APPROVED
                payment.confirmed_at = datetime.now(UTC)
            elif mp_status in ("rejected", "cancelled"):
                payment.status = (
                    PaymentStatus.REJECTED if mp_status == "rejected" else PaymentStatus.CANCELLED
                )
            elif mp_status == "refunded":
                payment.status = PaymentStatus.REFUNDED

            sale = (await db.execute(select(Sale).where(Sale.id == payment.sale_id))).scalar_one()
            await db.flush()
            await refresh_sale_payment_status(db, sale)

    event.processed = True
    await db.commit()
    return {"status": "processed", "event_id": event_id}
