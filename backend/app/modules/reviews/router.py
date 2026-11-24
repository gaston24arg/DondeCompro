from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    MerchantContext,
    get_current_merchant_context,
    get_current_user,
)
from app.modules.auth.models import User
from app.modules.reviews import service
from app.modules.reviews.schemas import (
    MerchantReviewsListOut,
    ReviewCreateRequest,
    ReviewOut,
    ReviewReplyRequest,
)

router = APIRouter(tags=["Reseñas de Comercios"])


@router.post("/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
async def create_review(
    payload: ReviewCreateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ReviewOut:
    """Publica una reseña sobre un comercio (verificada si incluye review_token)."""
    return await service.create_review(db, current_user, payload)


@router.get("/merchants/{merchant_id}/reviews", response_model=MerchantReviewsListOut)
async def list_merchant_reviews(
    merchant_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> MerchantReviewsListOut:
    return await service.list_merchant_reviews(db, merchant_id, limit=limit, offset=offset)


@router.post("/merchant/reviews/{review_id}/reply", response_model=ReviewOut)
async def reply_review(
    review_id: UUID,
    payload: ReviewReplyRequest,
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> ReviewOut:
    return await service.reply_to_review(db, ctx, review_id, payload.reply)
