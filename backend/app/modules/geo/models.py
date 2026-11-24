from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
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
