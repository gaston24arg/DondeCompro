"""Endpoints exclusivos de DBAdmin (gestión total de comercios/artículos SIN datos de pago)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import require_db_admin_or_global_admin
from app.modules.auth.models import User
from app.modules.inventory.models import MerchantProduct
from app.modules.merchants.models import Merchant
from app.services.content_moderation import assert_clean_text
from app.shared.enums import MerchantApprovalStatus, OperatingMode
from app.shared.utils import normalize_unit_type, normalize_upper

router = APIRouter(
    prefix="/dbadmin",
    tags=["DBAdmin — Gestión de Comercios y Catálogo (Sin Datos de Pago)"],
)


class DbAdminMerchantOut(BaseModel):
    """Vista comercial sin datos bancarios, Mercado Pago, tarjetas ni emails personales."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    business_name: str
    slug: str
    tax_id: str | None
    description: str | None
    address_text: str
    city: str
    province: str
    whatsapp_number: str
    operating_mode: OperatingMode
    show_prices: bool
    activo: bool
    en_funcionamiento: bool
    approval_status: MerchantApprovalStatus
    allow_negative_stock: bool
    created_at: datetime


class DbAdminMerchantUpdateIn(BaseModel):
    business_name: str | None = Field(default=None, min_length=2, max_length=180)
    description: str | None = None
    address_text: str | None = Field(default=None, min_length=3, max_length=255)
    city: str | None = Field(default=None, min_length=2, max_length=120)
    province: str | None = Field(default=None, min_length=2, max_length=120)
    whatsapp_number: str | None = Field(default=None, min_length=6, max_length=32)
    operating_mode: OperatingMode | None = None
    show_prices: bool | None = None
    activo: bool | None = None
    approval_status: MerchantApprovalStatus | None = None
    allow_negative_stock: bool | None = None

    @field_validator("business_name", "description")
    @classmethod
    def _clean_text(cls, v: str | None) -> str | None:
        return assert_clean_text(v, "comercio")


class DbAdminMerchantProductOut(BaseModel):
    id: UUID
    merchant_id: UUID
    master_product_id: UUID
    product_name: str
    brand: str | None
    barcode: str | None
    unit_type: str
    sale_price: Decimal | None
    cost_price: Decimal | None
    stock_qty: Decimal
    is_available: bool


class DbAdminMerchantProductUpdateIn(BaseModel):
    unit_type: str | None = None
    sale_price: Decimal | None = Field(default=None, ge=0)
    cost_price: Decimal | None = Field(default=None, ge=0)
    stock_qty: Decimal | None = None
    is_available: bool | None = None

    @field_validator("unit_type", mode="before")
    @classmethod
    def _norm_unit(cls, v: object) -> str | None:
        if v is None or not str(v).strip():
            return None
        return normalize_unit_type(str(v), default_if_empty=False)


@router.get("/merchants", response_model=list[DbAdminMerchantOut])
async def list_all_merchants_dbadmin(
    q: str | None = Query(default=None, description="Buscar por nombre, ciudad o provincia"),
    limit: int = Query(default=100, ge=1, le=500),
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[DbAdminMerchantOut]:
    """Lista todos los comercios sin exponer datos de pago, MP ni tarjetas."""
    stmt = select(Merchant)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                func.unaccent(Merchant.business_name).ilike(func.unaccent(pat)),
                func.unaccent(Merchant.city).ilike(func.unaccent(pat)),
                func.unaccent(Merchant.province).ilike(func.unaccent(pat)),
            )
        )
    rows = list(
        (await db.execute(stmt.order_by(Merchant.created_at.desc()).limit(limit))).scalars().all()
    )
    return [DbAdminMerchantOut.model_validate(m) for m in rows]


