from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.services.content_moderation import assert_clean_text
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

    @field_validator("comment")
    @classmethod
    def _moderate_comment(cls, v: str | None) -> str | None:
        return assert_clean_text(v, "comentario")


class ReviewReplyRequest(BaseModel):
    reply: str = Field(min_length=2, max_length=1000)

    @field_validator("reply")
    @classmethod
    def _moderate_reply(cls, v: str) -> str:
        assert_clean_text(v, "respuesta")
        return v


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
