"""Normalización inteligente de nombres, marcas y presentaciones para el mercado argentino."""

from __future__ import annotations

import re
import unicodedata

# Siglas y tokens técnicos que siempre deben mantenerse en mayúsculas
PRESERVE_UPPER = {
    "LED",
    "USB",
    "A4",
    "A3",
    "A5",
    "S.A.",
    "S.R.L.",
    "PVC",
    "HD",
    "UHT",
    "PET",
    "BBQ",
    "XL",
    "XXL",
    "XS",
    "AA",
    "AAA",
    "HB",
    "2B",
    "PH",
    "UV",
    "IPA",
    "TACC",
}

# Preposiciones/conectores que van en minúscula cuando no inician la frase
LOWER_CONNECTORS = {"de", "del", "la", "las", "el", "los", "y", "e", "o", "u", "con", "sin", "en", "para", "por", "a", "al", "x"}

# Patrón de unidades y gramajes (ej. 500 ml -> 500ml, 1.5 l -> 1.5L, 55 gr -> 55g)
_UNIT_RE = re.compile(
    r"(?i)\b(\d+(?:[.,]\d+)?)\s*(ml|cc|cm3|l|lt|lts|litros?|g|gr|grs|gramos?|kg|kilos?|mg|un|u|u\.|unidades?|hojas?|hs|m|mts|cm|mm)\b"
)


def slugify(text: str) -> str:
    """Convierte un texto español en slug ASCII URL-safe."""
    nfkd = unicodedata.normalize("NFKD", text.strip().lower())
    no_accents = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "-", no_accents).strip("-")
    return slug


def normalize_presentation(raw: str | None) -> str | None:
    """Normaliza presentaciones y unidades (ej. '500 ML' -> '500ml', '1,5 LT' -> '1.5L')."""
    if not raw:
        return None
    text = re.sub(r"\s+", " ", raw.strip())
    if not text:
        return None

    def _repl(match: re.Match[str]) -> str:
        num = match.group(1).replace(",", ".")
        unit = match.group(2).lower()
        if unit in {"ml", "cc", "cm3"}:
            return f"{num}ml"
        if unit in {"l", "lt", "lts", "litro", "litros"}:
            return f"{num}L"
        if unit in {"g", "gr", "grs", "gramo", "gramos"}:
            return f"{num}g"
        if unit in {"kg", "kilo", "kilos"}:
            return f"{num}kg"
        if unit == "mg":
            return f"{num}mg"
        if unit in {"un", "u", "u.", "unidad", "unidades"}:
            return f"x {num} u."
        if unit in {"hoja", "hojas", "hs"}:
            return f"{num} hojas"
        if unit in {"m", "mts"}:
            return f"{num}m"
        return f"{num}{unit}"

    normalized = _UNIT_RE.sub(_repl, text)
    # Normalizar 'A4 X 84 hojas' -> 'A4 x 84 hojas'
    normalized = re.sub(r"(?i)\b(a[345])\b", lambda m: m.group(1).upper(), normalized)
    normalized = re.sub(r"(?i)\bx\s*(\d+)", r"x \1", normalized)
    return normalized[:50]


def smart_title_case(raw: str | None) -> str:
    """Convierte MAYÚSCULAS sostenidas o texto desprolijo a Title Case inteligente en español."""
    if not raw:
        return ""
    cleaned = re.sub(r"\s+", " ", raw.strip())
    if not cleaned:
        return ""

    # Primero normalizar unidades embebidas
    cleaned = normalize_presentation(cleaned) or cleaned

    words = cleaned.split(" ")
    out: list[str] = []
    for idx, token in enumerate(words):
        upper_tok = token.upper()
        # Respetar unidades ya normalizadas (500ml, 1.5L, 55g, 1kg)
        if re.fullmatch(r"\d+(?:\.\d+)?(?:ml|L|g|kg|mg|m|cm|mm)", token):
            out.append(token)
            continue
        # Respetar siglas (LED, USB, A4, S.A., etc.)
        if upper_tok in PRESERVE_UPPER or re.fullmatch(r"[A-Z]\.[A-Z]\.?", upper_tok):
            out.append(upper_tok)
            continue
        # Marcas con guión (ej. COCA-COLA -> Coca-Cola, FABER-CASTELL -> Faber-Castell)
        if "-" in token and not token.startswith("-"):
            parts = [p.capitalize() if p.upper() not in PRESERVE_UPPER else p.upper() for p in token.split("-")]
            out.append("-".join(parts))
            continue

        lower_tok = token.lower()
        if idx > 0 and lower_tok in LOWER_CONNECTORS:
            out.append(lower_tok)
        else:
            out.append(lower_tok.capitalize())

    return " ".join(out)


def normalize_brand(raw: str | None) -> str | None:
    if not raw:
        return None
    # Si Open Food Facts trae múltiples marcas separadas por coma, tomar la principal
    first = raw.split(",")[0].strip()
    if not first:
        return None
    return smart_title_case(first)[:100]


def build_canonical_name(
    raw_name: str,
    brand: str | None = None,
    presentation: str | None = None,
) -> str:
    """Construye nombre canónico limpio: Tipo + Marca + Variedad/Sabor + Presentación."""
    base = smart_title_case(raw_name)
    norm_brand = normalize_brand(brand)
    norm_pres = normalize_presentation(presentation)

    if norm_brand and norm_brand.lower() not in base.lower():
        base = f"{base} {norm_brand}"
    if norm_pres and norm_pres.lower() not in base.lower():
        base = f"{base} {norm_pres}"

    return re.sub(r"\s+", " ", base).strip()[:255]
