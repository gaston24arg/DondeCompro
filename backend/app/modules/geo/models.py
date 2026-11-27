from datetime import datetime
from typing import Any
from uuid import UUID

from geoalchemy2 import Geography
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, SmallInteger, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.shared.base_model import TimestampMixin, UUIDMixin


class GeocodingCache(UUIDMixin, TimestampMixin, Base):
    """Caché de geocodificación (TTL máx. 30 días) para evitar consultas repetidas a Google."""

    __tablename__ = "geocoding_cache"

    query_key: Mapped[str] = mapped_column(String(300), unique=True, index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    candidates_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )


class SearchDemandLog(UUIDMixin, Base):
    """Registro anónimo de búsquedas geolocalizadas para detectar demanda insatisfecha."""

    __tablename__ = "search_demand_logs"

    query_term: Mapped[str] = mapped_column(String(120), nullable=False)
    norm_term: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    location: Mapped[Any] = mapped_column(
        Geography(geometry_type="POINT", srid=4326), nullable=False
    )
    results_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False, server_default=func.now()
    )


class SearchFeedbackLog(UUIDMixin, Base):
    """Encuesta post-búsqueda del usuario: reseña a local (found=True) o demanda faltante."""

    __tablename__ = "search_feedback_logs"

    user_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    search_terms: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False, default="ALL")
    found: Mapped[bool] = mapped_column(Boolean, nullable=False)
    merchant_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("merchants.id", ondelete="SET NULL"),
        nullable=True,
    )
    rating: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    unmet_item_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
