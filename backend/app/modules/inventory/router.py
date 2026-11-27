from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    get_current_merchant_context,
    require_merchant_supervisor,
    require_pos_mode,
)
from app.modules.catalog.schemas import MasterProductOut, MasterServiceOut
from app.modules.inventory import service
from app.modules.inventory.schemas import (
    BulkPriceUpdateRequest,
    BulkPriceUpdateResponse,
    MerchantProductBulkSelectRequest,
    MerchantProductOut,
    MerchantProductUpdate,
    MerchantServiceBulkSelectRequest,
    MerchantServiceOut,
    MerchantServiceUpdate,
    QuickCreateProductRequest,
    StockAdjustmentRequest,
    StockMovementOut,
)

router = APIRouter(prefix="/merchant/catalog", tags=["Oferta del Comercio (Productos y Servicios)"])


@router.get("/available-master-products", response_model=list[MasterProductOut])
async def available_master_products(
    q: str | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[MasterProductOut]:
    """Lista únicamente los productos maestros correspondientes a los rubros del comercio."""
    return await service.list_available_master_products_for_merchant(
        db, ctx.merchant.id, q=q, limit=limit
    )


@router.get("/available-master-services", response_model=list[MasterServiceOut])
async def available_master_services(
    q: str | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[MasterServiceOut]:
    """Lista únicamente los servicios maestros correspondientes a los rubros del comercio."""
    return await service.list_available_master_services_for_merchant(
        db, ctx.merchant.id, q=q, limit=limit
    )


@router.get("/products", response_model=list[MerchantProductOut])
async def list_my_products(
    only_available: bool = False,
    unit_type: str | None = Query(default=None, description="Filtrar por tipo de unidad"),
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[MerchantProductOut]:
    return await service.list_merchant_products(
        db, ctx.merchant.id, only_available=only_available, unit_type=unit_type
    )


@router.post(
    "/products/bulk-select",
    response_model=list[MerchantProductOut],
    status_code=status.HTTP_200_OK,
)
async def bulk_select_products(
    payload: MerchantProductBulkSelectRequest,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[MerchantProductOut]:
    """Selecciona o actualiza masivamente productos desde la tabla general master_products."""
    return await service.bulk_select_products(db, ctx, payload.items)


@router.post(
    "/products/create-new",
    response_model=MerchantProductOut,
    status_code=status.HTTP_201_CREATED,
)
async def quick_create_product(
    payload: QuickCreateProductRequest,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MerchantProductOut:
    """Crea un artículo nuevo y lo carga al local (Vendedor y Supervisor)."""
    return await service.quick_create_and_attach_product(db, ctx, payload)


@router.patch("/products/{merchant_product_id}", response_model=MerchantProductOut)
async def update_my_product(
    merchant_product_id: UUID,
    payload: MerchantProductUpdate,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MerchantProductOut:
    return await service.update_merchant_product(db, ctx, merchant_product_id, payload)


@router.delete("/products/{merchant_product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_product(
    merchant_product_id: UUID,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    await service.delete_merchant_product(db, ctx, merchant_product_id)


@router.get("/services", response_model=list[MerchantServiceOut])
async def list_my_services(
    only_available: bool = False,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[MerchantServiceOut]:
    return await service.list_merchant_services(db, ctx.merchant.id, only_available=only_available)


@router.post(
    "/services/bulk-select",
    response_model=list[MerchantServiceOut],
    status_code=status.HTTP_200_OK,
)
async def bulk_select_services(
    payload: MerchantServiceBulkSelectRequest,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> list[MerchantServiceOut]:
    """Selecciona o actualiza masivamente servicios desde la tabla general master_services."""
    return await service.bulk_select_services(db, ctx, payload.items)


@router.patch("/services/{merchant_service_id}", response_model=MerchantServiceOut)
async def update_my_service(
    merchant_service_id: UUID,
    payload: MerchantServiceUpdate,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> MerchantServiceOut:
    return await service.update_merchant_service(db, ctx, merchant_service_id, payload)


@router.delete("/services/{merchant_service_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_my_service(
    merchant_service_id: UUID,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    await service.delete_merchant_service(db, ctx, merchant_service_id)


# --- Endpoints POS: Kardex de Stock y Actualización Masiva de Precios ---
pos_inventory_router = APIRouter(
    prefix="/merchant/inventory", tags=["Stock (Kardex) y Precios Masivos"]
)


@pos_inventory_router.post(
    "/stock/adjust", response_model=StockMovementOut, status_code=status.HTTP_201_CREATED
)
async def adjust_stock(
    payload: StockAdjustmentRequest,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> StockMovementOut:
    return await service.adjust_stock(db, ctx, payload)


@pos_inventory_router.get("/stock/movements", response_model=list[StockMovementOut])
async def list_stock_movements(
    merchant_product_id: UUID | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> list[StockMovementOut]:
    return await service.list_stock_movements(
        db, ctx.merchant.id, merchant_product_id=merchant_product_id, limit=limit
    )


@pos_inventory_router.get("/stock/low-alerts", response_model=list[MerchantProductOut])
async def list_low_stock_alerts(
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> list[MerchantProductOut]:
    return await service.list_low_stock_alerts(db, ctx.merchant.id)


@pos_inventory_router.post("/prices/bulk-update", response_model=BulkPriceUpdateResponse)
async def bulk_update_prices(
    payload: BulkPriceUpdateRequest,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> BulkPriceUpdateResponse:
    return await service.bulk_update_prices(db, ctx, payload)
