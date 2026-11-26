"""Tests unitarios y de integración para Importación Masiva de Listas de Proveedores."""

from __future__ import annotations

import os
import random
from decimal import Decimal

import httpx
import pytest

from app.modules.catalog.barcode_utils import _compute_gs1_check_digit
from app.modules.supplier_import.parser import (
    build_template_xlsx_bytes,
    parse_supplier_file_sync,
)
from app.modules.supplier_import.pricing import (
    calc_variation_percent,
    compute_final_prices,
    parse_argentine_decimal,
    round_price,
)

BASE_URL = os.getenv("TEST_API_BASE_URL", "http://localhost:8000/api/v1")


# ==============================================================================
# TESTS UNITARIOS: MONTO ARGENTINO, IVA, MARGEN, REDONDEO Y PARSER
# ==============================================================================


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("$ 12.450,75", Decimal("12450.75")),
        ("ARS 1.250,50", Decimal("1250.50")),
        ("1.250", Decimal("1250")),
        ("450,50", Decimal("450.50")),
        ("1250.50", Decimal("1250.50")),
        ("  $850  ", Decimal("850")),
        ("", None),
        ("N/A", None),
    ],
)
def test_parse_argentine_decimal(raw: str, expected: Decimal | None) -> None:
    assert parse_argentine_decimal(raw) == expected


def test_compute_prices_iva_margin_and_rounding() -> None:
    # Costo neto $1000 sin IVA -> +21% IVA = $1210.00 -> +35% margen = $1633.50
    cost, sale_none = compute_final_prices(
        raw_cost=Decimal("1000"),
        raw_sale=None,
        cost_includes_iva=False,
        iva_rate=Decimal("21.0"),
        default_margin_percent=Decimal("35.0"),
        rounding_mode="none",
    )
    assert cost == Decimal("1210.00")
    assert sale_none == Decimal("1633.50")

    # Redondeo a múltiplos de $50 y $100
    assert round_price(Decimal("1633.50"), "round_10") == Decimal("1630.00")
    assert round_price(Decimal("1633.50"), "round_50") == Decimal("1650.00")
    assert round_price(Decimal("1633.50"), "round_100") == Decimal("1600.00")

    # IVA 10.5% con redondeo a $50
    cost_105, sale_50 = compute_final_prices(
        raw_cost=Decimal("2000"),
        raw_sale=None,
        cost_includes_iva=False,
        iva_rate=Decimal("10.5"),
        default_margin_percent=Decimal("40.0"),
        rounding_mode="round_50",
    )
    assert cost_105 == Decimal("2210.00")
    # 2210 * 1.40 = 3094 -> redondeo a $50 = 3100.00
    assert sale_50 == Decimal("3100.00")
    assert calc_variation_percent(Decimal("2000.00"), Decimal("2500.00")) == 25.0


def test_parse_csv_latin1_semicolon_and_xlsx_template() -> None:
    csv_latin1 = (
        "Codigo EAN;Descripcion;Costo Neto;Cantidad\r\n"
        "7790387014129;Alfajor Dulce de Leche Español;$ 1.250,50;12\r\n"
    ).encode("cp1252")
    parsed_csv = parse_supplier_file_sync("lista_prov.csv", csv_latin1)
    assert parsed_csv.file_format == "csv"
    assert parsed_csv.column_mapping["barcode"] == "Codigo EAN"
    assert parsed_csv.column_mapping["cost_price"] == "Costo Neto"
    assert len(parsed_csv.rows) == 1
    assert parse_argentine_decimal(parsed_csv.rows[0]["Costo Neto"]) == Decimal("1250.50")

    xlsx_bytes = build_template_xlsx_bytes()
    parsed_xlsx = parse_supplier_file_sync("plantilla.xlsx", xlsx_bytes)
    assert parsed_xlsx.file_format == "xlsx"
    assert len(parsed_xlsx.rows) == 3
    assert parsed_xlsx.column_mapping["barcode"] == "Codigo EAN"


# ==============================================================================
# TEST DE INTEGRACIÓN: CRUCE 3 VÍAS (TENANT + GLOBAL + NEW) + COMMIT ATÓMICO
# ==============================================================================


def _random_valid_ean13() -> str:
    prefix = "77998" + "".join(str(random.randint(0, 9)) for _ in range(7))
    return prefix + str(_compute_gs1_check_digit(prefix))


