"""Importador flexible de listas CSV / Excel de distribuidoras argentinas hacia global_catalog_products.

Características:
- Validación estricta GS1 (EAN-13, EAN-8, UPC-A) preservando ceros a la izquierda.
- Normalización de MAYÚSCULAS a Title Case inteligente y formato de presentaciones.
- Resolución automática de taxonomía (rubro, categoría, subcategoría) por nombre o slug.
- UPSERT seguro: `ON CONFLICT (barcode) DO UPDATE ... WHERE global_catalog_products.is_verified = FALSE`
  para no pisar nunca registros curados/verificados.

Ejecución:
    python -m scripts.catalog_importer.import_csv scripts/catalog_importer/sample_ar_kiosco_libreria.csv
"""

from __future__ import annotations

import argparse
import asyncio
import csv
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from scripts.catalog_importer.db_conn import create_importer_session_factory
from scripts.catalog_importer.normalizer import (
    build_canonical_name,
    normalize_brand,
    normalize_presentation,
    slugify,
)
from scripts.catalog_importer.validators import validate_barcode

# Mapeo por defecto de columnas (permite sobrescribir con --col-map)
DEFAULT_COLUMN_MAP: dict[str, list[str]] = {
    "barcode": ["barcode", "ean", "codigo_barras", "codigo", "gtin"],
    "name": ["canonical_name", "name", "nombre", "descripcion", "producto"],
    "brand": ["brand", "marca", "fabricante"],
    "presentation": ["presentation", "presentacion", "gramaje", "contenido", "unidad"],
    "rubro": ["rubro", "rubro_slug"],
    "category": ["category", "categoria", "category_slug"],
    "subcategory": ["subcategory", "subcategoria", "subcategory_slug"],
    "image_url": ["image_url", "imagen", "foto"],
    "is_verified": ["is_verified", "verificado"],
}


async def load_taxonomy_lookup(
    db: AsyncSession,
) -> tuple[dict[str, UUID], dict[str, tuple[UUID, UUID]], dict[str, tuple[UUID, UUID, UUID]]]:
    """Carga índices en memoria para resolver rubro/categoría/subcategoría por slug o nombre."""
    rubros_map: dict[str, UUID] = {}
    cats_map: dict[str, tuple[UUID, UUID]] = {}
    subs_map: dict[str, tuple[UUID, UUID, UUID]] = {}

    r_rows = (await db.execute(text("SELECT id, slug, name FROM catalog_rubros"))).all()
    for rid, slug, name in r_rows:
        rubros_map[slug] = rid
        rubros_map[slugify(name)] = rid

    c_rows = (
        await db.execute(text("SELECT id, rubro_id, slug, name FROM catalog_categories"))
    ).all()
    for cid, rid, slug, name in c_rows:
        cats_map[slug] = (cid, rid)
        cats_map[slugify(name)] = (cid, rid)

    s_rows = (
        await db.execute(
            text(
                """
                SELECT s.id, s.category_id, c.rubro_id, s.slug, s.name
                FROM catalog_subcategories s
                JOIN catalog_categories c ON c.id = s.category_id
                """
            )
        )
    ).all()
    for sid, cid, rid, slug, name in s_rows:
        subs_map[slug] = (sid, cid, rid)
        subs_map[slugify(name)] = (sid, cid, rid)

    return rubros_map, cats_map, subs_map


def _pick_field(row: dict[str, Any], candidates: list[str]) -> str | None:
    lower_row = {k.strip().lower(): v for k, v in row.items() if k}
    for cand in candidates:
        val = lower_row.get(cand.lower())
        if val is not None and str(val).strip() != "":
            return str(val).strip()
    return None


def _read_tabular_file(file_path: Path) -> list[dict[str, Any]]:
    suffix = file_path.suffix.lower()
    if suffix == ".csv":
        with file_path.open("r", encoding="utf-8-sig", newline="") as fh:
            sample = fh.read(2048)
            fh.seek(0)
            delimiter = ";" if sample.count(";") > sample.count(",") else ","
            return list(csv.DictReader(fh, delimiter=delimiter))
    if suffix in {".xlsx", ".xlsm"}:
        try:
            import openpyxl  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "Para importar archivos Excel (.xlsx) instalá openpyxl: pip install openpyxl"
            ) from exc
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        headers = [str(h).strip() if h is not None else "" for h in next(rows_iter)]
        data: list[dict[str, Any]] = []
        for raw_row in rows_iter:
            data.append(
                {headers[i]: raw_row[i] for i in range(min(len(headers), len(raw_row))) if headers[i]}
            )
        return data
    raise ValueError(f"Formato no soportado: {suffix}. Usá .csv o .xlsx.")


