"""Validación estricta de códigos de barras comerciales (EAN-13, EAN-8 y UPC-A)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

BarcodeFormat = Literal["EAN-13", "EAN-8", "UPC-A", "INVALID"]


@dataclass(frozen=True)
class BarcodeCheck:
    raw: str
    normalized: str
    is_valid: bool
    format: BarcodeFormat
    reason: str | None = None


def compute_gs1_check_digit(body: str) -> int:
    """Calcula el dígito verificador GS1 (pesos alternados 3 y 1 de derecha a izquierda)."""
    total = 0
    for idx, ch in enumerate(reversed(body)):
        digit = int(ch)
        total += digit * (3 if idx % 2 == 0 else 1)
    return (10 - (total % 10)) % 10


def validate_barcode(raw_code: str, *, reject_internal: bool = True) -> BarcodeCheck:
    """Valida EAN-13, EAN-8 y UPC-A conservando ceros a la izquierda."""
    cleaned = "".join(ch for ch in (raw_code or "").strip() if not ch.isspace() and ch != "-")
    if not cleaned or not cleaned.isdigit():
        return BarcodeCheck(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason="Debe contener solo dígitos.",
        )

    length = len(cleaned)
    fmt: BarcodeFormat
    if length == 13:
        fmt = "EAN-13"
        if reject_internal and 20 <= int(cleaned[:2]) <= 29:
            return BarcodeCheck(
                raw=raw_code,
                normalized=cleaned,
                is_valid=False,
                format="INVALID",
                reason="Prefijo interno/balanza (20-29) descartado.",
            )
    elif length == 12:
        fmt = "UPC-A"
    elif length == 8:
        fmt = "EAN-8"
    else:
        return BarcodeCheck(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason="Longitud inválida (solo EAN-13, UPC-A o EAN-8).",
        )

    if len(set(cleaned)) == 1:
        return BarcodeCheck(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason="Código degenerado.",
        )

    expected = compute_gs1_check_digit(cleaned[:-1])
    actual = int(cleaned[-1])
    if expected != actual:
        return BarcodeCheck(
            raw=raw_code,
            normalized=cleaned,
            is_valid=False,
            format="INVALID",
            reason=f"Dígito verificador inválido (esperado {expected}, recibido {actual}).",
        )

    return BarcodeCheck(raw=raw_code, normalized=cleaned, is_valid=True, format=fmt)
