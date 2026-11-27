from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.catalog.global_models import CatalogRubro
from app.modules.catalog.models import Category, MasterProduct, MasterService, Rubro
from app.modules.catalog.schemas import (
    CategoryCreate,
    CategoryUpdate,
    MasterProductCreate,
    MasterProductOut,
    MasterProductUpdate,
    MasterServiceCreate,
    MasterServiceOut,
    MasterServiceUpdate,
    RubroCreate,
    RubroUpdate,
)
from app.shared.enums import CatalogStatus, CategoryScope
from app.shared.utils import slugify


def serialize_master_product(p: MasterProduct) -> MasterProductOut:
    out = MasterProductOut.model_validate(p)
    out.rubro_name = p.rubro.name if p.rubro else None
    return out


def serialize_master_service(s: MasterService) -> MasterServiceOut:
    out = MasterServiceOut.model_validate(s)
    out.rubro_name = s.rubro.name if s.rubro else None
    return out


# --- Rubros ---
async def list_rubros(db: AsyncSession, only_active: bool = True) -> list[Rubro]:
    """Lista los rubros comerciales sincronizando automáticamente los de catalog_rubros."""
    cat_rubros = (
        await db.execute(select(CatalogRubro).where(CatalogRubro.is_active.is_(True)))
    ).scalars().all()
    if cat_rubros:
        existing_rows = (await db.execute(select(Rubro.slug, Rubro.name))).all()
        existing_slugs = {r[0] for r in existing_rows}
        existing_names = {r[1].strip().lower() for r in existing_rows}
        added = False
        for cr in cat_rubros:
            if cr.slug not in existing_slugs and cr.name.strip().lower() not in existing_names:
                db.add(
                    Rubro(
                        name=cr.name.strip(),
                        slug=cr.slug,
                        description=f"Rubro sincronizado desde taxonomía global ({cr.name})",
                        is_active=True,
                    )
                )
                existing_slugs.add(cr.slug)
                existing_names.add(cr.name.strip().lower())
                added = True
        if added:
            await db.commit()

    stmt = select(Rubro)
    if only_active:
        stmt = stmt.where(Rubro.is_active.is_(True))
    stmt = stmt.order_by(Rubro.name.asc())
    return list((await db.execute(stmt)).scalars().all())


async def create_rubro(db: AsyncSession, data: RubroCreate) -> Rubro:
    slug = slugify(data.slug or data.name)
    exists = (await db.execute(select(Rubro).where(Rubro.slug == slug))).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe un rubro con slug '{slug}'.",
        )
    rubro = Rubro(
        name=data.name.strip(),
        slug=slug,
        description=data.description,
        is_active=True,
    )
    db.add(rubro)
    await db.commit()
    await db.refresh(rubro)
    return rubro


async def update_rubro(db: AsyncSession, rubro_id: UUID, data: RubroUpdate) -> Rubro:
    rubro = (await db.execute(select(Rubro).where(Rubro.id == rubro_id))).scalar_one_or_none()
    if rubro is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rubro no encontrado.")
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(rubro, field, value)
    await db.commit()
    await db.refresh(rubro)
    return rubro


async def _validate_rubro_exists(db: AsyncSession, rubro_id: UUID | None) -> None:
    if rubro_id is None:
        return
    exists = (await db.execute(select(Rubro.id).where(Rubro.id == rubro_id))).scalar_one_or_none()
    if exists is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rubro no encontrado.")


# --- Categorías ---
async def list_categories(
    db: AsyncSession,
    scope: CategoryScope | None = None,
    only_active: bool = True,
) -> list[Category]:
    stmt = select(Category)
    if only_active:
        stmt = stmt.where(Category.is_active.is_(True))
    if scope is not None:
        stmt = stmt.where(Category.scope.in_([scope, CategoryScope.BOTH]))
    stmt = stmt.order_by(Category.name.asc())
    return list((await db.execute(stmt)).scalars().all())


