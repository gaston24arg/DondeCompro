from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.shared.enums import ReviewStatus


class ReviewCreateRequest(BaseModel):
    merchant_id: UUID
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1500)
    review_token: str | None = Field(
        default=None,
        max_length=64,
        description="Código del ticket POS para marcar la reseña como compra verificada",
    )


class ReviewReplyRequest(BaseModel):
    reply: str = Field(min_length=2, max_length=1000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    merchant_id: UUID
    consumer_id: UUID
    consumer_name: str
    sale_id: UUID | None
    rating: int
    comment: str | None
    is_verified_purchase: bool
    merchant_reply: str | None
    replied_at: datetime | None
    status: ReviewStatus
    created_at: datetime


class MerchantReviewsListOut(BaseModel):
    merchant_id: UUID
    rating_avg: Decimal
    review_count: int
    reviews: list[ReviewOut]
