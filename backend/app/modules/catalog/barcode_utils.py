"""Validación estricta GS1 de códigos de barras comerciales (EAN-13, EAN-8 y UPC-A)."""

from dataclasses import dataclass
from typing import Literal

BarcodeFormat = Literal["EAN-13", "EAN-8", "UPC-A", "INVALID"]


@dataclass(frozen=True)
class BarcodeValidationResult:
    raw: str
    normalized: str
    is_valid: bool
    format: BarcodeFormat
    reason: str | None = None


def _compute_gs1_check_digit(body: str) -> int:
    """Calcula el dígito verificador GS1 (módulo 10 con pesos 3/1 de derecha a izquierda)."""
    total = 0
    for idx, ch in enumerate(reversed(body)):
        digit = int(ch)
        weight = 3 if idx % 2 == 0 else 1
        total += digit * weight
    return (10 - (total % 10)) % 10


def validate_barcode(
    raw_code: str, *, reject_internal_prefixes: bool = True
) -> BarcodeValidationResult:
    """Valida EAN-13, EAN-8 y UPC-A conservando ceros a la izquierda.

    Descarta códigos no numéricos, longitudes inválidas, dígitos verificadores incorrectos
    y prefijos internos de balanza/uso interno de tienda (20..29 en EAN-13).
    """
    cleaned = "".join(ch for ch in (raw_code or "").strip() if not ch.isspace() and ch != "-")
    if not cleaned or not cleaned.isdigit():
        return BarcodeValidationResult(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason="El código debe contener únicamente dígitos numéricos.",
        )

    length = len(cleaned)
    fmt: BarcodeFormat
    if length == 13:
        fmt = "EAN-13"
        # Prefijos GS1 20..29 corresponden a códigos internos / balanza de supermercado
        if reject_internal_prefixes and 20 <= int(cleaned[:2]) <= 29:
            return BarcodeValidationResult(
                raw=raw_code,
                normalized=cleaned,
                is_valid=False,
                format="INVALID",
                reason=(
                    "Código de uso interno o balanza (prefijo 20-29) "
                    "no permitido en catálogo global."
                ),
            )
    elif length == 8:
        fmt = "EAN-8"
    elif length == 12:
        fmt = "UPC-A"
    else:
        return BarcodeValidationResult(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason="Longitud inválida: solo se aceptan EAN-13 (13), UPC-A (12) o EAN-8 (8).",
        )

    # Descartar secuencias triviales (ej. 0000000000000)
    if len(set(cleaned)) == 1:
        return BarcodeValidationResult(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason="Código de barras degenerado (todos los dígitos iguales).",
        )

    expected = _compute_gs1_check_digit(cleaned[:-1])
    actual = int(cleaned[-1])
    if expected != actual:
        return BarcodeValidationResult(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason=f"Dígito verificador inválido (esperado {expected}, recibido {actual}).",
        )

    return BarcodeValidationResult(
        raw=raw_code,
        normalized=cleaned,
        is_valid=True,
        format=fmt,
    )