async def create_category(db: AsyncSession, data: CategoryCreate) -> Category:
    slug = slugify(data.slug or data.name)
    exists = (await db.execute(select(Category).where(Category.slug == slug))).scalar_one_or_none()
    if exists is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Ya existe una categoría con slug '{slug}'.",
        )

    cat = Category(
        parent_id=data.parent_id,
        scope=data.scope,
        name=data.name.strip(),
        slug=slug,
        icon=data.icon,
        is_active=True,
    )
    db.add(cat)
    await db.commit()
    await db.refresh(cat)
    return cat


async def update_category(db: AsyncSession, category_id: UUID, data: CategoryUpdate) -> Category:
    cat = (
        await db.execute(select(Category).where(Category.id == category_id))
    ).scalar_one_or_none()
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada."
        )

    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(cat, field, value)

    await db.commit()
    await db.refresh(cat)
    return cat


async def _validate_category_scope(
    db: AsyncSession, category_id: UUID, required_scope: CategoryScope
) -> Category:
    cat = (
        await db.execute(select(Category).where(Category.id == category_id))
    ).scalar_one_or_none()
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Categoría no encontrada."
        )
    if cat.scope not in (required_scope, CategoryScope.BOTH):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"La categoría '{cat.name}' no corresponde al ámbito {required_scope.value}.",
        )
    return cat


# --- Productos Maestros ---
async def list_master_products(
    db: AsyncSession,
    q: str | None = None,
    category_id: UUID | None = None,
    rubro_ids: list[UUID] | None = None,
    status_filter: CatalogStatus = CatalogStatus.ACTIVE,
    limit: int = 50,
    offset: int = 0,
) -> list[MasterProduct]:
    stmt = (
        select(MasterProduct)
        .options(selectinload(MasterProduct.rubro))
        .where(MasterProduct.status == status_filter)
    )
    if category_id is not None:
        stmt = stmt.where(MasterProduct.category_id == category_id)
    if rubro_ids:
        stmt = stmt.where(MasterProduct.rubro_id.in_(rubro_ids))
    if q and q.strip():
        term = q.strip().upper()
        ts_query = func.plainto_tsquery("spanish", func.unaccent(term))
        like_pattern = f"%{term}%"
        stmt = stmt.where(
            or_(
                MasterProduct.search_vector.op("@@")(ts_query),
                func.unaccent(MasterProduct.name).ilike(func.unaccent(like_pattern)),
                func.unaccent(func.coalesce(MasterProduct.brand, "")).ilike(
                    func.unaccent(like_pattern)
                ),
                MasterProduct.ean_barcode == term,
            )
        )
    stmt = stmt.order_by(MasterProduct.name.asc()).limit(limit).offset(offset)
    return list((await db.execute(stmt)).scalars().all())


async def create_master_product(
    db: AsyncSession,
    data: MasterProductCreate,
    initial_status: CatalogStatus = CatalogStatus.ACTIVE,
    suggested_by_merchant_id: UUID | None = None,
) -> MasterProduct:
    await _validate_category_scope(db, data.category_id, CategoryScope.PRODUCT)
    await _validate_rubro_exists(db, data.rubro_id)

    if data.ean_barcode:
        existing_ean = (
            await db.execute(
                select(MasterProduct).where(MasterProduct.ean_barcode == data.ean_barcode)
            )
        ).scalar_one_or_none()
        if existing_ean is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Ya existe un producto maestro con ese código de barras EAN.",
            )

    product = MasterProduct(
        category_id=data.category_id,
        rubro_id=data.rubro_id,
        name=data.name.strip(),
        brand=data.brand.strip() if data.brand else None,
        model=data.model.strip() if data.model else None,
        description=data.description,
        ean_barcode=data.ean_barcode,
        unit_measure=data.unit_measure,
        default_image_url=data.default_image_url,
        synonyms=[s.strip() for s in data.synonyms if s.strip()],
        status=initial_status,
        suggested_by_merchant_id=suggested_by_merchant_id,
    )
    db.add(product)
    await db.commit()
    return (
        await db.execute(
            select(MasterProduct)
            .options(selectinload(MasterProduct.rubro))
            .where(MasterProduct.id == product.id)
        )
    ).scalar_one()


