from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    get_current_merchant_context,
    require_global_admin,
)
from app.modules.auth.models import User
from app.modules.catalog import service
from app.modules.catalog.schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    MasterProductCreate,
    MasterProductOut,
    MasterProductUpdate,
    MasterServiceCreate,
    MasterServiceOut,
    MasterServiceUpdate,
    RubroCreate,
    RubroOut,
    RubroUpdate,
)
from app.shared.enums import CatalogStatus, CategoryScope

router = APIRouter(prefix="/catalog", tags=["Catálogo Maestro (Rubros, Productos y Servicios)"])


# --- Rubros ---
@router.get("/rubros", response_model=list[RubroOut])
async def list_rubros(db: AsyncSession = Depends(get_db)) -> list[RubroOut]:
    rows = await service.list_rubros(db)
    return [RubroOut.model_validate(r) for r in rows]


@router.post("/admin/rubros", response_model=RubroOut, status_code=status.HTTP_201_CREATED)
async def admin_create_rubro(
    payload: RubroCreate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> RubroOut:
    return RubroOut.model_validate(await service.create_rubro(db, payload))


@router.patch("/admin/rubros/{rubro_id}", response_model=RubroOut)
async def admin_update_rubro(
    rubro_id: UUID,
    payload: RubroUpdate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> RubroOut:
    return RubroOut.model_validate(await service.update_rubro(db, rubro_id, payload))


# --- Lectura pública / Comercios ---
@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(
    scope: CategoryScope | None = None,
    db: AsyncSession = Depends(get_db),
) -> list[CategoryOut]:
    rows = await service.list_categories(db, scope=scope)
    return [CategoryOut.model_validate(r) for r in rows]


@router.get("/products", response_model=list[MasterProductOut])
async def search_master_products(
    q: str | None = Query(default=None, description="Texto libre, marca o código EAN"),
    category_id: UUID | None = None,
    rubro_ids: list[UUID] | None = Query(default=None, description="Filtrar por uno o más rubros"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[MasterProductOut]:
    rows = await service.list_master_products(
        db,
        q=q,
        category_id=category_id,
        rubro_ids=rubro_ids,
        status_filter=CatalogStatus.ACTIVE,
        limit=limit,
        offset=offset,
    )
    return [service.serialize_master_product(r) for r in rows]


@router.get("/services", response_model=list[MasterServiceOut])
async def search_master_services(
    q: str | None = Query(default=None, description="Nombre o sinónimo del servicio"),
    category_id: UUID | None = None,
    rubro_ids: list[UUID] | None = Query(default=None, description="Filtrar por uno o más rubros"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> list[MasterServiceOut]:
    rows = await service.list_master_services(
        db,
        q=q,
        category_id=category_id,
        rubro_ids=rubro_ids,
        status_filter=CatalogStatus.ACTIVE,
        limit=limit,
        offset=offset,
    )
    return [service.serialize_master_service(r) for r in rows]


# --- Sugerencias enviadas por Comercios ---
@router.post(
    "/products/suggest", response_model=MasterProductOut, status_code=status.HTTP_201_CREATED
)
async def suggest_master_product(
    payload: MasterProductCreate,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MasterProductOut:
    obj = await service.create_master_product(
        db,
        payload,
        initial_status=CatalogStatus.PENDING_REVIEW,
        suggested_by_merchant_id=ctx.merchant.id,
    )
    return service.serialize_master_product(obj)


@router.post(
    "/services/suggest", response_model=MasterServiceOut, status_code=status.HTTP_201_CREATED
)
async def suggest_master_service(
    payload: MasterServiceCreate,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MasterServiceOut:
    obj = await service.create_master_service(
        db,
        payload,
        initial_status=CatalogStatus.PENDING_REVIEW,
        suggested_by_merchant_id=ctx.merchant.id,
    )
    return service.serialize_master_service(obj)


# --- Administración Global ---
@router.post(
    "/admin/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED
)
async def admin_create_category(
    payload: CategoryCreate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> CategoryOut:
    return CategoryOut.model_validate(await service.create_category(db, payload))


@router.patch("/admin/categories/{category_id}", response_model=CategoryOut)
async def admin_update_category(
    category_id: UUID,
    payload: CategoryUpdate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> CategoryOut:
    return CategoryOut.model_validate(await service.update_category(db, category_id, payload))


@router.post(
    "/admin/products", response_model=MasterProductOut, status_code=status.HTTP_201_CREATED
)
async def admin_create_product(
    payload: MasterProductCreate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MasterProductOut:
    return service.serialize_master_product(
        await service.create_master_product(db, payload, initial_status=CatalogStatus.ACTIVE)
    )


@router.patch("/admin/products/{product_id}", response_model=MasterProductOut)
async def admin_update_product(
    product_id: UUID,
    payload: MasterProductUpdate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MasterProductOut:
    return service.serialize_master_product(
        await service.update_master_product(db, product_id, payload)
    )


@router.get("/admin/products/pending", response_model=list[MasterProductOut])
async def admin_pending_products(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[MasterProductOut]:
    rows = await service.list_master_products(
        db, status_filter=CatalogStatus.PENDING_REVIEW, limit=200
    )
    return [service.serialize_master_product(r) for r in rows]


@router.post("/admin/products/{product_id}/approve", response_model=MasterProductOut)
async def admin_approve_product(
    product_id: UUID,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MasterProductOut:
    return service.serialize_master_product(
        await service.update_master_product(
            db, product_id, MasterProductUpdate(status=CatalogStatus.ACTIVE)
        )
    )


@router.post(
    "/admin/services", response_model=MasterServiceOut, status_code=status.HTTP_201_CREATED
)
async def admin_create_service(
    payload: MasterServiceCreate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MasterServiceOut:
    return service.serialize_master_service(
        await service.create_master_service(db, payload, initial_status=CatalogStatus.ACTIVE)
    )


@router.patch("/admin/services/{service_id}", response_model=MasterServiceOut)
async def admin_update_service(
    service_id: UUID,
    payload: MasterServiceUpdate,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MasterServiceOut:
    return service.serialize_master_service(
        await service.update_master_service(db, service_id, payload)
    )


@router.get("/admin/services/pending", response_model=list[MasterServiceOut])
async def admin_pending_services(
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> list[MasterServiceOut]:
    rows = await service.list_master_services(
        db, status_filter=CatalogStatus.PENDING_REVIEW, limit=200
    )
    return [service.serialize_master_service(r) for r in rows]


@router.post("/admin/services/{service_id}/approve", response_model=MasterServiceOut)
async def admin_approve_service(
    service_id: UUID,
    _: User = Depends(require_global_admin),
    db: AsyncSession = Depends(get_db),
) -> MasterServiceOut:
    return service.serialize_master_service(
        await service.update_master_service(
            db, service_id, MasterServiceUpdate(status=CatalogStatus.ACTIVE)
        )
    )
