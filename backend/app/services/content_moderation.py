"""Servicio centralizado de moderación de palabras ofensivas e imágenes indebidas."""

from __future__ import annotations

import base64
import os
import re
import unicodedata
from dataclasses import dataclass

import httpx

# Lista base de términos prohibidos (español rioplatense / general + contenido ilícito)
_FORBIDDEN_WORDS: frozenset[str] = frozenset(
    {
        "puto",
        "puta",
        "putos",
        "putas",
        "forro",
        "forros",
        "pelotudo",
        "pelotuda",
        "boludo",
        "boluda",
        "concha",
        "conchudo",
        "conchuda",
        "pija",
        "verga",
        "chota",
        "cagar",
        "mierda",
        "culo",
        "ortiva",
        "garca",
        "estafador",
        "ladron",
        "chorro",
        "hdp",
        "hijodeputa",
        "la concha",
        "porno",
        "pornografia",
        "xxx",
        "prostitucion",
        "escort",
        "cocaina",
        "marihuana",
        "falopa",
        "merca",
        "paco",
        "armas ilegales",
        "nazi",
        "hitler",
        "violacion",
        "pedofilia",
        "suicidio",
    }
)

_LEET_MAP = str.maketrans(
    {
        "@": "a",
        "4": "a",
        "3": "e",
        "1": "i",
        "!": "i",
        "0": "o",
        "$": "s",
        "5": "s",
        "7": "t",
    }
)

_MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
_ALLOWED_MIME_TYPES = frozenset({"image/jpeg", "image/jpg", "image/png", "image/webp"})


@dataclass(frozen=True)
class TextModerationResult:
    allowed: bool
    matched_terms: list[str]
    reason: str | None = None


@dataclass(frozen=True)
class ImageModerationResult:
    allowed: bool
    detected_format: str | None
    reason: str | None = None


def _normalize_for_moderation(text: str) -> str:
    """Quita tildes, aplica leetspeak inverso, colapsa letras repetidas y limpia símbolos."""
    nfkd = unicodedata.normalize("NFKD", text.lower())
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    deleet = no_accents.translate(_LEET_MAP)
    collapsed = re.sub(r"(.)\1{2,}", r"\1", deleet)
    return re.sub(r"[^a-z0-9\s]", " ", collapsed)


def check_text_content(text: str | None) -> TextModerationResult:
    """Evalúa un texto contra el diccionario de palabras y frases prohibidas."""
    if not text or not text.strip():
        return TextModerationResult(allowed=True, matched_terms=[])

    normalized = _normalize_for_moderation(text)
    tokens = set(normalized.split())
    matched: list[str] = []

    for term in _FORBIDDEN_WORDS:
        if " " in term:
            if re.search(rf"\b{re.escape(term)}\b", normalized):
                matched.append(term)
        elif term in tokens or f"{term}s" in tokens or f"{term}es" in tokens:
            matched.append(term)

    if matched:
        return TextModerationResult(
            allowed=False,
            matched_terms=sorted(set(matched)),
            reason=(
                "El texto contiene términos ofensivos o prohibidos por las políticas de "
                "DondeCompro."
            ),
        )
    return TextModerationResult(allowed=True, matched_terms=[])


def assert_clean_text(value: str | None, field_label: str = "contenido") -> str | None:
    """Validador reutilizable para schemas Pydantic: lanza ValueError si hay texto indebido."""
    if value is None:
        return None
    res = check_text_content(value)
    if not res.allowed:
        raise ValueError(
            f"El campo '{field_label}' contiene lenguaje inapropiado o prohibido "
            "por las políticas de DondeCompro."
        )
    return value


def _detect_image_magic(data: bytes) -> str | None:
    """Verifica firma binaria real (magic bytes) para JPEG, PNG o WEBP."""
    if len(data) < 12:
        return None
    if data[:3] == b"\xff\xd8\xff":
        return "JPEG"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "PNG"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


async def check_image_content(
    data: bytes,
    *,
    content_type: str | None = None,
    filename: str | None = None,
) -> ImageModerationResult:
    """
    Valida imágenes subidas:
    1. Límite de tamaño (5 MB) y tipo MIME permitido.
    2. Verificación real de magic bytes (JPEG/PNG/WEBP) anti-archivos disfrazados.
    3. Nombre de archivo libre de términos prohibidos.
    4. Si GOOGLE_VISION_API_KEY está configurada, valida SafeSearch (adult/violence/racy).
    """
    if not data:
        return ImageModerationResult(
            allowed=False, detected_format=None, reason="La imagen está vacía."
        )
    if len(data) > _MAX_IMAGE_BYTES:
        return ImageModerationResult(
            allowed=False,
            detected_format=None,
            reason="La imagen supera el tamaño máximo permitido de 5 MB.",
        )

    if content_type and content_type.lower().split(";")[0].strip() not in _ALLOWED_MIME_TYPES:
        return ImageModerationResult(
            allowed=False,
            detected_format=None,
            reason="Formato de imagen no permitido. Usá JPG, PNG o WEBP.",
        )

    fmt = _detect_image_magic(data)
    if fmt is None:
        return ImageModerationResult(
            allowed=False,
            detected_format=None,
            reason="El archivo no corresponde a una imagen válida (JPG, PNG o WEBP).",
        )

    if filename:
        fname_check = check_text_content(filename.replace("_", " ").replace("-", " "))
        if not fname_check.allowed:
            return ImageModerationResult(
                allowed=False,
                detected_format=fmt,
                reason="El nombre del archivo contiene términos inapropiados.",
            )

    vision_key = os.getenv("GOOGLE_VISION_API_KEY", "").strip()
    if vision_key:
        try:
            payload = {
                "requests": [
                    {
                        "image": {"content": base64.b64encode(data).decode("ascii")},
                        "features": [{"type": "SAFE_SEARCH_DETECTION"}],
                    }
                ]
            }
            async with httpx.AsyncClient(timeout=8.0) as client:
                resp = await client.post(
                    f"https://vision.googleapis.com/v1/images:annotate?key={vision_key}",
                    json=payload,
                )
            if resp.status_code == 200:
                ann = (
                    resp.json()
                    .get("responses", [{}])[0]
                    .get("safeSearchAnnotation", {})
                )
                blocked_levels = {"LIKELY", "VERY_LIKELY"}
                for cat in ("adult", "violence", "racy"):
                    if ann.get(cat) in blocked_levels:
                        return ImageModerationResult(
                            allowed=False,
                            detected_format=fmt,
                            reason=(
                                "La imagen fue rechazada por contener material explícito o "
                                "inapropiado."
                            ),
                        )
        except Exception:
            # Si Vision API falla transitoriamente no exponemos detalles internos
            pass

    return ImageModerationResult(allowed=True, detected_format=fmt, reason=None)
