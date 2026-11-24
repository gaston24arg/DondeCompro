from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import MerchantContext, require_pos_mode
from app.modules.quotes import service
from app.modules.quotes.schemas import (
    QuoteConvertRequest,
    QuoteCreateRequest,
    QuoteOut,
    QuoteStatusUpdate,
)
from app.modules.sales.schemas import SaleOut
from app.shared.enums import QuoteStatus

router = APIRouter(prefix="/merchant/quotes", tags=["Presupuestos"])


@router.post("", response_model=QuoteOut, status_code=status.HTTP_201_CREATED)
async def create_quote(
    payload: QuoteCreateRequest,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> QuoteOut:
    return await service.create_quote(db, ctx, payload)


@router.get("", response_model=list[QuoteOut])
async def list_quotes(
    status_filter: QuoteStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> list[QuoteOut]:
    return await service.list_quotes(db, ctx, status_filter=status_filter, limit=limit)


@router.get("/{quote_id}", response_model=QuoteOut)
async def get_quote(
    quote_id: UUID,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> QuoteOut:
    return await service.get_quote(db, ctx, quote_id)


@router.patch("/{quote_id}/status", response_model=QuoteOut)
async def update_quote_status(
    quote_id: UUID,
    payload: QuoteStatusUpdate,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> QuoteOut:
    return await service.update_quote_status(db, ctx, quote_id, payload.status)


@router.post("/{quote_id}/convert-to-sale", response_model=SaleOut)
async def convert_quote_to_sale(
    quote_id: UUID,
    payload: QuoteConvertRequest,
    ctx: MerchantContext = Depends(require_pos_mode),
    db: AsyncSession = Depends(get_db),
) -> SaleOut:
    """Convierte el presupuesto en venta POS en 1 clic, descontando stock de productos físicos."""
    return await service.convert_quote_to_sale(db, ctx, quote_id, payload)
