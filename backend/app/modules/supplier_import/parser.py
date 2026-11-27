"""Parser inteligente de archivos Excel (.xlsx, .xls) y CSV de distribuidoras argentinas."""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass
from typing import Any

MAX_IMPORT_ROWS = 15_000

# Heurística de encabezados habituales en listas de proveedores de Argentina
HEADER_HEURISTICS: dict[str, tuple[str, ...]] = {
    "barcode": (
        "ean",
        "ean13",
        "ean-13",
        "barcode",
        "codigo de barras",
        "codigo barras",
        "cod barras",
        "codigo ean",
        "gtin",
        "upc",
    ),
    "internal_sku": (
        "sku",
        "cod interno",
        "codigo interno",
        "codigo articulo",
        "cod art",
        "codigo",
        "articulo",
    ),
    "name": (
        "descripcion",
        "nombre",
        "producto",
        "detalle",
        "articulo",
        "canonical_name",
        "name",
    ),
    "brand": ("marca", "fabricante", "laboratorio", "brand"),
    "presentation": ("presentacion", "gramaje", "contenido", "formato", "presentation"),
    "unit_type": (
        "tipo de unidad",
        "tipo unidad",
        "unidad de medida",
        "unidad medida",
        "unit_type",
        "unidad",
    ),
    "cost_price": (
        "costo",
        "costo neto",
        "precio costo",
        "p costo",
        "neto",
        "precio lista",
        "lista",
        "cost_price",
    ),
    "sale_price": (
        "precio venta",
        "precio publico",
        "pvp",
        "sugerido",
        "precio final",
        "venta",
        "precio",
        "sale_price",
    ),
    "stock_delta": (
        "stock",
        "cantidad",
        "cant",
        "unidades",
        "ingreso",
        "bultos",
        "stock_delta",
    ),
}


@dataclass(frozen=True)
class ParsedFileResult:
    file_format: str
    headers: list[str]
    column_mapping: dict[str, str]
    rows: list[dict[str, Any]]


def _norm_header(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text.strip().lower())
    no_acc = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", no_acc).strip()


def auto_detect_mapping(
    headers: list[str], explicit_mapping: dict[str, str] | None = None
) -> dict[str, str]:
    """Combina mapeo explícito del usuario con auto-detección heurística de columnas."""
    mapping: dict[str, str] = {}
    header_lookup = {h: _norm_header(h) for h in headers if h}

    if explicit_mapping:
        for field, col_name in explicit_mapping.items():
            if col_name and col_name in header_lookup:
                mapping[field] = col_name
            elif col_name:
                # Permitir coincidencia case-insensitive
                target_norm = _norm_header(col_name)
                for real_h, norm_h in header_lookup.items():
                    if norm_h == target_norm:
                        mapping[field] = real_h
                        break

    used_headers = set(mapping.values())
    for field, keywords in HEADER_HEURISTICS.items():
        if field in mapping:
            continue
        best_header: str | None = None
        # Primero coincidencia exacta
        for real_h, norm_h in header_lookup.items():
            if real_h in used_headers:
                continue
            if norm_h in keywords:
                best_header = real_h
                break
        # Luego coincidencia por contención
        if best_header is None:
            for real_h, norm_h in header_lookup.items():
                if real_h in used_headers:
                    continue
                if any(kw in norm_h for kw in keywords):
                    best_header = real_h
                    break
        if best_header is not None:
            mapping[field] = best_header
            used_headers.add(best_header)

    return mapping


