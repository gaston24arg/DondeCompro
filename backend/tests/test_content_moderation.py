"""Pruebas de moderación de palabras ofensivas e imágenes indebidas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.modules.reviews.schemas import ReviewCreateRequest
from app.services.content_moderation import check_image_content, check_text_content


def test_text_moderation_allows_clean_spanish() -> None:
    res = check_text_content("Excelente atención en la ferretería de Neuquén, muy buenos precios!")
    assert res.allowed is True
    assert res.matched_terms == []


@pytest.mark.parametrize(
    "bad_text",
    [
        "Son unos pelotudos",
        "M1erd4 de local",
        "vendo p0rno xxx",
        "Son unos puuuutos",
        "estafador de primera",
    ],
)
def test_text_moderation_blocks_offensive_and_evasion(bad_text: str) -> None:
    res = check_text_content(bad_text)
    assert res.allowed is False
    assert len(res.matched_terms) >= 1


def test_review_schema_rejects_offensive_comment() -> None:
    with pytest.raises(ValidationError):
        ReviewCreateRequest(
            merchant_id="11111111-1111-1111-1111-111111111111",
            rating=1,
            comment="Este comercio es una mierda total",
        )


@pytest.mark.asyncio
async def test_image_moderation_validates_magic_bytes_and_filename() -> None:
    # PNG válido mínimo (firma + relleno)
    fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ok = await check_image_content(fake_png, content_type="image/png", filename="frente_local.png")
    assert ok.allowed is True
    assert ok.detected_format == "PNG"

    # Archivo renombrado malicioso (no es imagen real)
    bad_magic = b"<html><script>alert(1)</script></html>"
    rej = await check_image_content(bad_magic, content_type="image/png", filename="foto.png")
    assert rej.allowed is False

    # Nombre de archivo indebido
    bad_name = await check_image_content(
        fake_png, content_type="image/png", filename="porno_xxx.png"
    )
    assert bad_name.allowed is False
