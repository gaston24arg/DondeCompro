from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    require_global_admin,
    require_merchant_supervisor,
)
from app.modules.auth.models import User
from app.modules.memberships import service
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
from app.shared.enums import MerchantApprovalStatus

router = APIRouter(tags=["Membresías y Administración Global"])


# --- Tarifas de Membresía ---
@router.get("/memberships/pricing", response_model=MembershipPricingOut)
async def get_membership_pricing(db: AsyncSession = Depends(get_db)) -> MembershipPricingOut:
    return MembershipPricingOut.model_validate(await service.get_or_create_pricing(db))


@router.put("/admin/memberships/pricing", response_model=MembershipPricingOut)
async def admin_update_membership_pricing(
    payload: MembershipPricingUpdate,
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MembershipPricingOut:
    """Permite al Administrador Global definir los montos de membresía mensual y anual."""
    return await service.update_pricing(db, admin_user, payload)


# --- Membresía del Comercio ---
@router.get("/merchant/memberships", response_model=list[MembresiaOut])
async def list_my_memberships(
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> list[MembresiaOut]:
    return await service.list_merchant_memberships(db, ctx.merchant.id)


@router.post(
    "/merchant/memberships/pay",
    response_model=MembresiaOut,
    status_code=status.HTTP_201_CREATED,
)
async def pay_my_membership(
    payload: MerchantPayMembershipRequest,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MembresiaOut:
    """Registra el pago de membresía (mensual/anual) y habilita EnFuncionamiento = True."""
    return await service.merchant_pay_membership(db, ctx.merchant, ctx.user, payload)


# --- Panel Administrador Global: Comercios, Consumidores y Membresías ---
@router.get("/admin/merchants", response_model=list[AdminMerchantSummaryOut])
async def admin_list_merchants(
    approval_status: MerchantApprovalStatus | None = None,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AdminMerchantSummaryOut]:
    return await service.admin_list_merchants(db, approval_filter=approval_status)


@router.post("/admin/merchants/{merchant_id}/approve", response_model=AdminMerchantSummaryOut)
async def admin_approve_merchant(
    merchant_id: UUID,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminMerchantSummaryOut:
    return await service.admin_update_merchant_status(
        db,
        merchant_id,
        AdminMerchantStatusUpdate(approval_status=MerchantApprovalStatus.APPROVED),
    )


@router.post("/admin/merchants/{merchant_id}/reject", response_model=AdminMerchantSummaryOut)
async def admin_reject_merchant(
    merchant_id: UUID,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminMerchantSummaryOut:
    return await service.admin_update_merchant_status(
        db,
        merchant_id,
        AdminMerchantStatusUpdate(approval_status=MerchantApprovalStatus.REJECTED),
    )


@router.patch("/admin/merchants/{merchant_id}/status", response_model=AdminMerchantSummaryOut)
async def admin_update_merchant_status(
    merchant_id: UUID,
    payload: AdminMerchantStatusUpdate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminMerchantSummaryOut:
    """Permite al Admin activar/dar de baja (activo) y habilitar/deshabilitar membresía."""
    return await service.admin_update_merchant_status(db, merchant_id, payload)


@router.get("/admin/consumers", response_model=list[AdminConsumerOut])
async def admin_list_consumers(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AdminConsumerOut]:
    return await service.admin_list_consumers(db)


@router.get("/admin/memberships", response_model=list[MembresiaOut])
async def admin_list_memberships(
    limit: int = Query(default=200, ge=1, le=500),
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[MembresiaOut]:
    return await service.admin_list_memberships(db, limit=limit)


@router.post(
    "/admin/memberships/record-payment",
    response_model=MembresiaOut,
    status_code=status.HTTP_201_CREATED,
)
async def admin_record_membership(
    payload: AdminRecordMembershipRequest,
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MembresiaOut:
    return await service.admin_record_membership_payment(db, admin_user, payload)


@router.post("/admin/memberships/expire-overdue")
async def admin_expire_overdue_memberships(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, int]:
    """Ejecuta el barrido de membresías vencidas y pasa EnFuncionamiento = No si corresponde."""
    return await service.expire_overdue_memberships(db)


# --- Configuración de Cuenta Receptora del SaaS (Admin Global) ---
@router.get("/admin/payout-config", response_model=PlatformPayoutAdminOut)
async def admin_get_payout_config(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> PlatformPayoutAdminOut:
    return await service.get_payout_config_admin(db)


@router.put("/admin/payout-config", response_model=PlatformPayoutAdminOut)
async def admin_update_payout_config(
    payload: PlatformPayoutUpdate,
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> PlatformPayoutAdminOut:
    """Configura la cuenta bancaria / Mercado Pago donde se depositan las membresías."""
    return await service.update_payout_config(db, admin_user, payload)


@router.get("/memberships/payout-info", response_model=PlatformPayoutPublicOut)
async def public_payout_info(db: AsyncSession = Depends(get_db)) -> PlatformPayoutPublicOut:
    """Devuelve datos públicos de la cuenta receptora de membresías (sin credenciales)."""
    return await service.get_payout_info_public(db)


# --- Forma de Pago y Débito Automático de Membresía del Comercio ---
@router.get(
    "/merchant/memberships/payment-method",
    response_model=MerchantBillingMethodOut | None,
)
async def get_my_billing_method(
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MerchantBillingMethodOut | None:
    return await service.get_merchant_billing_method(db, ctx.merchant.id)


@router.put(
    "/merchant/memberships/payment-method",
    response_model=MerchantBillingMethodOut,
)
async def save_my_billing_method(
    payload: MerchantBillingMethodUpsert,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MerchantBillingMethodOut:
    """Configura tarjeta de débito/crédito o cuenta Mercado Pago para débito automático."""
    return await service.upsert_merchant_billing_method(db, ctx.merchant.id, payload)