def _decode_csv_bytes(content: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return content.decode(enc)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1", errors="replace")


def _parse_csv(content: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    text = _decode_csv_bytes(content)
    sample = text[:4096]
    counts = {sep: sample.count(sep) for sep in (";", ",", "\t")}
    delimiter = max(counts, key=lambda k: counts[k]) if max(counts.values()) > 0 else ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    headers = [h.strip() for h in (reader.fieldnames or []) if h and h.strip()]
    rows: list[dict[str, Any]] = []
    for raw in reader:
        cleaned = {
            (k.strip() if k else ""): (v.strip() if isinstance(v, str) else v)
            for k, v in raw.items()
            if k and k.strip()
        }
        if any(v not in (None, "") for v in cleaned.values()):
            rows.append(cleaned)
        if len(rows) >= MAX_IMPORT_ROWS:
            break
    return headers, rows


def _parse_xlsx(content: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        headers: list[str] = []
        for candidate in rows_iter:
            non_empty = [str(c).strip() for c in candidate if c is not None and str(c).strip()]
            if len(non_empty) >= 2:
                headers = [str(c).strip() if c is not None else "" for c in candidate]
                break
        if not headers:
            return [], []

        rows: list[dict[str, Any]] = []
        for raw_row in rows_iter:
            record: dict[str, Any] = {}
            has_data = False
            for idx, h in enumerate(headers):
                if not h:
                    continue
                val = raw_row[idx] if idx < len(raw_row) else None
                if isinstance(val, float) and val.is_integer():
                    # Evitar que Excel convierta códigos EAN en "7790387014129.0"
                    val = str(int(val))
                if val is not None and str(val).strip() != "":
                    has_data = True
                record[h] = val
            if has_data:
                rows.append(record)
            if len(rows) >= MAX_IMPORT_ROWS:
                break
        return [h for h in headers if h], rows
    finally:
        wb.close()


def _parse_xls(content: bytes) -> tuple[list[str], list[dict[str, Any]]]:
    import xlrd  # type: ignore[import-untyped]

    wb = xlrd.open_workbook(file_contents=content)
    sheet = wb.sheet_by_index(0)
    if sheet.nrows == 0:
        return [], []

    header_row_idx = 0
    headers: list[str] = []
    for r_idx in range(min(sheet.nrows, 10)):
        vals = [str(sheet.cell_value(r_idx, c)).strip() for c in range(sheet.ncols)]
        if sum(1 for v in vals if v) >= 2:
            headers = vals
            header_row_idx = r_idx
            break

    if not headers:
        return [], []

    rows: list[dict[str, Any]] = []
    for r_idx in range(header_row_idx + 1, sheet.nrows):
        record: dict[str, Any] = {}
        has_data = False
        for c_idx, h in enumerate(headers):
            if not h:
                continue
            val = sheet.cell_value(r_idx, c_idx)
            if isinstance(val, float) and val.is_integer():
                val = str(int(val))
            if val is not None and str(val).strip() != "":
                has_data = True
            record[h] = val
        if has_data:
            rows.append(record)
        if len(rows) >= MAX_IMPORT_ROWS:
            break
    return [h for h in headers if h], rows


def parse_supplier_file_sync(
    filename: str,
    content: bytes,
    explicit_mapping: dict[str, str] | None = None,
) -> ParsedFileResult:
    """Función síncrona pensada para correr en asyncio.to_thread sin bloquear el event loop."""
    lower = filename.lower()
    if lower.endswith(".xlsx") or lower.endswith(".xlsm"):
        file_format = "xlsx"
        headers, rows = _parse_xlsx(content)
    elif lower.endswith(".xls"):
        file_format = "xls"
        headers, rows = _parse_xls(content)
    elif lower.endswith(".csv") or lower.endswith(".txt"):
        file_format = "csv"
        headers, rows = _parse_csv(content)
    else:
        raise ValueError("Formato no soportado. Subí un archivo .xlsx, .xls o .csv.")

    mapping = auto_detect_mapping(headers, explicit_mapping)
    return ParsedFileResult(
        file_format=file_format,
        headers=headers,
        column_mapping=mapping,
        rows=rows,
    )


def build_template_xlsx_bytes() -> bytes:
    """Genera una plantilla Excel .xlsx lista para que cualquier comercio cargue su lista."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lista Proveedor"

    headers = [
        "Codigo EAN",
        "Descripcion",
        "Marca",
        "Presentacion",
        "Tipo Unidad",
        "Costo Neto",
        "Precio Publico",
        "Cantidad",
        "SKU Interno",
    ]
    ws.append(headers)

    header_fill = PatternFill(start_color="072083", end_color="072083", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        ws.column_dimensions[cell.column_letter].width = 22

    # 3 filas de ejemplo reales de Argentina
    ws.append([
        "7790387014129",
        "ALFAJOR GUAYMALLEN DULCE DE LECHE",
        "GUAYMALLEN",
        "38G",
        "UNIDAD",
        "350,00",
        "500,00",
        "24",
        "",
    ])
    ws.append([
        "7793704000909",
        "YERBA MATE PLAYADITO SUAVE",
        "PLAYADITO",
        "500G",
        "GRAMOS",
        "2.150,50",
        "",
        "12",
        "",
    ])
    ws.append([
        "7791999001016",
        "CUADERNO RIVADAVIA ABC RAYADO",
        "RIVADAVIA",
        "A4 X 84 HOJAS",
        "UNIDAD",
        "4.800,00",
        "6.900,00",
        "10",
        "LIB-001",
    ])

    ws_help = wb.create_sheet("Instrucciones")
    ws_help.append(["Campo", "Descripción"])
    ws_help.append(["Codigo EAN", "Código de barras EAN-13, EAN-8 o UPC-A (formato texto)."])
    ws_help.append(["Descripcion", "Nombre del producto según la lista del proveedor."])
    ws_help.append([
        "Costo Neto",
        "Acepta formato argentino ($ 1.250,50). Si no incluye IVA, indicarlo al subir.",
    ])
    ws_help.append([
        "Precio Publico",
        "Opcional. Si se deja vacío, DondeCompro calcula precio con tu margen.",
    ])
    ws_help.append([
        "Cantidad",
        "Cantidad ingresada o nuevo stock según el modo elegido al importar.",
    ])
    ws_help.column_dimensions["A"].width = 20
    ws_help.column_dimensions["B"].width = 75

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
