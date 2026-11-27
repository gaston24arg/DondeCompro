"""Endpoints de encuesta post-búsqueda del consumidor e inteligencia por rubro para comercios."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import MerchantContext, get_current_merchant_context, get_current_user
from app.modules.auth.models import User
from app.modules.geo.models import SearchDemandLog, SearchFeedbackLog
from app.modules.merchants.models import Merchant, MerchantRubro
from app.modules.reviews.models import Review
from app.modules.sales.models import Sale, SaleItem
from app.services.content_moderation import assert_clean_text
from app.shared.enums import ReviewStatus, SaleStatus
from app.shared.geo import make_geography_point
from app.shared.utils import normalize_upper

router = APIRouter(tags=["Encuesta Post-Búsqueda e Inteligencia de Demanda"])


class SearchFeedbackIn(BaseModel):
    search_terms: list[str] = Field(..., min_length=1, max_length=5)
    scope: str = Field(default="ALL", max_length=16)
    found: bool
    merchant_id: UUID | None = None
    rating: int | None = Field(default=None, ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1200)
    unmet_item_name: str | None = Field(default=None, max_length=255)
    city: str | None = Field(default=None, max_length=120)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("comment", "unmet_item_name")
    @classmethod
    def _moderate(cls, v: str | None) -> str | None:
        return assert_clean_text(v, "reseña o sugerencia")


class SearchFeedbackOut(BaseModel):
    id: UUID
    found: bool
    review_created: bool
    message: str


class RubroTopItemOut(BaseModel):
    name: str
    count: int


class RubroInsightsOut(BaseModel):
    rubro_names: list[str]
    top_sold_in_rubro: list[RubroTopItemOut]
    top_searched_found: list[RubroTopItemOut]
    top_searched_unmet: list[RubroTopItemOut]


@router.post("/consumer/search-feedback", response_model=SearchFeedbackOut)
async def submit_search_feedback(
    payload: SearchFeedbackIn,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SearchFeedbackOut:
    """
    Registra respuesta a '¿Encontraste lo que buscabas?':
    - found=True + merchant_id + rating -> crea reseña para el local y recalcula su promedio.
    - found=False -> registra demanda insatisfecha en el sistema para el radar de comercios.
    """
    terms_upper = ", ".join(
        normalize_upper(t) or t.strip().upper() for t in payload.search_terms if t.strip()
    )
    unmet_upper = normalize_upper(payload.unmet_item_name) if not payload.found else None
    review_created = False

    if payload.found and payload.merchant_id is not None:
        merchant = (
            await db.execute(select(Merchant).where(Merchant.id == payload.merchant_id))
        ).scalar_one_or_none()
        if merchant is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="El comercio seleccionado no existe.",
            )
        if payload.rating is not None:
            review = Review(
                merchant_id=merchant.id,
                consumer_id=current_user.id,
                rating=payload.rating,
                comment=payload.comment.strip() if payload.comment else None,
                is_verified_purchase=False,
                status=ReviewStatus.PUBLISHED,
            )
            db.add(review)
            await db.flush()
            # Recalcular rating_avg y review_count del comercio
            agg = (
                await db.execute(
                    select(func.avg(Review.rating), func.count(Review.id)).where(
                        Review.merchant_id == merchant.id,
                        Review.status == ReviewStatus.PUBLISHED,
                    )
                )
            ).one()
            merchant.rating_avg = Decimal(str(round(float(agg[0] or 0), 2)))
            merchant.review_count = int(agg[1] or 0)
            review_created = True

    if not payload.found:
        missing_term = unmet_upper or terms_upper[:120]
        if missing_term:
            lat = payload.latitude if payload.latitude is not None else -38.9516
            lon = payload.longitude if payload.longitude is not None else -68.0591
            db.add(
                SearchDemandLog(
                    query_term=missing_term[:120],
                    norm_term=missing_term.lower()[:120],
                    location=make_geography_point(lat, lon),
                    results_count=0,
                )
            )

    fb = SearchFeedbackLog(
        user_id=current_user.id,
        search_terms=terms_upper,
        scope=normalize_upper(payload.scope) or "ALL",
        found=payload.found,
        merchant_id=payload.merchant_id,
        rating=payload.rating,
        comment=normalize_upper(payload.comment),
        unmet_item_name=unmet_upper,
        city=normalize_upper(payload.city),
    )
    db.add(fb)
    await db.commit()
    await db.refresh(fb)

    msg = (
        "¡Gracias! Guardamos tu reseña para el comercio."
        if review_created
        else "¡Gracias por avisarnos! Registramos tu búsqueda para los comercios."
    )
    return SearchFeedbackOut(
        id=fb.id,
        found=fb.found,
        review_created=review_created,
        message=msg,
    )


@router.get("/tenant/analytics/rubro-insights", response_model=RubroInsightsOut)
async def get_merchant_rubro_insights(
    ctx: MerchantContext = Depends(get_current_merchant_context),
    db: AsyncSession = Depends(get_db),
) -> RubroInsightsOut:
    """
    Devuelve inteligencia de mercado para el comercio según sus rubros activos:
    - Lo más vendido en su rubro (últimos 30 días, anónimo).
    - Lo más buscado y encontrado.
    - Lo más buscado que nadie vende (demanda insatisfecha).
    """
    since = datetime.now(UTC) - timedelta(days=30)

    # 1. Rubros del comercio actual
    rubro_rows = (
        await db.execute(
            select(MerchantRubro.rubro_id)
            .where(MerchantRubro.merchant_id == ctx.merchant.id)
        )
    ).scalars().all()
    rubro_ids = list(rubro_rows)

    from app.modules.catalog.models import Rubro

    rubro_names = (
        list(
            (
                await db.execute(select(Rubro.name).where(Rubro.id.in_(rubro_ids)))
            ).scalars().all()
        )
        if rubro_ids
        else []
    )

    # 2. Más vendidos en los mismos rubros (últimos 30 días)
    top_sold: list[RubroTopItemOut] = []
    if rubro_ids:
        peer_merchant_ids = (
            await db.execute(
                select(MerchantRubro.merchant_id).where(MerchantRubro.rubro_id.in_(rubro_ids))
            )
        ).scalars().all()
        if peer_merchant_ids:
            sold_stmt = (
                select(
                    func.upper(SaleItem.description).label("item_name"),
                    func.count(SaleItem.id).label("cnt"),
                )
                .join(Sale, Sale.id == SaleItem.sale_id)
                .where(
                    Sale.merchant_id.in_(list(set(peer_merchant_ids))),
                    Sale.status == SaleStatus.PAID,
                    Sale.created_at >= since,
                )
                .group_by(func.upper(SaleItem.description))
                .order_by(desc("cnt"))
                .limit(10)
            )
            top_sold = [
                RubroTopItemOut(name=str(r[0]), count=int(r[1]))
                for r in (await db.execute(sold_stmt)).all()
            ]

    # 3. Más buscados y encontrados (results_count > 0)
    found_stmt = (
        select(
            func.upper(SearchDemandLog.query_term).label("term"),
            func.count(SearchDemandLog.id).label("cnt"),
        )
        .where(
            SearchDemandLog.created_at >= since,
            SearchDemandLog.results_count > 0,
        )
        .group_by(func.upper(SearchDemandLog.query_term))
        .order_by(desc("cnt"))
        .limit(10)
    )
    top_found = [
        RubroTopItemOut(name=str(r[0]), count=int(r[1]))
        for r in (await db.execute(found_stmt)).all()
    ]

    # 4. Más buscados y NO encontrados (results_count == 0)
    unmet_stmt = (
        select(
            func.upper(SearchDemandLog.query_term).label("term"),
            func.count(SearchDemandLog.id).label("cnt"),
        )
        .where(
            SearchDemandLog.created_at >= since,
            SearchDemandLog.results_count == 0,
        )
        .group_by(func.upper(SearchDemandLog.query_term))
        .order_by(desc("cnt"))
        .limit(10)
    )
    top_unmet = [
        RubroTopItemOut(name=str(r[0]), count=int(r[1]))
        for r in (await db.execute(unmet_stmt)).all()
    ]

    return RubroInsightsOut(
        rubro_names=rubro_names,
        top_sold_in_rubro=top_sold,
        top_searched_found=top_found,
        top_searched_unmet=top_unmet,
    )
