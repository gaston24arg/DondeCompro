from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import MerchantContext
from app.modules.auth.models import User
from app.modules.merchants.models import Merchant
from app.modules.reviews.models import Review
from app.modules.reviews.schemas import (
    MerchantReviewsListOut,
    ReviewCreateRequest,
    ReviewOut,
)
from app.modules.sales.models import Sale
from app.shared.enums import ReviewStatus, SaleStatus


async def _recalculate_merchant_rating(db: AsyncSession, merchant: Merchant) -> None:
    row = (
        await db.execute(
            select(func.count(Review.id), func.avg(Review.rating)).where(
                Review.merchant_id == merchant.id,
                Review.status == ReviewStatus.PUBLISHED,
            )
        )
    ).one()
    count = int(row[0] or 0)
    avg = (
        Decimal(str(row[1])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if row[1]
        else Decimal("0.00")
    )
    merchant.review_count = count
    merchant.rating_avg = avg


async def create_review(db: AsyncSession, consumer: User, req: ReviewCreateRequest) -> ReviewOut:
    merchant = (
        await db.execute(
            select(Merchant).where(Merchant.id == req.merchant_id, Merchant.is_active.is_(True))
        )
    ).scalar_one_or_none()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comercio no encontrado.")

    sale_id: UUID | None = None
    is_verified = False

    if req.review_token:
        sale = (
            await db.execute(
                select(Sale).where(
                    Sale.review_token == req.review_token.strip(),
                    Sale.merchant_id == merchant.id,
                )
            )
        ).scalar_one_or_none()
        if sale is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="El código de ticket (review_token) no es válido para este comercio.",
            )
        if sale.status == SaleStatus.CANCELLED:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No se puede reseñar una compra anulada.",
            )
        existing_for_sale = (
            await db.execute(select(Review).where(Review.sale_id == sale.id))
        ).scalar_one_or_none()
        if existing_for_sale is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Esta compra ya fue reseñada anteriormente.",
            )
        sale_id = sale.id
        is_verified = True
    else:
        # Anti-spam para reseñas sin ticket POS (1 cada 30 días por comercio/usuario)
        cooldown_since = datetime.now(UTC) - timedelta(days=30)
        recent = (
            await db.execute(
                select(Review).where(
                    Review.merchant_id == merchant.id,
                    Review.consumer_id == consumer.id,
                    Review.is_verified_purchase.is_(False),
                    Review.created_at >= cooldown_since,
                )
            )
        ).scalar_one_or_none()
        if recent is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Ya dejaste una reseña reciente para este comercio "
                    "(límite: 1 cada 30 días sin ticket)."
                ),
            )

    review = Review(
        merchant_id=merchant.id,
        consumer_id=consumer.id,
        sale_id=sale_id,
        rating=req.rating,
        comment=req.comment.strip() if req.comment else None,
        is_verified_purchase=is_verified,
        status=ReviewStatus.PUBLISHED,
    )
    db.add(review)
    await db.flush()
    await _recalculate_merchant_rating(db, merchant)
    await db.commit()
    await db.refresh(review)

    return ReviewOut(
        id=review.id,
        merchant_id=review.merchant_id,
        consumer_id=review.consumer_id,
        consumer_name=consumer.full_name,
        sale_id=review.sale_id,
        rating=review.rating,
        comment=review.comment,
        is_verified_purchase=review.is_verified_purchase,
        merchant_reply=review.merchant_reply,
        replied_at=review.replied_at,
        status=review.status,
        created_at=review.created_at,
    )


async def list_merchant_reviews(
    db: AsyncSession, merchant_id: UUID, limit: int = 50, offset: int = 0
) -> MerchantReviewsListOut:
    merchant = (
        await db.execute(select(Merchant).where(Merchant.id == merchant_id))
    ).scalar_one_or_none()
    if merchant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Comercio no encontrado.")

    stmt = (
        select(Review, User.full_name)
        .join(User, User.id == Review.consumer_id)
        .where(Review.merchant_id == merchant_id, Review.status == ReviewStatus.PUBLISHED)
        .order_by(Review.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = (await db.execute(stmt)).all()
    items = [
        ReviewOut(
            id=r.id,
            merchant_id=r.merchant_id,
            consumer_id=r.consumer_id,
            consumer_name=full_name,
            sale_id=r.sale_id,
            rating=r.rating,
            comment=r.comment,
            is_verified_purchase=r.is_verified_purchase,
            merchant_reply=r.merchant_reply,
            replied_at=r.replied_at,
            status=r.status,
            created_at=r.created_at,
        )
        for r, full_name in rows
    ]
    return MerchantReviewsListOut(
        merchant_id=merchant.id,
        rating_avg=merchant.rating_avg,
        review_count=merchant.review_count,
        reviews=items,
    )


async def reply_to_review(
    db: AsyncSession, ctx: MerchantContext, review_id: UUID, reply_text: str
) -> ReviewOut:
    row = (
        await db.execute(
            select(Review, User.full_name)
            .join(User, User.id == Review.consumer_id)
            .where(Review.id == review_id, Review.merchant_id == ctx.merchant.id)
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Reseña no encontrada.")

    review, full_name = row
    review.merchant_reply = reply_text.strip()
    review.replied_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(review)

    return ReviewOut(
        id=review.id,
        merchant_id=review.merchant_id,
        consumer_id=review.consumer_id,
        consumer_name=full_name,
        sale_id=review.sale_id,
        rating=review.rating,
        comment=review.comment,
        is_verified_purchase=review.is_verified_purchase,
        merchant_reply=review.merchant_reply,
        replied_at=review.replied_at,
        status=review.status,
        created_at=review.created_at,
    )
