"""Endpoints FastAPI para ajustes manuales de stock y consulta/exportación de Kardex."""

from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    get_current_merchant_context,
    require_merchant_supervisor,
)
from app.modules.inventory.kardex_schemas import (
    KardexListOut,
    StockAdjustmentBatchIn,
    StockAdjustmentBatchOut,
)
from app.services import stock_kardex as service

router = APIRouter(
    prefix="/tenant/stock",
    tags=["Ajustes Manuales de Stock y Kardex"],
)


@router.post("/adjustments", response_model=StockAdjustmentBatchOut)
async def create_manual_stock_adjustments(
    payload: StockAdjustmentBatchIn,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> StockAdjustmentBatchOut:
    """Ejecuta uno o más ajustes manuales de stock (DELTA / SET_STOCK) con Kardex atómico."""
    return await service.apply_manual_stock_adjustments(db, ctx, payload)


@router.get("/kardex", response_model=KardexListOut)
async def get_stock_kardex(
    product_id: UUID | None = Query(default=None, description="Filtrar por artículo del comercio"),
    barcode: str | None = Query(default=None, description="Filtrar por código de barras"),
    movement_type: str | None = Query(
        default=None, description="Filtrar por tipo de movimiento (insensible a mayús/minús)"
    ),
    unit_type: str | None = Query(
        default=None, description="Filtrar por tipo de unidad (insensible a mayús/minús)"
    ),
    q: str | None = Query(
        default=None, description="Búsqueda de texto en nombre, código, motivo o notas"
    ),
    date_from: datetime | None = Query(default=None, description="Fecha/hora inicio (ISO 8601)"),
    date_to: datetime | None = Query(default=None, description="Fecha/hora fin (ISO 8601)"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> KardexListOut:
    """Consulta paginada de movimientos de Kardex (más recientes primero)."""
    return await service.list_kardex_movements(
        db,
        tenant_id=ctx.merchant.id,
        product_id=product_id,
        barcode=barcode,
        movement_type=movement_type,
        unit_type=unit_type,
        q=q,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )


@router.get("/kardex/export")
async def export_stock_kardex_csv(
    product_id: UUID | None = Query(default=None),
    barcode: str | None = Query(default=None),
    movement_type: str | None = Query(default=None),
    unit_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    date_from: datetime | None = Query(default=None),
    date_to: datetime | None = Query(default=None),
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Descarga un archivo CSV con los movimientos de Kardex filtrados."""
    csv_bytes = await service.export_kardex_csv(
        db,
        tenant_id=ctx.merchant.id,
        product_id=product_id,
        barcode=barcode,
        movement_type=movement_type,
        unit_type=unit_type,
        q=q,
        date_from=date_from,
        date_to=date_to,
    )
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="kardex_stock.csv"'},
    )
