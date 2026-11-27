"""Endpoints FastAPI para validación previa de texto e imágenes indebidas."""

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel, Field

from app.core.dependencies import get_current_user
from app.modules.auth.models import User
from app.services.content_moderation import check_image_content, check_text_content

router = APIRouter(prefix="/moderation", tags=["Moderación de Contenido"])


class TextCheckIn(BaseModel):
    text: str = Field(..., max_length=5000)


class TextCheckOut(BaseModel):
    allowed: bool
    matched_terms: list[str]
    reason: str | None = None


class ImageCheckOut(BaseModel):
    allowed: bool
    detected_format: str | None
    reason: str | None = None


@router.post("/check-text", response_model=TextCheckOut)
async def check_text_endpoint(
    payload: TextCheckIn,
    _: User = Depends(get_current_user),
) -> TextCheckOut:
    """Valida si un texto cumple las políticas de contenido de DondeCompro."""
    res = check_text_content(payload.text)
    return TextCheckOut(
        allowed=res.allowed,
        matched_terms=res.matched_terms,
        reason=res.reason,
    )


@router.post("/check-image", response_model=ImageCheckOut)
async def check_image_endpoint(
    file: UploadFile = File(...),
    _: User = Depends(get_current_user),
) -> ImageCheckOut:
    """Valida formato real, peso y contenido seguro (SafeSearch si está configurado) de imágenes."""
    data = await file.read()
    res = await check_image_content(
        data,
        content_type=file.content_type,
        filename=file.filename,
    )
    return ImageCheckOut(
        allowed=res.allowed,
        detected_format=res.detected_format,
        reason=res.reason,
    )
