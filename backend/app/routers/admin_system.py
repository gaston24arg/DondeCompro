"""Endpoints Admin Global (Config Vital, Logo DC, Auditoría+Deshacer, Usuarios) y Alquileres."""

from __future__ import annotations

import json
import os
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    get_current_merchant_context,
    require_global_admin,
)
from app.modules.auth.models import MerchantUser, User
from app.modules.auth.service import request_password_reset
from app.modules.catalog.global_models import GlobalCatalogProduct
from app.modules.inventory.kardex_models import KardexMovement
from app.modules.inventory.models import MerchantProduct
from app.modules.inventory.system_models import (
    AuditHistoryLog,
    RentalBooking,
    RentalItem,
    SystemBrandingConfig,
)
from app.modules.merchants.models import Merchant
from app.services.content_moderation import assert_clean_text, check_image_content
from app.shared.enums import GlobalRole
from app.shared.utils import normalize_upper

router = APIRouter(tags=["Admin Sistema, Branding DC, Auditoría, Usuarios y Alquileres"])


# ==============================================================================
# 1. BRANDING / LOGO DEL SISTEMA DC (PÁGINA PRINCIPAL, ERRORES Y FAVICON)
# ==============================================================================


class SystemBrandingOut(BaseModel):
    company_name: str = "DondeCompro"
    logo_url: str | None = None
    favicon_url: str | None = None
    updated_at: datetime | None = None


@router.get("/system/branding", response_model=SystemBrandingOut)
async def get_system_branding(db: AsyncSession = Depends(get_db)) -> SystemBrandingOut:
    """Devuelve el logo oficial y nombre del sistema DC (endpoint público)."""
    cfg = (await db.execute(select(SystemBrandingConfig).limit(1))).scalar_one_or_none()
    if cfg is None:
        return SystemBrandingOut()
    return SystemBrandingOut(
        company_name=cfg.company_name,
        logo_url=cfg.logo_url,
        favicon_url=cfg.favicon_url or cfg.logo_url,
        updated_at=cfg.updated_at,
    )


@router.post("/admin/system/branding/logo", response_model=SystemBrandingOut)
async def upload_system_dc_logo(
    file: UploadFile = File(...),
    company_name: str | None = Query(default=None, max_length=120),
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> SystemBrandingOut:
    """Permite al Admin Global subir/modificar el Logo oficial de DC y su favicon."""
    data = await file.read()
    mod = await check_image_content(data, content_type=file.content_type, filename=file.filename)
    if not mod.allowed or not mod.detected_format:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=mod.reason or "El archivo no es una imagen válida.",
        )

    ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}.get(mod.detected_format, "png")
    dest_dir = Path("uploads") / "system"
    dest_dir.mkdir(parents=True, exist_ok=True)
    fname = f"dc_logo.{ext}"
    (dest_dir / fname).write_bytes(data)
    ts = int(datetime.now(UTC).timestamp())
    public_url = f"/uploads/system/{fname}?v={ts}"

    cfg = (await db.execute(select(SystemBrandingConfig).limit(1))).scalar_one_or_none()
    prev_data = (
        {"company_name": cfg.company_name, "logo_url": cfg.logo_url} if cfg is not None else None
    )
    if cfg is None:
        cfg = SystemBrandingConfig(
            company_name=company_name.strip() if company_name else "DondeCompro",
            logo_url=public_url,
            favicon_url=public_url,
            updated_by=admin_user.id,
        )
        db.add(cfg)
    else:
        if company_name and company_name.strip():
            cfg.company_name = company_name.strip()
        cfg.logo_url = public_url
        cfg.favicon_url = public_url
        cfg.updated_by = admin_user.id

    await db.flush()
    db.add(
        AuditHistoryLog(
            table_name="system_branding_config",
            record_id=str(cfg.id),
            action="UPDATE" if prev_data else "CREATE",
            previous_data=prev_data,
            new_data={"company_name": cfg.company_name, "logo_url": cfg.logo_url},
            changed_fields=["logo_url", "favicon_url"],
            user_id=admin_user.id,
            user_email=admin_user.email,
        )
    )
    await db.commit()
    await db.refresh(cfg)
    return SystemBrandingOut(
        company_name=cfg.company_name,
        logo_url=cfg.logo_url,
        favicon_url=cfg.favicon_url,
        updated_at=cfg.updated_at,
    )


# ==============================================================================
# 2. CONFIGURACIONES VITALES DEL SISTEMA (CHECKLIST DE PRODUCCIÓN)
# ==============================================================================


