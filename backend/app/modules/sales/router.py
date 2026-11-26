from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import MerchantContext, require_pos_mode
from app.modules.sales import service
from app.modules.sales.schemas import (
    EarningsOverviewOut,
    LocalDemandOut,
    MerchantAnalyticsOut,
    SaleCreateRequest,
    SaleOut,
    SalePaymentIn,
    SalesSummaryOut,
)
from app.shared.enums import SaleStatus

router = APIRouter(prefix="/merchant/sales", tags=["Punto de Venta (POS)"])


@router.post("", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def create_sale(
    payload: SaleCreateRequest,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> SaleOut:
    sale = await service.create_sale(db, ctx, payload)
    return service.serialize_sale(sale)


@router.get("", response_model=list[SaleOut])
async def list_sales(
    status_filter: SaleStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> list[SaleOut]:
    return await service.list_sales(
        db, ctx.merchant.id, status_filter=status_filter, limit=limit, offset=offset
    )


@router.get("/summary", response_model=SalesSummaryOut)
async def sales_summary(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> SalesSummaryOut:
    return await service.get_sales_summary(
        db, ctx.merchant.id, date_from=date_from, date_to=date_to
    )


@router.get("/earnings-overview", response_model=EarningsOverviewOut)
async def earnings_overview(
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> EarningsOverviewOut:
    """Panel rápido de ganancias del día y del mes (respeta permisos del Supervisor)."""
    return await service.get_earnings_overview(db, ctx)


@router.get("/analytics", response_model=MerchantAnalyticsOut)
async def merchant_analytics(
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> MerchantAnalyticsOut:
    """Estadísticas de 30 días, gráficos, top productos, vendedores y alertas inteligentes."""
    return await service.get_merchant_analytics(db, ctx)


@router.get("/local-demand", response_model=LocalDemandOut)
async def merchant_local_demand(
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> LocalDemandOut:
    """Radar de demanda insatisfecha: qué buscan los vecinos en un radio de 5 km."""
    return await service.get_merchant_local_demand(db, ctx)


@router.get("/{sale_id}", response_model=SaleOut)
async def get_sale(
    sale_id: UUID,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> SaleOut:
    return await service.get_sale(db, ctx.merchant.id, sale_id)


@router.post("/{sale_id}/payments", response_model=SaleOut)
async def add_sale_payment(
    sale_id: UUID,
    payload: SalePaymentIn,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> SaleOut:
    return await service.add_manual_payment(db, ctx, sale_id, payload)


@router.post("/{sale_id}/cancel", response_model=SaleOut)
async def cancel_sale(
    sale_id: UUID,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> SaleOut:
    return await service.cancel_sale(db, ctx, sale_id)