async def upsert_global_product(
    db: AsyncSession,
    *,
    barcode: str,
    canonical_name: str,
    brand: str | None,
    rubro_id: UUID | None,
    category_id: UUID | None,
    subcategory_id: UUID | None,
    presentation: str | None,
    image_url: str | None,
    source: str,
    is_verified: bool = False,
) -> str:
    """Ejecuta UPSERT por barcode sin pisar nunca registros marcados is_verified = TRUE."""
    res = await db.execute(
        text(
            """
            INSERT INTO global_catalog_products (
                id, barcode, canonical_name, brand,
                rubro_id, category_id, subcategory_id,
                presentation, image_url, source, is_verified
            )
            VALUES (
                :id, :barcode, :canonical_name, :brand,
                :rubro_id, :category_id, :subcategory_id,
                :presentation, :image_url, :source, :is_verified
            )
            ON CONFLICT (barcode) DO UPDATE
            SET canonical_name = EXCLUDED.canonical_name,
                brand = COALESCE(EXCLUDED.brand, global_catalog_products.brand),
                rubro_id = COALESCE(EXCLUDED.rubro_id, global_catalog_products.rubro_id),
                category_id = COALESCE(EXCLUDED.category_id, global_catalog_products.category_id),
                subcategory_id = COALESCE(
                    EXCLUDED.subcategory_id, global_catalog_products.subcategory_id
                ),
                presentation = COALESCE(
                    EXCLUDED.presentation, global_catalog_products.presentation
                ),
                image_url = COALESCE(EXCLUDED.image_url, global_catalog_products.image_url),
                source = EXCLUDED.source,
                is_verified = EXCLUDED.is_verified,
                updated_at = now()
            WHERE global_catalog_products.is_verified = FALSE
            RETURNING (xmax = 0) AS inserted
            """
        ),
        {
            "id": uuid4(),
            "barcode": barcode,
            "canonical_name": canonical_name,
            "brand": brand,
            "rubro_id": rubro_id,
            "category_id": category_id,
            "subcategory_id": subcategory_id,
            "presentation": presentation,
            "image_url": image_url,
            "source": source,
            "is_verified": is_verified,
        },
    )
    row = res.first()
    if row is None:
        return "skipped_verified"
    return "inserted" if row[0] else "updated"


async def import_csv_file(
    file_path: Path,
    *,
    source: str = "csv_mayorista",
    mark_verified: bool = False,
    column_overrides: dict[str, str] | None = None,
) -> dict[str, int]:
    """Importa un archivo CSV o Excel normalizando datos y validando códigos de barras."""
    col_map = {k: list(v) for k, v in DEFAULT_COLUMN_MAP.items()}
    if column_overrides:
        for target_field, csv_col in column_overrides.items():
            if target_field in col_map:
                col_map[target_field].insert(0, csv_col)

    rows = _read_tabular_file(file_path)
    stats = {
        "total": len(rows),
        "inserted": 0,
        "updated": 0,
        "skipped_verified": 0,
        "invalid_barcode": 0,
        "missing_name": 0,
    }

    engine, session_factory = create_importer_session_factory()
    try:
        async with session_factory() as db:
            rubros_map, cats_map, subs_map = await load_taxonomy_lookup(db)

            for raw_row in rows:
                raw_barcode = _pick_field(raw_row, col_map["barcode"]) or ""
                check = validate_barcode(raw_barcode)
                if not check.is_valid:
                    stats["invalid_barcode"] += 1
                    continue

                raw_name = _pick_field(raw_row, col_map["name"])
                if not raw_name:
                    stats["missing_name"] += 1
                    continue

                raw_brand = _pick_field(raw_row, col_map["brand"])
                raw_pres = _pick_field(raw_row, col_map["presentation"])
                image_url = _pick_field(raw_row, col_map["image_url"])

                brand = normalize_brand(raw_brand)
                presentation = normalize_presentation(raw_pres)
                canonical_name = build_canonical_name(raw_name, brand, presentation)

                # Resolución jerárquica de taxonomía (subcategoría -> categoría -> rubro)
                rubro_id: UUID | None = None
                category_id: UUID | None = None
                subcategory_id: UUID | None = None

                raw_sub = _pick_field(raw_row, col_map["subcategory"])
                raw_cat = _pick_field(raw_row, col_map["category"])
                raw_rub = _pick_field(raw_row, col_map["rubro"])

                if raw_sub and slugify(raw_sub) in subs_map:
                    subcategory_id, category_id, rubro_id = subs_map[slugify(raw_sub)]
                if category_id is None and raw_cat and slugify(raw_cat) in cats_map:
                    category_id, rubro_id = cats_map[slugify(raw_cat)]
                if rubro_id is None and raw_rub and slugify(raw_rub) in rubros_map:
                    rubro_id = rubros_map[slugify(raw_rub)]

                raw_ver = (_pick_field(raw_row, col_map["is_verified"]) or "").lower()
                is_verified = mark_verified or raw_ver in {"true", "1", "si", "sí", "yes"}

                outcome = await upsert_global_product(
                    db,
                    barcode=check.normalized,
                    canonical_name=canonical_name,
                    brand=brand,
                    rubro_id=rubro_id,
                    category_id=category_id,
                    subcategory_id=subcategory_id,
                    presentation=presentation,
                    image_url=image_url,
                    source=source,
                    is_verified=is_verified,
                )
                stats[outcome] += 1

            await db.commit()
    finally:
        await engine.dispose()

    return stats


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Importador CSV/Excel para Catálogo Maestro Global")
    parser.add_argument("file", type=Path, help="Ruta al archivo .csv o .xlsx")
    parser.add_argument("--source", default="csv_mayorista", help="Etiqueta de origen")
    parser.add_argument(
        "--verified",
        action="store_true",
        help="Marca los artículos importados como is_verified=TRUE",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    res = asyncio.run(
        import_csv_file(args.file, source=args.source, mark_verified=args.verified)
    )
    print(f"Resultado importación CSV ({args.file.name}): {res}")
