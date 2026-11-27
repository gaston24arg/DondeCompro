from dataclasses import dataclass
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import decode_token
from app.modules.auth.models import MerchantUser, User
from app.modules.merchants.models import Merchant
from app.shared.enums import GlobalRole, MerchantRole, OperatingMode

bearer_scheme = HTTPBearer(auto_error=True)


@dataclass(frozen=True)
class MerchantContext:
    user: User
    merchant: Merchant
    merchant_role: MerchantRole


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    try:
        payload = decode_token(credentials.credentials)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas o token expirado.",
        ) from None

    if payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tipo de token inválido.",
        )

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token sin identificador de usuario.",
        )

    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario inactivo o inexistente.",
        )
    if not user.email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Debés verificar tu correo electrónico antes de operar.",
        )
    return user


async def require_global_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    if current_user.global_role != GlobalRole.GLOBAL_ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere rol de Administrador Global.",
        )
    return current_user


async def require_db_admin_or_global_admin(
    current_user: User = Depends(get_current_user),
) -> User:
    """
    Habilita al Administrador de Base de Datos (DB_ADMIN) y al GLOBAL_ADMIN
    para gestionar comercios y catálogo sin exponer datos personales de pagos/MP/tarjetas.
    """
    if current_user.global_role not in (GlobalRole.DB_ADMIN, GlobalRole.GLOBAL_ADMIN):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Se requiere rol DBAdmin o Administrador Global.",
        )
    return current_user


async def get_current_merchant_context(
    x_merchant_id: UUID = Header(
        ...,
        alias="X-Merchant-ID",
        description="UUID del comercio activo (aislamiento multi-inquilino).",
    ),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MerchantContext:
    stmt = (
        select(MerchantUser, Merchant)
        .join(Merchant, Merchant.id == MerchantUser.merchant_id)
        .where(
            MerchantUser.user_id == current_user.id,
            MerchantUser.merchant_id == x_merchant_id,
            MerchantUser.is_active.is_(True),
            Merchant.activo.is_(True),
        )
    )
    row = (await db.execute(stmt)).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "No tenés permisos activos sobre el comercio indicado "
                "o el comercio fue dado de baja."
            ),
        )

    membership, merchant = row
    return MerchantContext(
        user=current_user,
        merchant=merchant,
        merchant_role=membership.role,
    )


async def require_merchant_supervisor(
    ctx: MerchantContext = Depends(get_current_merchant_context),
) -> MerchantContext:
    """Restringe operaciones administrativas del comercio a OWNER o SUPERVISOR."""
    if ctx.merchant_role not in (
        MerchantRole.OWNER,
        MerchantRole.SUPERVISOR,
        MerchantRole.MANAGER,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo el titular o Supervisor del comercio puede realizar esta acción.",
        )
    return ctx


async def require_pos_mode(
    ctx: MerchantContext = Depends(get_current_merchant_context),
) -> MerchantContext:
    """
    Habilita ventas POS, movimientos de stock, presupuestos y configuración/cobros Mercado Pago
    SOLO si el comercio pagó su membresía (en_funcionamiento=True) y está en modo POS_FULL.
    """
    if not ctx.merchant.en_funcionamiento:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                "Tu comercio aún no tiene la membresía paga (EnFuncionamiento = No). "
                "Podés configurar tu local y catálogo, pero debés abonar la membresía para "
                "habilitar ventas, movimientos de stock y Mercado Pago."
            ),
        )
    if ctx.merchant.operating_mode != OperatingMode.POS_FULL:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Esta funcionalidad requiere el modo Stock-Ventas (POS_FULL). "
                "Actualizá tu plan o modo de operación."
            ),
        )
    return ctx


async def require_pos_supervisor(
    ctx: MerchantContext = Depends(require_pos_mode),
) -> MerchantContext:
    if ctx.merchant_role not in (
        MerchantRole.OWNER,
        MerchantRole.SUPERVISOR,
        MerchantRole.MANAGER,
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Esta función POS requiere perfil Titular o Supervisor.",
        )
    return ctx
