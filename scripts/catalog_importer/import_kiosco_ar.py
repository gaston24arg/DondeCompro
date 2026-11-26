"""Importador focalizado de artículos de Kiosco y Maxikiosco de Argentina desde Open Food Facts AR.

Recorre las categorías principales de kiosco (alfajores, chocolates, golosinas, caramelos,
chicles, galletitas, snacks salados, gaseosas, aguas, energizantes, jugos y barritas),
filtrando estrictamente `countries=argentina`, validando EAN-13/EAN-8/UPC-A y mapeando
automáticamente a la taxonomía comercial de 3 niveles de DondeCompro.

Ejecución:
    python -m scripts.catalog_importer.import_kiosco_ar --per-category 45
"""

from __future__ import annotations

import argparse
import asyncio
from uuid import UUID

import httpx

from scripts.catalog_importer.db_conn import create_importer_session_factory
from scripts.catalog_importer.import_csv import (
    load_taxonomy_lookup,
    upsert_global_product,
)
from scripts.catalog_importer.import_openfoodfacts_ar import map_off_to_subcategory
from scripts.catalog_importer.normalizer import (
    build_canonical_name,
    normalize_brand,
    normalize_presentation,
    slugify,
)
from scripts.catalog_importer.validators import validate_barcode

OFF_V2_SEARCH_URL = "https://world.openfoodfacts.org/api/v2/search"

# (tag de categoría en Open Food Facts, subcategoría fallback en DondeCompro)
KIOSCO_OFF_CATEGORIES: list[tuple[str, str]] = [
    ("alfajores", "Alfajores"),
    ("chocolates", "Chocolates y Bombones"),
    ("candies", "Caramelos y Chupetines"),
    ("sweet-biscuits", "Galletitas Dulces"),
    ("crackers", "Galletitas Saladas y Bizcochos"),
    ("salty-snacks", "Papas Fritas y Snacks Salados"),
    ("cereal-bars", "Barritas de Cereal"),
    ("sodas", "Gaseosas Individuales"),
    ("energy-drinks", "Energizantes e Isotónicas"),
    ("fruit-juices", "Jugos Individuales"),
    ("waters", "Aguas y Saborizadas"),
]


async def import_kiosco_ar(*, per_category: int = 80) -> dict[str, int]:
    """Descarga e inserta cientos de artículos reales de kiosco comercializados en Argentina."""
    stats = {
        "categories_queried": 0,
        "fetched": 0,
        "inserted": 0,
        "updated": 0,
        "skipped_verified": 0,
        "invalid_barcode": 0,
        "missing_name": 0,
        "http_errors": 0,
    }
    headers = {"User-Agent": "DondeCompro-AR-KioscoImporter/1.0 (https://dondecompro.app)"}
    engine, session_factory = create_importer_session_factory()

    try:
        async with (
            httpx.AsyncClient(timeout=25.0, headers=headers) as client,
            session_factory() as db,
        ):
            _, _, subs_map = await load_taxonomy_lookup(db)

            for idx, (off_cat, fallback_sub) in enumerate(KIOSCO_OFF_CATEGORIES):
                if idx > 0:
                    await asyncio.sleep(1.5)

                params = {
                    "countries_tags_en": "argentina",
                    "categories_tags_en": off_cat,
                    "sort_by": "unique_scans_n",
                    "page_size": min(per_category, 100),
                    "page": 1,
                    "fields": (
                        "code,product_name,product_name_es,brands,quantity,"
                        "categories_tags,countries_tags,image_front_url"
                    ),
                }
                products = None
                for attempt in range(2):
                    try:
                        resp = await client.get(OFF_V2_SEARCH_URL, params=params)
                        if resp.status_code == 429 and attempt == 0:
                            await asyncio.sleep(5.0)
                            continue
                        resp.raise_for_status()
                        products = resp.json().get("products") or []
                        break
                    except (httpx.HTTPError, ValueError):
                        if attempt == 0:
                            await asyncio.sleep(2.0)
                        else:
                            stats["http_errors"] += 1
                if products is None:
                    continue

                stats["categories_queried"] += 1
                stats["fetched"] += len(products)

                for prod in products:
                    countries = [str(c).lower() for c in (prod.get("countries_tags") or [])]
                    if not any("argentina" in c for c in countries):
                        continue

                    check = validate_barcode(str(prod.get("code") or ""))
                    if not check.is_valid:
                        stats["invalid_barcode"] += 1
                        continue

                    raw_name = (
                        prod.get("product_name_es") or prod.get("product_name") or ""
                    ).strip()
                    if not raw_name or len(raw_name) < 3:
                        stats["missing_name"] += 1
                        continue

                    brand = normalize_brand(prod.get("brands"))
                    presentation = normalize_presentation(prod.get("quantity"))
                    canonical_name = build_canonical_name(raw_name, brand, presentation)

                    mapped_sub = map_off_to_subcategory(prod) or fallback_sub
                    # Si es bebida >= 1L, respetar clasificación familiar
                    qty_lower = str(prod.get("quantity") or "").lower()
                    if mapped_sub == "Gaseosas Individuales" and any(
                        sz in qty_lower for sz in ("1.5", "1,5", "2 l", "2l", "2.25", "2,25", "3 l")
                    ):
                        mapped_sub = "Gaseosas Grandes"
                    elif mapped_sub == "Aguas y Saborizadas" and any(
                        sz in qty_lower for sz in ("1.5", "1,5", "2 l", "2l", "5 l", "6 l")
                    ):
                        mapped_sub = "Aguas y Sodas"

                    rubro_id: UUID | None = None
                    category_id: UUID | None = None
                    subcategory_id: UUID | None = None
                    if mapped_sub and slugify(mapped_sub) in subs_map:
                        subcategory_id, category_id, rubro_id = subs_map[slugify(mapped_sub)]

                    outcome = await upsert_global_product(
                        db,
                        barcode=check.normalized,
                        canonical_name=canonical_name,
                        brand=brand,
                        rubro_id=rubro_id,
                        category_id=category_id,
                        subcategory_id=subcategory_id,
                        presentation=presentation,
                        image_url=prod.get("image_front_url") or None,
                        source="openfoodfacts_ar_kiosco",
                        is_verified=False,
                    )
                    stats[outcome] += 1

                await db.commit()
    finally:
        await engine.dispose()

    return stats


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Importador masivo de artículos de Kiosco Argentina (Open Food Facts AR)"
    )
    parser.add_argument(
        "--per-category",
        type=int,
        default=40,
        help="Cantidad máxima de productos a traer por categoría (default: 40)",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    res = asyncio.run(import_kiosco_ar(per_category=args.per_category))
    print(f"Resultado importación Kiosco Argentina: {res}")