async def update_master_product(
    db: AsyncSession, product_id: UUID, data: MasterProductUpdate
) -> MasterProduct:
    product = (
        await db.execute(
            select(MasterProduct)
            .options(selectinload(MasterProduct.rubro))
            .where(MasterProduct.id == product_id)
        )
    ).scalar_one_or_none()
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Producto maestro no encontrado."
        )

    updates = data.model_dump(exclude_unset=True)
    if "category_id" in updates and updates["category_id"] is not None:
        await _validate_category_scope(db, updates["category_id"], CategoryScope.PRODUCT)
    if "rubro_id" in updates:
        await _validate_rubro_exists(db, updates["rubro_id"])

    for field, value in updates.items():
        setattr(product, field, value)

    await db.commit()
    return (
        await db.execute(
            select(MasterProduct)
            .options(selectinload(MasterProduct.rubro))
            .where(MasterProduct.id == product.id)
        )
    ).scalar_one()


# --- Servicios Maestros ---
async def list_master_services(
    db: AsyncSession,
    q: str | None = None,
    category_id: UUID | None = None,
    rubro_ids: list[UUID] | None = None,
    status_filter: CatalogStatus = CatalogStatus.ACTIVE,
    limit: int = 50,
    offset: int = 0,
) -> list[MasterService]:
    stmt = (
        select(MasterService)
        .options(selectinload(MasterService.rubro))
        .where(MasterService.status == status_filter)
    )
    if category_id is not None:
        stmt = stmt.where(MasterService.category_id == category_id)
    if rubro_ids:
        stmt = stmt.where(MasterService.rubro_id.in_(rubro_ids))
    if q and q.strip():
        term = q.strip()
        ts_query = func.plainto_tsquery("spanish", func.unaccent(term))
        like_pattern = f"%{term}%"
        stmt = stmt.where(
            or_(
                MasterService.search_vector.op("@@")(ts_query),
                func.unaccent(MasterService.name).ilike(func.unaccent(like_pattern)),
            )
        )
    stmt = stmt.order_by(MasterService.name.asc()).limit(limit).offset(offset)
    return list((await db.execute(stmt)).scalars().all())


async def create_master_service(
    db: AsyncSession,
    data: MasterServiceCreate,
    initial_status: CatalogStatus = CatalogStatus.ACTIVE,
    suggested_by_merchant_id: UUID | None = None,
) -> MasterService:
    await _validate_category_scope(db, data.category_id, CategoryScope.SERVICE)
    await _validate_rubro_exists(db, data.rubro_id)

    service_obj = MasterService(
        category_id=data.category_id,
        rubro_id=data.rubro_id,
        name=data.name.strip(),
        description=data.description,
        billing_unit=data.billing_unit,
        default_duration_minutes=data.default_duration_minutes,
        is_home_service_eligible=data.is_home_service_eligible,
        default_image_url=data.default_image_url,
        synonyms=[s.strip() for s in data.synonyms if s.strip()],
        status=initial_status,
        suggested_by_merchant_id=suggested_by_merchant_id,
    )
    db.add(service_obj)
    await db.commit()
    return (
        await db.execute(
            select(MasterService)
            .options(selectinload(MasterService.rubro))
            .where(MasterService.id == service_obj.id)
        )
    ).scalar_one()


async def update_master_service(
    db: AsyncSession, service_id: UUID, data: MasterServiceUpdate
) -> MasterService:
    service_obj = (
        await db.execute(
            select(MasterService)
            .options(selectinload(MasterService.rubro))
            .where(MasterService.id == service_id)
        )
    ).scalar_one_or_none()
    if service_obj is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Servicio maestro no encontrado."
        )

    updates = data.model_dump(exclude_unset=True)
    if "category_id" in updates and updates["category_id"] is not None:
        await _validate_category_scope(db, updates["category_id"], CategoryScope.SERVICE)
    if "rubro_id" in updates:
        await _validate_rubro_exists(db, updates["rubro_id"])

    for field, value in updates.items():
        setattr(service_obj, field, value)

    await db.commit()
    return (
        await db.execute(
            select(MasterService)
            .options(selectinload(MasterService.rubro))
            .where(MasterService.id == service_obj.id)
        )
    ).scalar_one()