@router.patch("/merchants/{merchant_id}", response_model=DbAdminMerchantOut)
async def update_merchant_dbadmin(
    merchant_id: UUID,
    payload: DbAdminMerchantUpdateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> DbAdminMerchantOut:
    """Permite a DBAdmin corregir datos operativos de cualquier comercio."""
    merchant = (
        await db.execute(select(Merchant).where(Merchant.id == merchant_id))
    ).scalar_one_or_none()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comercio no encontrado.")

    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if field == "business_name" and value:
            setattr(merchant, field, normalize_upper(value) or value)
        elif field in ("city", "province") and value:
            setattr(merchant, field, normalize_upper(value) or value)
        else:
            setattr(merchant, field, value)

    await db.commit()
    await db.refresh(merchant)
    return DbAdminMerchantOut.model_validate(merchant)


@router.get("/merchants/{merchant_id}/products", response_model=list[DbAdminMerchantProductOut])
async def list_merchant_products_dbadmin(
    merchant_id: UUID,
    q: str | None = Query(default=None),
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[DbAdminMerchantProductOut]:
    """Lista los artículos de cualquier comercio para auditoría o corrección DBAdmin."""
    stmt = (
        select(MerchantProduct)
        .options(selectinload(MerchantProduct.master_product))
        .where(MerchantProduct.merchant_id == merchant_id)
    )
    rows = list((await db.execute(stmt)).scalars().all())
    out: list[DbAdminMerchantProductOut] = []
    q_up = normalize_upper(q)
    for mp in rows:
        name = mp.master_product.name if mp.master_product else str(mp.id)
        brand = mp.master_product.brand if mp.master_product else None
        barcode = mp.master_product.ean_barcode if mp.master_product else None
        if q_up and q_up not in name.upper() and q_up not in (brand or "").upper():
            continue
        out.append(
            DbAdminMerchantProductOut(
                id=mp.id,
                merchant_id=mp.merchant_id,
                master_product_id=mp.master_product_id,
                product_name=name,
                brand=brand,
                barcode=barcode,
                unit_type=mp.unit_type,
                sale_price=mp.sale_price,
                cost_price=mp.cost_price,
                stock_qty=mp.stock_qty,
                is_available=mp.is_available,
            )
        )
    return out


@router.patch(
    "/merchants/{merchant_id}/products/{product_id}",
    response_model=DbAdminMerchantProductOut,
)
async def update_merchant_product_dbadmin(
    merchant_id: UUID,
    product_id: UUID,
    payload: DbAdminMerchantProductUpdateIn,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> DbAdminMerchantProductOut:
    """Modifica precio, stock, disponibilidad o unidad de un artículo de cualquier comercio."""
    mp = (
        await db.execute(
            select(MerchantProduct)
            .options(selectinload(MerchantProduct.master_product))
            .where(
                MerchantProduct.id == product_id,
                MerchantProduct.merchant_id == merchant_id,
            )
        )
    ).scalar_one_or_none()
    if mp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artículo no encontrado en el comercio indicado.",
        )

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(mp, field, value)

    await db.commit()
    await db.refresh(mp)
    return DbAdminMerchantProductOut(
        id=mp.id,
        merchant_id=mp.merchant_id,
        master_product_id=mp.master_product_id,
        product_name=mp.master_product.name if mp.master_product else str(mp.id),
        brand=mp.master_product.brand if mp.master_product else None,
        barcode=mp.master_product.ean_barcode if mp.master_product else None,
        unit_type=mp.unit_type,
        sale_price=mp.sale_price,
        cost_price=mp.cost_price,
        stock_qty=mp.stock_qty,
        is_available=mp.is_available,
    )


@router.delete(
    "/merchants/{merchant_id}/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_merchant_product_dbadmin(
    merchant_id: UUID,
    product_id: UUID,
    _: User = Depends(require_db_admin_or_global_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Elimina un artículo de cualquier comercio."""
    mp = (
        await db.execute(
            select(MerchantProduct).where(
                MerchantProduct.id == product_id,
                MerchantProduct.merchant_id == merchant_id,
            )
        )
    ).scalar_one_or_none()
    if mp is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Artículo no encontrado en el comercio indicado.",
        )
    await db.delete(mp)
    await db.commit()
