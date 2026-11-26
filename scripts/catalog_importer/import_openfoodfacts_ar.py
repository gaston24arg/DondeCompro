"""Conector Open Food Facts Argentina -> global_catalog_products.

Filtra estrictamente productos comercializados en Argentina (`countries_tags_en=argentina`),
valida códigos EAN-13/EAN-8/UPC-A, normaliza nombres/marcas/presentaciones y mapea
automáticamente categorías hacia la taxonomía local de DondeCompro.

Ejecución:
    python -m scripts.catalog_importer.import_openfoodfacts_ar --pages 1 --page-size 30
"""

from __future__ import annotations

import argparse
import asyncio
from typing import Any
from uuid import UUID

import httpx

from scripts.catalog_importer.db_conn import create_importer_session_factory
from scripts.catalog_importer.import_csv import (
    load_taxonomy_lookup,
    upsert_global_product,
)
from scripts.catalog_importer.normalizer import (
    build_canonical_name,
    normalize_brand,
    normalize_presentation,
    slugify,
)
from scripts.catalog_importer.validators import validate_barcode

OFF_SEARCH_URL = "https://ar.openfoodfacts.org/cgi/search.pl"

# Reglas de mapeo (palabras clave sobre categories_tags + nombre -> subcategoría local)
CATEGORY_RULES: list[tuple[tuple[str, ...], str]] = [
    (("alfajor", "alfajores"), "Alfajores"),
    (("chocolate", "chocolates", "bombon", "bombones"), "Chocolates y Bombones"),
    (("caramelo", "chupetin", "candies", "sweets"), "Caramelos y Chupetines"),
    (("chicle", "chewing-gum", "pastilla"), "Chicles y Pastillas"),
    (("gomita", "turron", "gummies"), "Gomitas y Turrones"),
    (("papa-frita", "papas-fritas", "chips", "snacks-salados", "salty-snacks", "palitos"), "Papas Fritas y Snacks Salados"),
    (("galletitas-dulces", "sweet-biscuits", "cookies", "biscuits", "galletitas"), "Galletitas Dulces"),
    (("crackers", "bizcochos", "galletitas-saladas", "tostadas"), "Galletitas Saladas y Bizcochos"),
    (("barrita", "cereal-bars", "barras-de-cereal"), "Barritas de Cereal"),
    (("yerba", "yerba-mate", "mate"), "Yerba Mate"),
    (("cafe", "coffee", "tea", "te", "infusion"), "Café, Té e Infusiones"),
    (("azucar", "sugar", "edulcorante", "sweetener"), "Azúcar y Edulcorantes"),
    (("harina", "flour", "premezcla"), "Harinas y Premezclas"),
    (("arroz", "rice", "fideos", "pasta", "legumbre"), "Arroz, Fideos y Legumbres"),
    (("aceite", "oil", "vinagre", "mayonesa", "ketchup", "mostaza", "aderezo", "salsa"), "Aceites, Vinagres y Aderezos"),
    (("conserva", "enlatado", "canned", "tomate-triturado", "atun"), "Conservas y Enlatados"),
    (("leche", "milk"), "Leches"),
    (("yogur", "yogurt", "postre"), "Yogures y Postres"),
    (("queso", "cheese", "jamon", "fiambre", "salame"), "Quesos y Fiambres"),
    (("manteca", "butter", "crema", "dulce-de-leche"), "Manteca, Crema y Dulce de Leche"),
    (("empanada", "tarta", "pasta-fresca", "ravioles", "ñoquis"), "Tapas de Empanadas y Pastas Frescas"),
    (("pan-lactal", "pan-de-molde", "bread"), "Pan Lactal y de Mesa"),
    (("budin", "magdalena", "factura", "medialuna"), "Facturas y Budines"),
    (("energizante", "energy-drinks", "isotonica", "gatorade", "powerade"), "Energizantes e Isotónicas"),
    (("cerveza", "beer", "vino", "wine", "fernet", "aperitivo"), "Cervezas, Vinos y Aperitivos"),
    (("jugo", "juice", "nectar"), "Jugos Individuales"),
    (("agua", "water", "soda"), "Aguas y Saborizadas"),
    (("gaseosa", "cola", "sodas", "carbonated-drinks", "soft-drinks"), "Gaseosas Individuales"),
    (("lavandina", "desinfectante", "bleach"), "Lavandinas y Desinfectantes"),
    (("detergente", "lavavajilla"), "Detergentes y Lavavajillas"),
    (("shampoo", "champu", "acondicionador"), "Shampoo y Acondicionador"),
    (("jabon", "soap"), "Jabones y Gel de Ducha"),
    (("perro", "dog-food"), "Alimento para Perros"),
    (("gato", "cat-food"), "Alimento para Gatos"),
]


