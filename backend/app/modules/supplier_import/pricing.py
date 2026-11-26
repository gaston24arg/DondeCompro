"""Reglas comerciales de precios para Argentina: parsing ARS, IVA, margen y redondeo."""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Literal

RoundingMode = Literal["none", "round_10", "round_50", "round_100"]

_TWO_DEC = Decimal("0.01")
_THREE_DEC = Decimal("0.001")


def parse_argentine_decimal(raw: object) -> Decimal | None:
    """Convierte montos o cantidades con formato argentino o internacional a Decimal.

    Ejemplos soportados:
    - "$ 12.450,75" -> Decimal("12450.75")
    - "1.250,50" -> Decimal("1250.50")
    - "1.250" -> Decimal("1250")
    - "450,50" -> Decimal("450.50")
    - "1250.50" -> Decimal("1250.50")
    - 1250.5 -> Decimal("1250.5")
    """
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, (int, float)):
        if isinstance(raw, float) and (raw != raw):  # NaN
            return None
        return Decimal(str(raw))

    text = str(raw).strip()
    if not text:
        return None

    # Limpiar símbolos de moneda y espacios
    text = re.sub(r"(?i)(ars|u\$s|usd|\$|\s)", "", text)
    if not text:
        return None

    # Mantener solo dígitos, signos, puntos y comas
    if not re.fullmatch(r"[+-]?[\d.,]+", text):
        return None

    has_comma = "," in text
    has_dot = "." in text

    if has_comma and has_dot:
        # El último separador define el decimal: "12.450,75" -> ',' es decimal
        if text.rfind(",") > text.rfind("."):
            normalized = text.replace(".", "").replace(",", ".")
        else:
            normalized = text.replace(",", "")
    elif has_comma:
        parts = text.split(",")
        # Si hay una sola coma con <= 2 o 3 decimales y no parece separador de miles múltiple
        if len(parts) == 2:
            normalized = text.replace(",", ".")
        else:
            normalized = text.replace(",", "")
    elif has_dot:
        parts = text.split(".")
        # "1.250" o "12.450.000" -> puntos de miles argentinos (3 dígitos tras cada punto)
        if len(parts) > 2:
            normalized = text.replace(".", "")
        elif len(parts) == 2 and len(parts[1]) == 3 and len(parts[0].lstrip("+-")) <= 3:
            normalized = text.replace(".", "")
        else:
            normalized = text
    else:
        normalized = text

    try:
        return Decimal(normalized)
    except InvalidOperation:
        return None


def round_price(amount: Decimal, mode: RoundingMode = "none") -> Decimal:
    """Redondea un precio de venta según el criterio habitual de kioscos/almacenes argentinos."""
    if mode == "none":
        return amount.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)

    step_map = {
        "round_10": Decimal("10"),
        "round_50": Decimal("50"),
        "round_100": Decimal("100"),
    }
    step = step_map[mode]
    rounded = (amount / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
    return rounded.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


def compute_final_prices(
    *,
    raw_cost: Decimal | None,
    raw_sale: Decimal | None,
    cost_includes_iva: bool = True,
    iva_rate: Decimal = Decimal("21.0"),
    default_margin_percent: Decimal | None = None,
    rounding_mode: RoundingMode = "none",
) -> tuple[Decimal | None, Decimal | None]:
    """Calcula (final_cost, final_sale) aplicando IVA al costo y margen + redondeo al precio."""
    final_cost: Decimal | None = None
    if raw_cost is not None and raw_cost >= 0:
        if cost_includes_iva:
            final_cost = raw_cost.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)
        else:
            factor = Decimal("1") + (iva_rate / Decimal("100"))
            final_cost = (raw_cost * factor).quantize(_TWO_DEC, rounding=ROUND_HALF_UP)

    final_sale: Decimal | None = None
    if raw_sale is not None and raw_sale >= 0:
        final_sale = round_price(raw_sale, rounding_mode)
    elif final_cost is not None and default_margin_percent is not None:
        margin_factor = Decimal("1") + (default_margin_percent / Decimal("100"))
        final_sale = round_price(final_cost * margin_factor, rounding_mode)

    return final_cost, final_sale


def calc_variation_percent(previous: Decimal | None, current: Decimal | None) -> float | None:
    if previous is None or current is None or previous <= 0:
        return None
    diff = ((current - previous) / previous) * Decimal("100")
    return float(diff.quantize(_TWO_DEC, rounding=ROUND_HALF_UP))


def quantize_qty(qty: Decimal) -> Decimal:
    return qty.quantize(_THREE_DEC, rounding=ROUND_HALF_UP)