class VitalConfigItemOut(BaseModel):
    key: str
    title: str
    category: str
    configured: bool
    env_vars: list[str]
    description: str


@router.get("/admin/vital-config", response_model=list[VitalConfigItemOut])
async def get_vital_system_config(
    _: User = Depends(require_global_admin),
) -> list[VitalConfigItemOut]:
    """Devuelve el estado de las configuraciones vitales para producción sin exponer secretos."""
    has_google_oauth = bool(settings.GOOGLE_OAUTH_CLIENT_ID.strip())
    has_apple_oauth = bool(settings.APPLE_OAUTH_CLIENT_ID.strip())
    has_mp = bool(
        settings.MP_CLIENT_ID.strip()
        and settings.MP_CLIENT_SECRET.strip()
        and settings.MP_WEBHOOK_SECRET.strip()
        and settings.MP_TOKEN_ENCRYPTION_KEY.strip()
    )
    has_smtp = bool(
        settings.SMTP_HOST.strip()
        and settings.SMTP_USER.strip()
        and settings.SMTP_PASSWORD.strip()
    )
    has_maps = bool(settings.GOOGLE_MAPS_API_KEY.strip())
    has_vision = bool(os.getenv("GOOGLE_VISION_API_KEY", "").strip())
    has_s3 = bool(
        os.getenv("S3_BUCKET_NAME", "").strip() or os.getenv("R2_BUCKET_NAME", "").strip()
    )

    return [
        VitalConfigItemOut(
            key="oauth_google",
            title="OAuth Google (Google Cloud Console)",
            category="Autenticación",
            configured=has_google_oauth,
            env_vars=["GOOGLE_OAUTH_CLIENT_ID"],
            description="Necesario para inicio de sesión real con cuenta Google de consumidores.",
        ),
        VitalConfigItemOut(
            key="oauth_apple",
            title="OAuth Apple (Apple Developer + .p8)",
            category="Autenticación",
            configured=has_apple_oauth,
            env_vars=["APPLE_OAUTH_CLIENT_ID", "APPLE_PRIVATE_KEY_P8"],
            description="Obligatorio para inicio de sesión con Apple y App Store iOS.",
        ),
        VitalConfigItemOut(
            key="mercadopago_prod",
            title="Mercado Pago Producción + Clave Fernet",
            category="Pagos",
            configured=has_mp,
            env_vars=[
                "MP_CLIENT_ID",
                "MP_CLIENT_SECRET",
                "MP_WEBHOOK_SECRET",
                "MP_TOKEN_ENCRYPTION_KEY",
            ],
            description="Habilita cobros QR/Posnet reales y cifrado Fernet definitivo en base.",
        ),
        VitalConfigItemOut(
            key="smtp_email",
            title="Correo Transaccional (SMTP)",
            category="Comunicaciones",
            configured=has_smtp,
            env_vars=["SMTP_HOST", "SMTP_PORT", "SMTP_USER", "SMTP_PASSWORD", "SMTP_FROM_EMAIL"],
            description="Envía códigos de verificación de email y reseteo de contraseñas reales.",
        ),
        VitalConfigItemOut(
            key="google_maps",
            title="Google Maps Platform (Geocodificación)",
            category="Geolocalización",
            configured=has_maps,
            env_vars=["GOOGLE_MAPS_API_KEY"],
            description="Geocodificación exacta de direcciones antes del fallback gratuito.",
        ),
        VitalConfigItemOut(
            key="google_vision",
            title="Google Vision SafeSearch (Moderación Imágenes)",
            category="Seguridad y Moderación",
            configured=has_vision,
            env_vars=["GOOGLE_VISION_API_KEY"],
            description="Detecta y bloquea automáticamente imágenes explícitas o indebidas.",
        ),
        VitalConfigItemOut(
            key="cloud_storage",
            title="Storage Persistente de Imágenes (S3 / Cloudflare R2)",
            category="Infraestructura",
            configured=has_s3,
            env_vars=["S3_BUCKET_NAME", "R2_BUCKET_NAME", "S3_ACCESS_KEY_ID"],
            description="Almacena fotos de fachada, logos de comercios y logo DC en la nube.",
        ),
    ]


# ==============================================================================
# 3. HISTORIAL DE MODIFICACIONES + DESHACER + COPIA DE SEGURIDAD
# ==============================================================================


class AuditHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    table_name: str
    record_id: str
    action: str
    previous_data: dict[str, Any] | None
    new_data: dict[str, Any] | None
    changed_fields: list[str] | None
    user_email: str | None
    reverted: bool
    created_at: datetime


@router.get("/admin/audit-history", response_model=list[AuditHistoryOut])
async def list_audit_history(
    table_name: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=300),
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AuditHistoryOut]:
    stmt = select(AuditHistoryLog)
    if table_name and table_name.strip():
        stmt = stmt.where(AuditHistoryLog.table_name == table_name.strip())
    rows = list(
        (await db.execute(stmt.order_by(AuditHistoryLog.created_at.desc()).limit(limit)))
        .scalars()
        .all()
    )
    return [AuditHistoryOut.model_validate(r) for r in rows]


_REVERTABLE_MODELS: dict[str, type[Any]] = {
    "users": User,
    "merchants": Merchant,
    "merchant_products": MerchantProduct,
    "global_catalog_products": GlobalCatalogProduct,
    "system_branding_config": SystemBrandingConfig,
}


@router.post("/admin/audit-history/{audit_id}/revert", response_model=AuditHistoryOut)
async def revert_audit_change(
    audit_id: UUID,
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> AuditHistoryOut:
    """Deshace una modificación registrada restaurando el estado anterior (previous_data)."""
    entry = (
        await db.execute(select(AuditHistoryLog).where(AuditHistoryLog.id == audit_id))
    ).scalar_one_or_none()
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Registro de historial no encontrado."
        )
    if entry.reverted:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Este cambio ya fue revertido."
        )
    if not entry.previous_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No hay snapshot anterior disponible para deshacer este registro.",
        )

    model_cls = _REVERTABLE_MODELS.get(entry.table_name)
    if model_cls is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La tabla '{entry.table_name}' no soporta reversión automática.",
        )

    obj = (
        await db.execute(select(model_cls).where(model_cls.id == UUID(entry.record_id)))
    ).scalar_one_or_none()
    if obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="El registro original ya no existe en la base de datos.",
        )

    before_revert: dict[str, Any] = {}
    restored_fields: list[str] = []
    for k, v in entry.previous_data.items():
        if hasattr(obj, k):
            before_revert[k] = str(getattr(obj, k))
            setattr(obj, k, v)
            restored_fields.append(k)

    entry.reverted = True
    rev_log = AuditHistoryLog(
        table_name=entry.table_name,
        record_id=entry.record_id,
        action="REVERT",
        previous_data=before_revert,
        new_data=entry.previous_data,
        changed_fields=restored_fields,
        user_id=admin_user.id,
        user_email=admin_user.email,
        reverted=False,
    )
    db.add(rev_log)
    await db.commit()
    await db.refresh(entry)
    return AuditHistoryOut.model_validate(entry)


