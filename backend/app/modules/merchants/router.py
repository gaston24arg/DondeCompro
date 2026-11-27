from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    get_current_merchant_context,
    get_current_user,
    require_merchant_supervisor,
)
from app.modules.auth.models import User
from app.modules.merchants import service
from app.modules.merchants.schemas import (
    MerchantCreate,
    MerchantHourIn,
    MerchantOut,
    MerchantPublicProfileOut,
    MerchantUpdate,
    StaffCreateRequest,
    StaffListResponse,
    StaffMemberOut,
    StaffUpdateRequest,
)
from app.services.content_moderation import check_image_content

router = APIRouter(prefix="/merchants", tags=["Comercios, Horarios y Sub-usuarios"])


@router.post("", response_model=MerchantOut, status_code=status.HTTP_201_CREATED)
async def create_merchant(
    payload: MerchantCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MerchantOut:
    return await service.create_merchant(db, current_user, payload)


@router.get("/mine", response_model=list[MerchantOut])
async def list_my_merchants(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MerchantOut]:
    return await service.list_user_merchants(db, current_user.id)


@router.get("/current", response_model=MerchantOut)
async def get_current_merchant(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MerchantOut:
    return await service.serialize_merchant(db, ctx.merchant, my_role=ctx.merchant_role)


@router.patch("/current", response_model=MerchantOut)
async def update_current_merchant(
    payload: MerchantUpdate,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MerchantOut:
    return await service.update_merchant(db, ctx.merchant, payload)


@router.post("/current/media/{kind}", response_model=MerchantOut)
async def upload_merchant_media(
    kind: Literal["storefront", "logo"],
    file: UploadFile = File(...),
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MerchantOut:
    """Sube y modera la foto de fachada (storefront) o logo del comercio para facturas ARCA."""
    data = await file.read()
    mod = await check_image_content(
        data,
        content_type=file.content_type,
        filename=file.filename,
    )
    if not mod.allowed or not mod.detected_format:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=mod.reason or "La imagen no cumple con las políticas de contenido.",
        )

    ext_map = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}
    ext = ext_map.get(mod.detected_format, "jpg")
    dest_dir = Path("uploads") / "merchants"
    dest_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{ctx.merchant.id}_{kind}.{ext}"
    (dest_dir / filename).write_bytes(data)

    public_url = f"/uploads/merchants/{filename}"
    if kind == "storefront":
        ctx.merchant.storefront_image_url = public_url
    else:
        ctx.merchant.logo_image_url = public_url

    await db.commit()
    await db.refresh(ctx.merchant)
    return await service.serialize_merchant(db, ctx.merchant, my_role=ctx.merchant_role)


@router.put("/current/hours", response_model=MerchantOut)
async def replace_current_merchant_hours(
    hours: list[MerchantHourIn],
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MerchantOut:
    return await service.replace_merchant_hours(db, ctx.merchant, hours)


@router.put("/current/rubros", response_model=MerchantOut)
async def replace_current_merchant_rubros(
    rubro_ids: list[UUID],
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> MerchantOut:
    """Asigna uno o más rubros al comercio actual."""
    return await service.replace_merchant_rubros(db, ctx.merchant, rubro_ids)


# --- Sub-usuarios del Comercio (Máx. 6: 1 Supervisor + Vendedores) ---
@router.get("/current/staff", response_model=StaffListResponse)
async def list_staff(
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> StaffListResponse:
    return await service.list_staff_members(db, ctx.merchant.id)


@router.post("/current/staff", response_model=StaffMemberOut, status_code=status.HTTP_201_CREATED)
async def create_staff(
    payload: StaffCreateRequest,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> StaffMemberOut:
    """Crea un sub-usuario del comercio (1 Supervisor + hasta 5 Vendedores, máx. 6 total)."""
    return await service.create_staff_member(db, ctx.merchant.id, payload)


@router.patch("/current/staff/{member_id}", response_model=StaffMemberOut)
async def update_staff(
    member_id: UUID,
    payload: StaffUpdateRequest,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> StaffMemberOut:
    return await service.update_staff_member(db, ctx.merchant.id, member_id, payload)


@router.delete("/current/staff/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_staff(
    member_id: UUID,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> None:
    await service.delete_staff_member(db, ctx.merchant.id, member_id)


@router.get("/{merchant_id}/public", response_model=MerchantPublicProfileOut)
async def get_public_merchant_profile(
    merchant_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> MerchantPublicProfileOut:
    return await service.get_public_merchant_profile(db, merchant_id)