def map_off_to_subcategory(product: dict[str, Any]) -> str | None:
    """Mapea los tags de categorías y el nombre de Open Food Facts a una subcategoría local."""
    tags = [str(t).lower() for t in (product.get("categories_tags") or [])]
    name = str(product.get("product_name_es") or product.get("product_name") or "").lower()
    quantity = str(product.get("quantity") or "").lower()
    blob = " ".join(tags) + " " + name

    for keywords, sub_name in CATEGORY_RULES:
        if any(kw in blob for kw in keywords):
            # Distinguir bebidas individuales vs familiares (>= 1L)
            if sub_name == "Gaseosas Individuales" and any(
                sz in quantity for sz in ("1.5", "1,5", "2 l", "2l", "2.25", "2,25", "3 l", "1.75")
            ):
                return "Gaseosas Grandes"
            if sub_name == "Aguas y Saborizadas" and any(
                sz in quantity for sz in ("1.5", "1,5", "2 l", "2l", "5 l", "6 l")
            ):
                return "Aguas y Sodas"
            return sub_name
    return None


async def import_openfoodfacts_ar(
    *,
    pages: int = 1,
    page_size: int = 30,
) -> dict[str, int]:
    """Consulta Open Food Facts Argentina e inserta/actualiza productos válidos en el catálogo."""
    stats = {
        "fetched": 0,
        "inserted": 0,
        "updated": 0,
        "skipped_verified": 0,
        "skipped_non_ar": 0,
        "invalid_barcode": 0,
        "missing_name": 0,
    }

    headers = {"User-Agent": "DondeCompro-AR-CatalogImporter/1.0 (https://dondecompro.app)"}
    engine, session_factory = create_importer_session_factory()

    try:
        async with (
            httpx.AsyncClient(timeout=20.0, headers=headers) as client,
            session_factory() as db,
        ):
            _, _, subs_map = await load_taxonomy_lookup(db)

            for page in range(1, pages + 1):
                params = {
                    "action": "process",
                    "tagtype_0": "countries",
                    "tag_contains_0": "contains",
                    "tag_0": "argentina",
                    "sort_by": "unique_scans_n",
                    "page_size": page_size,
                    "page": page,
                    "json": "true",
                    "fields": (
                        "code,product_name,product_name_es,brands,quantity,"
                        "categories_tags,countries_tags,image_front_url"
                    ),
                }
                resp = await client.get(OFF_SEARCH_URL, params=params)
                resp.raise_for_status()
                products = resp.json().get("products") or []
                stats["fetched"] += len(products)

                for prod in products:
                    countries = [str(c).lower() for c in (prod.get("countries_tags") or [])]
                    if not any("argentina" in c for c in countries):
                        stats["skipped_non_ar"] += 1
                        continue

                    check = validate_barcode(str(prod.get("code") or ""))
                    if not check.is_valid:
                        stats["invalid_barcode"] += 1
                        continue

                    raw_name = (
                        prod.get("product_name_es") or prod.get("product_name") or ""
                    ).strip()
                    if not raw_name:
                        stats["missing_name"] += 1
                        continue

                    brand = normalize_brand(prod.get("brands"))
                    presentation = normalize_presentation(prod.get("quantity"))
                    canonical_name = build_canonical_name(raw_name, brand, presentation)

                    rubro_id: UUID | None = None
                    category_id: UUID | None = None
                    subcategory_id: UUID | None = None
                    mapped_sub = map_off_to_subcategory(prod)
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
                        source="openfoodfacts_ar",
                        is_verified=False,
                    )
                    stats[outcome] += 1

                await db.commit()
    finally:
        await engine.dispose()

    return stats


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Importador Open Food Facts Argentina")
    parser.add_argument("--pages", type=int, default=1, help="Cantidad de páginas a descargar")
    parser.add_argument("--page-size", type=int, default=30, help="Productos por página (máx 100)")
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    res = asyncio.run(import_openfoodfacts_ar(pages=args.pages, page_size=args.page_size))
    print(f"Resultado Open Food Facts AR: {res}")