@router.get("/admin/backup/export")
async def download_critical_tables_backup(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Genera y descarga copia de seguridad JSON de las tablas más importantes del sistema."""
    users = list((await db.execute(select(User))).scalars().all())
    merchants = list((await db.execute(select(Merchant))).scalars().all())
    products = list((await db.execute(select(MerchantProduct))).scalars().all())
    kardex_q = select(KardexMovement).order_by(KardexMovement.created_at.desc()).limit(5000)
    kardex = list((await db.execute(kardex_q)).scalars().all())
    audits_q = select(AuditHistoryLog).order_by(AuditHistoryLog.created_at.desc()).limit(2000)
    audits = list((await db.execute(audits_q)).scalars().all())

    snapshot = {
        "generated_at": datetime.now(UTC).isoformat(),
        "counts": {
            "users": len(users),
            "merchants": len(merchants),
            "merchant_products": len(products),
            "kardex_movements": len(kardex),
            "audit_history_logs": len(audits),
        },
        "users": [
            {
                "id": str(u.id),
                "email": u.email,
                "full_name": u.full_name,
                "global_role": str(u.global_role),
                "is_active": u.is_active,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            }
            for u in users
        ],
        "merchants": [
            {
                "id": str(m.id),
                "business_name": m.business_name,
                "display_name": m.display_name,
                "invoice_business_name": m.invoice_business_name,
                "city": m.city,
                "business_activity": str(m.business_activity),
                "activo": m.activo,
            }
            for m in merchants
        ],
        "merchant_products": [
            {
                "id": str(p.id),
                "merchant_id": str(p.merchant_id),
                "unit_type": p.unit_type,
                "sale_price": str(p.sale_price) if p.sale_price is not None else None,
                "stock_qty": str(p.stock_qty),
            }
            for p in products
        ],
        "kardex_movements": [
            {
                "id": str(k.id),
                "tenant_id": str(k.tenant_id),
                "product_name": k.product_name,
                "quantity_delta": str(k.quantity_delta),
                "resulting_stock": str(k.resulting_stock),
                "created_at": k.created_at.isoformat(),
            }
            for k in kardex
        ],
    }

    payload = json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8")
    fname = f"backup_dondecompro_{datetime.now(UTC).strftime('%Y%m%d_%H%M')}.json"
    return Response(
        content=payload,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ==============================================================================
# 4. ADMINISTRACIÓN TOTAL DE USUARIOS (CLIENTES vs COMERCIOS + SUB-USUARIOS)
# ==============================================================================


class AdminSubUserInfoOut(BaseModel):
    user_id: UUID
    full_name: str
    email: str
    role: str
    is_active: bool


class AdminUserMerchantInfoOut(BaseModel):
    merchant_id: UUID
    business_name: str
    role: str
    sub_users: list[AdminSubUserInfoOut] = []


class AdminUserDetailOut(BaseModel):
    id: UUID
    email: str
    full_name: str
    phone: str | None
    global_role: str
    auth_provider: str
    email_verified: bool
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    merchants: list[AdminUserMerchantInfoOut] = []


class AdminUserUpdateIn(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    phone: str | None = Field(default=None, max_length=40)
    global_role: GlobalRole | None = None
    is_active: bool | None = None
    email_verified: bool | None = None


@router.get("/admin/users", response_model=list[AdminUserDetailOut])
async def list_admin_users(
    segment: Literal["ALL", "CLIENTS", "MERCHANTS"] = Query(default="ALL"),
    q: str | None = Query(default=None),
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[AdminUserDetailOut]:
    """Lista usuarios Clientes o Comercio con última conexión, perfil y sub-usuarios."""
    stmt = select(User).options(
        selectinload(User.merchant_memberships).selectinload(MerchantUser.merchant)
    )
    if segment == "CLIENTS":
        stmt = stmt.where(User.global_role == GlobalRole.CONSUMER)
    elif segment == "MERCHANTS":
        stmt = stmt.where(User.global_role == GlobalRole.MERCHANT)

    users = list((await db.execute(stmt.order_by(User.created_at.desc()))).scalars().all())

    # Cargar todos los MerchantUser para mapear sub-usuarios por comercio
    all_mu = list(
        (
            await db.execute(select(MerchantUser).options(selectinload(MerchantUser.user)))
        )
        .scalars()
        .all()
    )
    staff_by_merchant: dict[UUID, list[AdminSubUserInfoOut]] = {}
    for mu in all_mu:
        if mu.user is None:
            continue
        staff_by_merchant.setdefault(mu.merchant_id, []).append(
            AdminSubUserInfoOut(
                user_id=mu.user_id,
                full_name=mu.user.full_name,
                email=mu.user.email,
                role=str(mu.role),
                is_active=mu.is_active,
            )
        )

    q_low = q.strip().lower() if q else ""
    out: list[AdminUserDetailOut] = []
    for u in users:
        if q_low and q_low not in u.email.lower() and q_low not in u.full_name.lower():
            continue
        m_list: list[AdminUserMerchantInfoOut] = []
        for link in u.merchant_memberships:
            if link.merchant is None:
                continue
            subs = [s for s in staff_by_merchant.get(link.merchant_id, []) if s.user_id != u.id]
            m_list.append(
                AdminUserMerchantInfoOut(
                    merchant_id=link.merchant_id,
                    business_name=link.merchant.business_name,
                    role=str(link.role),
                    sub_users=subs,
                )
            )
        out.append(
            AdminUserDetailOut(
                id=u.id,
                email=u.email,
                full_name=u.full_name,
                phone=u.phone,
                global_role=str(u.global_role),
                auth_provider=str(u.auth_provider),
                email_verified=u.email_verified,
                is_active=u.is_active,
                last_login_at=u.last_login_at,
                created_at=u.created_at,
                merchants=m_list,
            )
        )
    return out


@router.patch("/admin/users/{user_id}", response_model=AdminUserDetailOut)
async def admin_update_user(
    user_id: UUID,
    payload: AdminUserUpdateIn,
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> AdminUserDetailOut:
    """Modifica un usuario y guarda el estado anterior/nuevo en el historial (con Deshacer)."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")

    updates = payload.model_dump(exclude_unset=True)
    prev_data = {k: getattr(user, k) for k in updates}
    prev_serializable = {
        k: (v.value if hasattr(v, "value") else v) for k, v in prev_data.items()
    }
    for k, v in updates.items():
        setattr(user, k, v)
    new_serializable = {
        k: (v.value if hasattr(v, "value") else v) for k, v in updates.items()
    }

    db.add(
        AuditHistoryLog(
            table_name="users",
            record_id=str(user.id),
            action="UPDATE",
            previous_data=prev_serializable,
            new_data=new_serializable,
            changed_fields=list(updates.keys()),
            user_id=admin_user.id,
            user_email=admin_user.email,
        )
    )
    await db.commit()
    await db.refresh(user)
    return AdminUserDetailOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        phone=user.phone,
        global_role=str(user.global_role),
        auth_provider=str(user.auth_provider),
        email_verified=user.email_verified,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        merchants=[],
    )


