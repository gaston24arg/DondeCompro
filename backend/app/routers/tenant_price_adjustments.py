"""Endpoints FastAPI para remarcación masiva de precios por porcentaje (Preview/Commit/Revert)."""

from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import MerchantContext, require_merchant_supervisor
from app.modules.inventory.price_adjustment_schemas import (
    BulkPriceCommitRequest,
    BulkPriceCommitResponse,
    BulkPriceHistoryResponse,
    BulkPricePreviewRequest,
    BulkPricePreviewResponse,
    BulkPriceRevertResponse,
)
from app.services import bulk_price_adjustment as service

router = APIRouter(
    prefix="/tenant/prices/bulk-adjust",
    tags=["Remarcación Masiva de Precios por Porcentaje"],
)


@router.post("/preview", response_model=BulkPricePreviewResponse)
async def preview_bulk_price_adjustment(
    payload: BulkPricePreviewRequest,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> BulkPricePreviewResponse:
    """Genera una vista previa segura (borrador TTL 24 hs) sin alterar precios reales."""
    return await service.create_bulk_price_preview(db, ctx, payload)


@router.post("/{batch_id}/commit", response_model=BulkPriceCommitResponse)
async def commit_bulk_price_adjustment(
    batch_id: UUID,
    payload: BulkPriceCommitRequest | None = Body(default=None),
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> BulkPriceCommitResponse:
    """Aplica de forma atómica (FOR UPDATE) el lote de remarcación y registra auditoría."""
    excluded = payload.excluded_product_ids if payload else None
    return await service.commit_bulk_price_batch(
        db, ctx, batch_id, excluded_product_ids=excluded
    )


@router.get("/history", response_model=BulkPriceHistoryResponse)
async def get_bulk_price_adjustment_history(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> BulkPriceHistoryResponse:
    """Historial paginado de remarcaciones confirmadas y revertidas del comercio."""
    return await service.list_bulk_price_history(db, ctx.merchant.id, limit=limit, offset=offset)


@router.post("/{batch_id}/revert", response_model=BulkPriceRevertResponse)
async def revert_bulk_price_adjustment(
    batch_id: UUID,
    ctx: MerchantContext = Depends(require_merchant_supervisor),
    db: AsyncSession = Depends(get_db),
) -> BulkPriceRevertResponse:
    """Revierte atómicamente los precios de un lote COMMITTED a sus valores anteriores."""
    return await service.revert_bulk_price_batch(db, ctx, batch_id)
