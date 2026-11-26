"""Seed idempotente de la Taxonomía Comercial Normalizada para Argentina (3 niveles).

Ejecución:
    python -m scripts.catalog_importer.seed_taxonomy
"""

from __future__ import annotations

import asyncio
from uuid import uuid4

from sqlalchemy import text

from scripts.catalog_importer.db_conn import create_importer_session_factory
from scripts.catalog_importer.normalizer import slugify

TAXONOMY_AR: list[dict] = [
    {
        "name": "Kiosco y Maxikiosco",
        "icon": "candy",
        "categories": [
            {
                "name": "Golosinas y Chocolates",
                "subcategories": [
                    "Alfajores",
                    "Chocolates y Bombones",
                    "Caramelos y Chupetines",
                    "Chicles y Pastillas",
                    "Gomitas y Turrones",
                ],
            },
            {
                "name": "Snacks y Galletitas",
                "subcategories": [
                    "Papas Fritas y Snacks Salados",
                    "Galletitas Dulces",
                    "Galletitas Saladas y Bizcochos",
                    "Barritas de Cereal",
                ],
            },
            {
                "name": "Cigarrillos y Tabaco",
                "subcategories": [
                    "Cigarrillos",
                    "Tabaco y Filtros",
                    "Encendedores y Accesorios",
                ],
            },
            {
                "name": "Bebidas al Paso",
                "subcategories": [
                    "Gaseosas Individuales",
                    "Aguas y Saborizadas",
                    "Energizantes e Isotónicas",
                    "Jugos Individuales",
                ],
            },
        ],
    },
    {
        "name": "Almacén y Autoservicio",
        "icon": "shopping-basket",
        "categories": [
            {
                "name": "Almacén Seco",
                "subcategories": [
                    "Yerba Mate",
                    "Café, Té e Infusiones",
                    "Azúcar y Edulcorantes",
                    "Harinas y Premezclas",
                    "Arroz, Fideos y Legumbres",
                    "Aceites, Vinagres y Aderezos",
                    "Conservas y Enlatados",
                ],
            },
            {
                "name": "Lácteos y Frescos",
                "subcategories": [
                    "Leches",
                    "Yogures y Postres",
                    "Quesos y Fiambres",
                    "Manteca, Crema y Dulce de Leche",
                    "Tapas de Empanadas y Pastas Frescas",
                ],
            },
            {
                "name": "Panadería y Repostería",
                "subcategories": [
                    "Pan Lactal y de Mesa",
                    "Facturas y Budines",
                    "Insumos de Repostería",
                ],
            },
            {
                "name": "Bebidas Familiares",
                "subcategories": [
                    "Gaseosas Grandes",
                    "Aguas y Sodas",
                    "Cervezas, Vinos y Aperitivos",
                    "Jugos Concentrados y en Polvo",
                ],
            },
        ],
    },
    {
        "name": "Librería, Papelería y Regalería",
        "icon": "book-open",
        "categories": [
            {
                "name": "Escolar y Oficina",
                "subcategories": [
                    "Cuadernos y Repuestos",
                    "Carpetas y Folios",
                    "Resmas y Papeles",
                    "Lápices, Lapiceras y Marcadores",
                    "Adhesivos, Tijeras y Geometría",
                    "Mochilas y Cartuchería",
                ],
            },
            {
                "name": "Librería Artística y Técnica",
                "subcategories": [
                    "Pinturas y Pinceles",
                    "Bastidores y Blocks de Dibujo",
                    "Dibujo Técnico",
                ],
            },
            {
                "name": "Cotillón y Regalería",
                "subcategories": [
                    "Tarjetas y Bolsas de Regalo",
                    "Velas y Globos",
                    "Descartables para Eventos",
                ],
            },
        ],
    },
    {
        "name": "Limpieza y Perfumería",
        "icon": "sparkles",
        "categories": [
            {
                "name": "Limpieza del Hogar",
                "subcategories": [
                    "Lavandinas y Desinfectantes",
                    "Detergentes y Lavavajillas",
                    "Jabón y Suavizante para Ropa",
                    "Papel Higiénico y Rollos de Cocina",
                    "Bolsas y Elementos de Limpieza",
                ],
            },
            {
                "name": "Cuidado Personal",
                "subcategories": [
                    "Jabones y Gel de Ducha",
                    "Shampoo y Acondicionador",
                    "Higiene Bucal",
                    "Desodorantes",
                    "Pañales y Protección Femenina",
                ],
            },
        ],
    },
    {
        "name": "Ferretería y Corralón",
        "icon": "wrench",
        "categories": [
            {
                "name": "Ferretería General",
                "subcategories": [
                    "Tornillería y Fijaciones",
                    "Adhesivos y Selladores",
                    "Herramientas Manuales",
                ],
            },
            {
                "name": "Electricidad e Iluminación",
                "subcategories": [
                    "Lámparas LED",
                    "Cables, Fichas y Tomas",
                    "Pilas y Baterías",
                ],
            },
            {
                "name": "Pinturería",
                "subcategories": [
                    "Pinturas y Látex",
                    "Pinceles, Rodillos y Lijas",
                ],
            },
        ],
    },
    {
        "name": "Mascotas y Otros",
        "icon": "paw-print",
        "categories": [
            {
                "name": "Pet Shop",
                "subcategories": [
                    "Alimento para Perros",
                    "Alimento para Gatos",
                    "Accesorios e Higiene",
                ],
            },
        ],
    },
]