@router.post("/admin/users/{user_id}/reset-password")
async def admin_trigger_user_password_reset(
    user_id: UUID,
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str | None]:
    """Envía un código de reseteo de contraseña al correo del usuario y registra auditoría."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")

    res = await request_password_reset(db, user.email)
    db.add(
        AuditHistoryLog(
            table_name="users",
            record_id=str(user.id),
            action="PASSWORD_RESET",
            previous_data=None,
            new_data={"email": user.email},
            changed_fields=["password_reset_sent"],
            user_id=admin_user.id,
            user_email=admin_user.email,
        )
    )
    await db.commit()
    return res


@router.delete("/admin/users/{user_id}", status_code=status.HTTP_200_OK)
async def admin_deactivate_user(
    user_id: UUID,
    admin_user: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Desactiva (baja reversible) a un usuario guardando el snapshot para Deshacer."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario no encontrado.")
    if user.id == admin_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No podés desactivar tu propia cuenta de Administrador Global.",
        )

    prev = {"is_active": user.is_active}
    user.is_active = False
    db.add(
        AuditHistoryLog(
            table_name="users",
            record_id=str(user.id),
            action="DELETE",
            previous_data=prev,
            new_data={"is_active": False},
            changed_fields=["is_active"],
            user_id=admin_user.id,
            user_email=admin_user.email,
        )
    )
    await db.commit()
    return {"message": f"Usuario {user.email} desactivado (podés deshacer desde Historial)."}


# ==============================================================================
# 5. ALQUILERES: TARIFAS POR HORA / DÍA / SEMANA Y CALENDARIO DE RESERVAS
# ==============================================================================


class RentalItemCreateIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=1000)
    rate_hour: Decimal | None = Field(default=None, ge=0)
    rate_day: Decimal | None = Field(default=None, ge=0)
    rate_week: Decimal | None = Field(default=None, ge=0)
    deposit_amount: Decimal = Field(default=Decimal("0.00"), ge=0)

    @field_validator("name", "description", mode="before")
    @classmethod
    def _clean_upper(cls, v: object) -> str | None:
        if v is None:
            return None
        cleaned = assert_clean_text(str(v), "alquiler")
        return normalize_upper(cleaned)


class RentalItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    rate_hour: Decimal | None
    rate_day: Decimal | None
    rate_week: Decimal | None
    deposit_amount: Decimal
    is_available: bool
    created_at: datetime


class RentalBookingCreateIn(BaseModel):
    rental_item_id: UUID
    customer_name: str = Field(..., min_length=2, max_length=180)
    customer_phone: str | None = Field(default=None, max_length=40)
    start_at: datetime
    end_at: datetime
    billing_unit: Literal["HOUR", "DAY", "WEEK"] = "DAY"
    notes: str | None = Field(default=None, max_length=400)

    @field_validator("customer_name", "notes", mode="before")
    @classmethod
    def _upper_fields(cls, v: object) -> str | None:
        return normalize_upper(str(v)) if v is not None else None


class RentalBookingOut(BaseModel):
    id: UUID
    rental_item_id: UUID
    item_name: str
    customer_name: str
    customer_phone: str | None
    start_at: datetime
    end_at: datetime
    billing_unit: str
    total_amount: Decimal
    status: str
    notes: str | None


@router.get("/tenant/rentals/items", response_model=list[RentalItemOut])
async def list_rental_items(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[RentalItemOut]:
    rows = list(
        (
            await db.execute(
                select(RentalItem)
                .where(RentalItem.tenant_id == ctx.merchant.id)
                .order_by(RentalItem.name.asc())
            )
        )
        .scalars()
        .all()
    )
    return [RentalItemOut.model_validate(r) for r in rows]


@router.post(
    "/tenant/rentals/items",
    response_model=RentalItemOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_rental_item(
    payload: RentalItemCreateIn,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> RentalItemOut:
    item = RentalItem(
        tenant_id=ctx.merchant.id,
        name=payload.name,
        description=payload.description,
        rate_hour=payload.rate_hour,
        rate_day=payload.rate_day,
        rate_week=payload.rate_week,
        deposit_amount=payload.deposit_amount,
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return RentalItemOut.model_validate(item)


@router.get("/tenant/rentals/bookings", response_model=list[RentalBookingOut])
async def list_rental_bookings(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[RentalBookingOut]:
    rows = list(
        (
            await db.execute(
                select(RentalBooking)
                .options(selectinload(RentalBooking.rental_item))
                .where(RentalBooking.tenant_id == ctx.merchant.id)
                .order_by(RentalBooking.start_at.desc())
                .limit(200)
            )
        )
        .scalars()
        .all()
    )
    return [
        RentalBookingOut(
            id=b.id,
            rental_item_id=b.rental_item_id,
            item_name=b.rental_item.name if b.rental_item else "ALQUILER",
            customer_name=b.customer_name,
            customer_phone=b.customer_phone,
            start_at=b.start_at,
            end_at=b.end_at,
            billing_unit=b.billing_unit,
            total_amount=b.total_amount,
            status=b.status,
            notes=b.notes,
        )
        for b in rows
    ]


@router.post(
    "/tenant/rentals/bookings",
    response_model=RentalBookingOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_rental_booking(
    payload: RentalBookingCreateIn,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> RentalBookingOut:
    """Reserva un alquiler en calendario verificando que no haya solapamiento de fechas."""
    if payload.end_at <= payload.start_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="La fecha/hora de fin debe ser posterior a la de inicio.",
        )

    item = (
        await db.execute(
            select(RentalItem)
            .where(
                RentalItem.id == payload.rental_item_id,
                RentalItem.tenant_id == ctx.merchant.id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Artículo en alquiler no encontrado."
        )

    # Validar solapamiento con reservas confirmadas
    overlap = (
        await db.execute(
            select(RentalBooking).where(
                and_(
                    RentalBooking.rental_item_id == item.id,
                    RentalBooking.status == "CONFIRMED",
                    RentalBooking.start_at < payload.end_at,
                    RentalBooking.end_at > payload.start_at,
                )
            )
        )
    ).scalar_one_or_none()
    if overlap is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El ítem ya tiene una reserva confirmada en ese rango de fechas/horarios.",
        )

    duration_hours = Decimal(str((payload.end_at - payload.start_at).total_seconds() / 3600))
    if payload.billing_unit == "HOUR":
        unit_rate = Decimal(item.rate_hour or 0)
        units = max(Decimal("1"), duration_hours.to_integral_value(rounding="ROUND_CEILING"))
    elif payload.billing_unit == "WEEK":
        unit_rate = Decimal(item.rate_week or (item.rate_day or 0) * Decimal("7"))
        raw_weeks = (duration_hours / Decimal("168")).to_integral_value(rounding="ROUND_CEILING")
        units = max(Decimal("1"), raw_weeks)
    else:
        unit_rate = Decimal(item.rate_day or (item.rate_hour or 0) * Decimal("24"))
        raw_days = (duration_hours / Decimal("24")).to_integral_value(rounding="ROUND_CEILING")
        units = max(Decimal("1"), raw_days)

    total = (unit_rate * units).quantize(Decimal("0.01"))
    booking = RentalBooking(
        tenant_id=ctx.merchant.id,
        rental_item_id=item.id,
        customer_name=payload.customer_name,
        customer_phone=payload.customer_phone,
        start_at=payload.start_at,
        end_at=payload.end_at,
        billing_unit=payload.billing_unit,
        total_amount=total,
        status="CONFIRMED",
        notes=payload.notes,
    )
    db.add(booking)
    await db.commit()
    await db.refresh(booking)
    return RentalBookingOut(
        id=booking.id,
        rental_item_id=item.id,
        item_name=item.name,
        customer_name=booking.customer_name,
        customer_phone=booking.customer_phone,
        start_at=booking.start_at,
        end_at=booking.end_at,
        billing_unit=booking.billing_unit,
        total_amount=booking.total_amount,
        status=booking.status,
        notes=booking.notes,
    )
