from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.modules.auth.models import User
from app.modules.consumer_search import service
from app.modules.consumer_search.schemas import ConsumerSearchRequest, ConsumerSearchResponse

router = APIRouter(prefix="/consumer", tags=["Portal Consumidor (Búsqueda Geoespacial)"])


@router.post("/search", response_model=ConsumerSearchResponse)
async def search_merchants_by_items(
    payload: ConsumerSearchRequest,
    _: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConsumerSearchResponse:
    """
    Busca comercios cercanos (PostGIS) que ofrezcan entre 1 y 5 productos/servicios simultáneos.
    Devuelve distancia exacta, pines naranjas con contador de coincidencias, horarios,
    reseñas y precios visibles (o enlace a WhatsApp para consulta).
    """
    return await service.search_nearby_merchants(db, payload)