async def seed_taxonomy() -> dict[str, int]:
    """Inserta o actualiza de forma idempotente toda la taxonomía comercial argentina."""
    engine, session_factory = create_importer_session_factory()
    counts = {"rubros": 0, "categories": 0, "subcategories": 0}

    try:
        async with session_factory() as db:
            for r_idx, rubro in enumerate(TAXONOMY_AR, start=1):
                r_slug = slugify(rubro["name"])
                r_res = await db.execute(
                    text(
                        """
                        INSERT INTO catalog_rubros (id, slug, name, icon, sort_order, is_active)
                        VALUES (:id, :slug, :name, :icon, :sort_order, true)
                        ON CONFLICT (slug) DO UPDATE
                        SET name = EXCLUDED.name,
                            icon = EXCLUDED.icon,
                            sort_order = EXCLUDED.sort_order,
                            is_active = true,
                            updated_at = now()
                        RETURNING id
                        """
                    ),
                    {
                        "id": uuid4(),
                        "slug": r_slug,
                        "name": rubro["name"],
                        "icon": rubro.get("icon"),
                        "sort_order": r_idx * 10,
                    },
                )
                rubro_id = r_res.scalar_one()
                counts["rubros"] += 1

                for c_idx, cat in enumerate(rubro["categories"], start=1):
                    c_slug = slugify(f"{r_slug}-{cat['name']}")
                    c_res = await db.execute(
                        text(
                            """
                            INSERT INTO catalog_categories (id, rubro_id, slug, name, sort_order)
                            VALUES (:id, :rubro_id, :slug, :name, :sort_order)
                            ON CONFLICT (slug) DO UPDATE
                            SET rubro_id = EXCLUDED.rubro_id,
                                name = EXCLUDED.name,
                                sort_order = EXCLUDED.sort_order,
                                updated_at = now()
                            RETURNING id
                            """
                        ),
                        {
                            "id": uuid4(),
                            "rubro_id": rubro_id,
                            "slug": c_slug,
                            "name": cat["name"],
                            "sort_order": c_idx * 10,
                        },
                    )
                    cat_id = c_res.scalar_one()
                    counts["categories"] += 1

                    for s_idx, sub_name in enumerate(cat["subcategories"], start=1):
                        s_slug = slugify(f"{c_slug}-{sub_name}")
                        await db.execute(
                            text(
                                """
                                INSERT INTO catalog_subcategories (id, category_id, slug, name, sort_order)
                                VALUES (:id, :category_id, :slug, :name, :sort_order)
                                ON CONFLICT (slug) DO UPDATE
                                SET category_id = EXCLUDED.category_id,
                                    name = EXCLUDED.name,
                                    sort_order = EXCLUDED.sort_order,
                                    updated_at = now()
                                """
                            ),
                            {
                                "id": uuid4(),
                                "category_id": cat_id,
                                "slug": s_slug,
                                "name": sub_name,
                                "sort_order": s_idx * 10,
                            },
                        )
                        counts["subcategories"] += 1

            await db.commit()
    finally:
        await engine.dispose()

    return counts


if __name__ == "__main__":
    result = asyncio.run(seed_taxonomy())
    print(
        f"Taxonomía Argentina cargada correctamente: "
        f"{result['rubros']} rubros, {result['categories']} categorías, "
        f"{result['subcategories']} subcategorías."
    )