def test_e2e_supplier_import_three_way_match_and_commit() -> None:
    with httpx.Client(timeout=15.0) as client:
        # 1. Login PruebaComercio (OWNER)
        login_res = client.post(
            f"{BASE_URL}/auth/login",
            json={"email": "pruebacomercio@dondecompro.app", "password": "123456"},
        )
        assert login_res.status_code == 200, login_res.text
        token = login_res.json()["access_token"]

        mine_res = client.get(
            f"{BASE_URL}/merchants/mine",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert mine_res.status_code == 200
        merchant_id = mine_res.json()[0]["id"]
        headers = {"Authorization": f"Bearer {token}", "X-Merchant-ID": merchant_id}

        # 2. Descargar plantilla .xlsx
        tpl_res = client.get(f"{BASE_URL}/tenant/catalog/import/template", headers=headers)
        assert tpl_res.status_code == 200
        assert len(tpl_res.content) > 1000

        # 3. Buscar un código real del catálogo global que no tenga el comercio
        search_res = client.get(f"{BASE_URL}/catalog/search", params={"q": "guaymallen"})
        assert search_res.status_code == 200
        global_barcode = search_res.json()["items"][0]["barcode"]

        # Generar un código EAN-13 válido totalmente nuevo (NEW_UNCATALOGED)
        new_barcode = _random_valid_ean13()

        # Armar CSV con los 4 estados posibles:
        # Fila 1: MATCH_TENANT (Cemento Portland 50kg -> 7790001000011)
        # Fila 2: MATCH_GLOBAL (Alfajor Guaymallén -> existe en global_catalog_products)
        # Fila 3: NEW_UNCATALOGED (EAN-13 válido nuevo -> se encola en global)
        # Fila 4: NO_BARCODE_OR_INVALID (prefijo balanza 20...)
        csv_content = (
            "Codigo EAN;Descripcion;Marca;Costo Neto;Cantidad\n"
            "7790001000011;CEMENTO PORTLAND LOMA NEGRA 50KG;Loma Negra;$ 12.000,00;5\n"
            f"{global_barcode};ALFAJOR PROVEEDOR GENERICO;;$ 300,00;24\n"
            f"{new_barcode};GALLETITAS ARTESANALES NEUQUEN 200G;Patagonia;$ 1.000,00;10\n"
            "2000001000010;FIAMBRE BALANZA INTERNO;;$ 2.500,00;2\n"
        ).encode()

        # 4. Etapa A: Preview con IVA 21% no incluido + margen 35% + redondeo $50 + stock_mode=add
        prev_res = client.post(
            f"{BASE_URL}/tenant/catalog/import/preview",
            headers=headers,
            files={"file": ("lista_abril.csv", csv_content, "text/csv")},
            data={
                "cost_includes_iva": "false",
                "iva_rate": "21.0",
                "default_margin_percent": "35.0",
                "rounding_mode": "round_50",
                "stock_mode": "add",
            },
        )
        assert prev_res.status_code == 200, prev_res.text
        prev = prev_res.json()
        assert prev["status"] == "PENDING"
        assert prev["summary"]["total_rows"] == 4
        assert prev["summary"]["match_tenant"] == 1
        assert prev["summary"]["new_uncataloged"] == 1
        assert prev["summary"]["no_barcode_or_invalid"] == 1
        # Si el comercio no tenía aún el alfajor, será MATCH_GLOBAL (o MATCH_TENANT en re-corridas)
        assert prev["summary"]["match_global"] + prev["summary"]["match_tenant"] == 2

        rows_by_id = {r["row_id"]: r for r in prev["rows"]}
        # Fila 3: costo 1000 + 21% IVA = 1210.00; +35% margen = 1633.50 -> round_50 = 1650.00
        assert rows_by_id[3]["status"] == "NEW_UNCATALOGED"
        assert Decimal(rows_by_id[3]["new_cost_price"]) == Decimal("1210.00")
        assert Decimal(rows_by_id[3]["new_sale_price"]) == Decimal("1650.00")

        # 5. Etapa B: Commit excluyendo la fila 4 y sobreescribiendo el precio de la fila 3 a $1700
        batch_id = prev["batch_id"]
        commit_res = client.post(
            f"{BASE_URL}/tenant/catalog/import/{batch_id}/commit",
            headers=headers,
            json={
                "excluded_row_ids": [4],
                "import_invalid_as_sku": False,
                "row_overrides": [{"row_id": 3, "sale_price": "1700.00"}],
            },
        )
        assert commit_res.status_code == 200, commit_res.text
        cm = commit_res.json()
        assert cm["status"] == "COMMITTED"
        assert cm["contributed_to_global"] == 1
        assert cm["skipped_rows"] == 1
        assert cm["stock_movements_created"] >= 2
        assert cm["price_logs_created"] >= 2

        # 6. Historial y reporte CSV de advertencias/errores
        hist_res = client.get(f"{BASE_URL}/tenant/catalog/import/history", headers=headers)
        assert hist_res.status_code == 200
        assert any(
            h["batch_id"] == batch_id and h["status"] == "COMMITTED" for h in hist_res.json()
        )

        err_csv = client.get(
            f"{BASE_URL}/tenant/catalog/import/history/{batch_id}/errors.csv",
            headers=headers,
        )
        assert err_csv.status_code == 200
        assert "2000001000010" in err_csv.text
